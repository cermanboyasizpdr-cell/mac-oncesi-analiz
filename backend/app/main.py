from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import date
import hmac
import json
import os
from pathlib import Path
import threading
import time
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.adapters.live_feed import fetch_espn_live_summary, fetch_live_ticker
from app.adapters.weather import compute_weather_fav_penalty
from app.config import (
    AppSettings,
    CalibrationWeights,
    get_admin_secret,
    is_public_web_mode,
    load_settings,
    mask_api_key,
    save_settings,
)
from app.db import (
    get_conn,
    get_match_odds_summary,
    init_db,
    record_odds_snapshot,
    upsert_match_context_factors,
    upsert_news_injury,
)
from app.services.calibration_engine import run_calibration_backtest
from app.services.groq_service import (
    fetch_groq_models,
    generate_prematch_report,
    resolve_valid_model,
    save_ai_report,
    summarize_news_and_injuries,
)
from app.services.learning_engine import (
    evaluate_finished_predictions,
    get_learning_overview,
    list_predictions_ledger,
    log_prediction_snapshot,
    run_daily_evolution,
    scan_and_log_day_predictions,
)
from app.services.pattern_engine import analyze_match_patterns, compute_pattern_matrix
from app.services.sync_service import backfill_days, enrich_match_context, sync_single_date


_last_sync_by_date: dict[str, float] = {}


def _is_valid_admin(token: str | None) -> bool:
    secret = get_admin_secret()
    if not secret or not token:
        return False
    return hmac.compare_digest(token.strip(), secret)


def require_admin_if_web(
    x_admin_token: str | None = Header(default=None),
) -> None:
    if not is_public_web_mode():
        return
    if not _is_valid_admin(x_admin_token):
        raise HTTPException(
            status_code=403,
            detail="Bu ortak ayar işlemi yönetici yetkisi gerektirir. Ayarlar sekmesinden Yönetici Anahtarını girin.",
        )


def _background_daily_evolution() -> None:
    try:
        with get_conn() as conn:
            total = conn.execute("SELECT COUNT(*) FROM matches").fetchone()[0]
            if is_public_web_mode() and total == 0:
                backfill_days(conn, days=5, include_today=True)
            elif is_public_web_mode():
                sync_single_date(conn, date.today().isoformat())
            run_daily_evolution(conn, force=False, sync_yesterday=True)
    except Exception:
        pass


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    threading.Thread(target=_background_daily_evolution, daemon=True).start()
    yield


app = FastAPI(title="Maç Öncesi Analiz Motoru", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class SettingsUpdate(BaseModel):
    groq_api_key: str | None = None
    groq_fast_model: str | None = None
    groq_analyst_model: str | None = None
    enabled_adapters: dict[str, bool] | None = None
    custom_rss_feeds: list[str] | None = None
    default_lookback_days: int | None = None
    w_market: float | None = None
    w_pattern: float | None = None
    w_upset: float | None = None


class MatchContextUpdate(BaseModel):
    bogey_score: float | None = None
    bogey_note: str | None = None
    is_post_international: bool | None = None
    home_intl_players: int | None = None
    away_intl_players: int | None = None
    weather_city: str | None = None
    weather_temp_c: float | None = None
    weather_precip_mm: float | None = None
    weather_wind_kmh: float | None = None
    weather_fav_penalty: float | None = None
    home_need_score: float | None = None
    away_need_score: float | None = None
    notes: str | None = None


class BogeyPairCreate(BaseModel):
    team_a: str
    team_b: str
    upset_team: str
    bogey_strength: float = 0.65
    note: str = ""


class CalibrationRunRequest(BaseModel):
    lookback_days: int = 30
    sport: str = "football"
    apply_best: bool = True


class GroqTestRequest(BaseModel):
    api_key: str | None = None


class SyncDateRequest(BaseModel):
    date: str | None = None


class BackfillRequest(BaseModel):
    days: int = 7
    include_today: bool = True


class ManualNewsRequest(BaseModel):
    team: str = ""
    kind: str = "news"
    title: str
    snippet: str = ""
    severity: str = "medium"


class ManualOddsRequest(BaseModel):
    market: str = "1X2"
    home_odd: float | None = None
    draw_odd: float | None = None
    away_odd: float | None = None
    over_odd: float | None = None
    under_odd: float | None = None
    line_value: float | None = None


class AIAnalyzeRequest(BaseModel):
    lookback_days: int = 7
    refresh_news: bool = True
    api_key: str | None = None
    fast_model: str | None = None
    analyst_model: str | None = None


class AdminVerifyRequest(BaseModel):
    token: str


def _serialize_settings(s: AppSettings) -> dict[str, Any]:
    web_mode = is_public_web_mode()
    return {
        "has_groq_key": False if web_mode else bool(s.groq_api_key.strip()),
        "groq_api_key_masked": "" if web_mode else mask_api_key(s.groq_api_key),
        "groq_fast_model": s.groq_fast_model,
        "groq_analyst_model": s.groq_analyst_model,
        "public_web_mode": web_mode,
        "admin_protected": web_mode and bool(get_admin_secret()),
        "enabled_adapters": s.enabled_adapters,
        "custom_rss_feeds": s.custom_rss_feeds,
        "default_lookback_days": s.default_lookback_days,
        "calibration": s.calibration.model_dump(),
    }


@app.get("/api/health")
def health() -> dict[str, Any]:
    with get_conn() as conn:
        total_matches = conn.execute("SELECT COUNT(*) FROM matches").fetchone()[0]
        finished_matches = conn.execute(
            "SELECT COUNT(*) FROM matches WHERE status = 'finished'"
        ).fetchone()[0]
    return {
        "status": "ok",
        "total_matches": total_matches,
        "finished_matches": finished_matches,
        "public_web_mode": is_public_web_mode(),
    }


@app.post("/api/admin/verify")
def verify_admin_token(body: AdminVerifyRequest) -> dict[str, Any]:
    if not is_public_web_mode() or not get_admin_secret():
        return {"ok": True}
    if _is_valid_admin(body.token):
        return {"ok": True}
    raise HTTPException(status_code=403, detail="Yönetici anahtarı hatalı.")


@app.get("/api/settings")
def get_settings() -> dict[str, Any]:
    return _serialize_settings(load_settings())


@app.post("/api/settings", dependencies=[Depends(require_admin_if_web)])
def update_settings(body: SettingsUpdate) -> dict[str, Any]:
    current = load_settings()
    if body.groq_api_key is not None and not is_public_web_mode():
        current.groq_api_key = body.groq_api_key.strip()
    if body.groq_fast_model:
        current.groq_fast_model = body.groq_fast_model.strip()
    if body.groq_analyst_model:
        current.groq_analyst_model = body.groq_analyst_model.strip()
    if body.enabled_adapters is not None:
        current.enabled_adapters = body.enabled_adapters
    if body.custom_rss_feeds is not None:
        current.custom_rss_feeds = [u.strip() for u in body.custom_rss_feeds if u.strip()]
    if body.default_lookback_days is not None:
        current.default_lookback_days = body.default_lookback_days
    if body.w_market is not None and body.w_pattern is not None and body.w_upset is not None:
        tot = body.w_market + body.w_pattern + body.w_upset
        if tot > 0:
            current.calibration = CalibrationWeights(
                w_market=round(body.w_market / tot, 2),
                w_pattern=round(body.w_pattern / tot, 2),
                w_upset=round(body.w_upset / tot, 2),
                last_calibrated_at=current.calibration.last_calibrated_at,
                sample_matches=current.calibration.sample_matches,
                best_brier_score=current.calibration.best_brier_score,
                upset_catch_rate=current.calibration.upset_catch_rate,
            )
    save_settings(current)
    return _serialize_settings(current)


@app.post("/api/groq/test")
def test_groq_connection(
    body: GroqTestRequest,
    x_groq_api_key: str | None = Header(default=None),
) -> dict[str, Any]:
    settings = load_settings()
    fallback_key = "" if is_public_web_mode() else settings.groq_api_key
    key = (body.api_key or x_groq_api_key or "").strip() or fallback_key
    try:
        models = fetch_groq_models(key)
        return {"ok": True, "models": models, "count": len(models)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/groq/models")
def get_groq_models(
    x_groq_api_key: str | None = Header(default=None),
) -> dict[str, Any]:
    settings = load_settings()
    key = (x_groq_api_key or "").strip() or (
        "" if is_public_web_mode() else settings.groq_api_key.strip()
    )
    if not key:
        return {
            "models": [
                "openai/gpt-oss-120b",
                "openai/gpt-oss-20b",
                "qwen/qwen3.8-27b",
                "llama-3.3-70b-versatile",
                "llama-3.1-8b-instant",
            ],
            "from_live_api": False,
        }
    try:
        models = fetch_groq_models(key)
        return {"models": models, "from_live_api": True}
    except Exception:
        return {
            "models": [
                "openai/gpt-oss-120b",
                "openai/gpt-oss-20b",
            ],
            "from_live_api": False,
        }


@app.post("/api/sync/date")
def sync_date(
    body: SyncDateRequest,
    x_admin_token: str | None = Header(default=None),
) -> dict[str, Any]:
    target = body.date or date.today().isoformat()
    now_ts = time.time()
    if is_public_web_mode() and not _is_valid_admin(x_admin_token):
        last_ts = _last_sync_by_date.get(target, 0.0)
        if (now_ts - last_ts) < 90.0:
            with get_conn() as conn:
                cnt = conn.execute(
                    "SELECT COUNT(*) FROM matches WHERE match_date = ?",
                    (target,),
                ).fetchone()[0]
            if cnt > 0:
                return {
                    "date": target,
                    "results": [{"adapter": "önbellek", "status": "ok", "count": cnt, "message": "Güncel"}],
                    "evaluated": {"graded": 0, "hits": 0},
                }
    _last_sync_by_date[target] = now_ts
    with get_conn() as conn:
        results = sync_single_date(conn, target)
        eval_res = evaluate_finished_predictions(conn)
    return {"date": target, "results": results, "evaluated": eval_res}


@app.post("/api/sync/backfill", dependencies=[Depends(require_admin_if_web)])
def sync_backfill(body: BackfillRequest) -> dict[str, Any]:
    with get_conn() as conn:
        summary = backfill_days(conn, days=body.days, include_today=body.include_today)
        evolution = run_daily_evolution(conn, force=True, sync_yesterday=False)
    return {**summary, "evolution": evolution}


@app.get("/api/matches")
def list_matches(
    match_date: str | None = Query(default=None, alias="date"),
    sport: str = Query(default="all"),
    status: str = Query(default="all"),
    search: str = Query(default=""),
    only_with_odds: bool = Query(default=False),
    limit: int = Query(default=200, le=500),
) -> dict[str, Any]:
    target_date = match_date or date.today().isoformat()
    if status == "live":
        from datetime import timedelta as _td
        prev_date = (date.fromisoformat(target_date) - _td(days=1)).isoformat()
        clauses = ["match_date IN (?, ?)", "status = 'live'"]
        params: list[Any] = [target_date, prev_date]
    else:
        clauses = ["match_date = ?"]
        params = [target_date]

    if sport != "all":
        clauses.append("sport = ?")
        params.append(sport)
    if status != "all" and status != "live":
        clauses.append("status = ?")
        params.append(status)
    if search.strip():
        q = f"%{search.strip()}%"
        clauses.append("(home_team LIKE ? OR away_team LIKE ? OR league LIKE ?)")
        params.extend([q, q, q])

    where_sql = " AND ".join(clauses)
    with get_conn() as conn:
        rows = conn.execute(
            f"""
            SELECT * FROM matches
            WHERE {where_sql}
            ORDER BY
                CASE status WHEN 'live' THEN 0 WHEN 'scheduled' THEN 1 ELSE 2 END,
                kickoff_time ASC
            LIMIT ?
            """,
            [*params, limit],
        ).fetchall()

        items: list[dict[str, Any]] = []
        for r in rows:
            odds = get_match_odds_summary(conn, r["id"])
            if only_with_odds and not odds:
                continue
            news_cnt = conn.execute(
                "SELECT COUNT(*) FROM match_news_injuries WHERE match_id = ?",
                (r["id"],),
            ).fetchone()[0]
            has_ai = (
                conn.execute(
                    "SELECT 1 FROM ai_reports WHERE match_id = ? LIMIT 1",
                    (r["id"],),
                ).fetchone()
                is not None
            )
            items.append(
                {
                    "id": r["id"],
                    "source": r["source"],
                    "sport": r["sport"],
                    "country": r["country"],
                    "league": r["league"],
                    "match_date": r["match_date"],
                    "kickoff_time": r["kickoff_time"],
                    "home_team": r["home_team"],
                    "away_team": r["away_team"],
                    "status": r["status"],
                    "status_detail": r["status_detail"],
                    "home_score": r["home_score"],
                    "away_score": r["away_score"],
                    "ht_home_score": r["ht_home_score"],
                    "ht_away_score": r["ht_away_score"],
                    "red_cards": (json.loads(r["stats_json"] or "{}")).get("red_cards"),
                    "odds": odds,
                    "news_count": news_cnt,
                    "has_ai_report": has_ai,
                }
            )

    return {"date": target_date, "count": len(items), "matches": items}


@app.get("/api/matches/{match_id}/analysis")
def get_match_analysis(
    match_id: str,
    lookback_days: int = Query(default=7),
) -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone()

    if not row and match_id.startswith("mackolik:"):
        fetch_live_ticker(get_conn)
        with get_conn() as conn:
            row = conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone()

    if not row:
        raise HTTPException(status_code=404, detail="Maç bulunamadı")

    with get_conn() as conn:
        analysis = analyze_match_patterns(conn, match_id, lookback_days=lookback_days)
        qualified_picks = [
            s
            for s in analysis["prediction_scale"]
            if s.get("verdict") == "Güçlü Uyum" and s.get("odd")
        ]
        if row["status"] == "scheduled" and qualified_picks:
            log_prediction_snapshot(
                conn,
                match_id=match_id,
                sport=row["sport"],
                match_date=row["match_date"],
                top_pick=qualified_picks[0],
                upset_risk_score=analysis["upset_equation"]["upset_risk_score"],
                weights_used=analysis["weights_used"],
            )
        news_rows = conn.execute(
            """
            SELECT * FROM match_news_injuries
            WHERE match_id = ?
            ORDER BY CASE severity WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END, id DESC
            """,
            (match_id,),
        ).fetchall()

        ai_row = conn.execute(
            "SELECT * FROM ai_reports WHERE match_id = ? ORDER BY id DESC LIMIT 1",
            (match_id,),
        ).fetchone()

    latest_ai = None
    if ai_row:
        latest_ai = {
            "model_fast": ai_row["model_fast"],
            "model_analyst": ai_row["model_analyst"],
            "news_summary": ai_row["news_summary"],
            "analyst_report": json.loads(ai_row["analyst_report_json"]),
            "created_at": ai_row["created_at"],
        }

    return {
        "match": dict(row),
        "analysis": analysis,
        "news_injuries": [dict(n) for n in news_rows],
        "ai_report": latest_ai,
    }


@app.post("/api/matches/{match_id}/enrich")
def enrich_match(match_id: str) -> dict[str, Any]:
    with get_conn() as conn:
        try:
            details = enrich_match_context(conn, match_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        news_rows = conn.execute(
            "SELECT * FROM match_news_injuries WHERE match_id = ? ORDER BY id DESC",
            (match_id,),
        ).fetchall()
    return {"details": details, "news_injuries": [dict(n) for n in news_rows]}


@app.post("/api/matches/{match_id}/news", dependencies=[Depends(require_admin_if_web)])
def add_manual_news(match_id: str, body: ManualNewsRequest) -> dict[str, Any]:
    with get_conn() as conn:
        exists = conn.execute("SELECT 1 FROM matches WHERE id = ?", (match_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Maç bulunamadı")
        upsert_news_injury(
            conn,
            {
                "match_id": match_id,
                "team": body.team,
                "kind": body.kind,
                "player_name": "",
                "severity": body.severity,
                "title": body.title,
                "snippet": body.snippet,
                "source": "Manuel Not",
                "url": "",
                "published_at": "",
            },
        )
    return {"ok": True}


@app.post("/api/matches/{match_id}/odds", dependencies=[Depends(require_admin_if_web)])
def add_manual_odds(match_id: str, body: ManualOddsRequest) -> dict[str, Any]:
    with get_conn() as conn:
        exists = conn.execute("SELECT 1 FROM matches WHERE id = ?", (match_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Maç bulunamadı")
        record_odds_snapshot(
            conn,
            match_id=match_id,
            bookmaker="manual",
            market=body.market,
            home_odd=body.home_odd,
            draw_odd=body.draw_odd,
            away_odd=body.away_odd,
            over_odd=body.over_odd,
            under_odd=body.under_odd,
            line_value=body.line_value,
        )
        odds = get_match_odds_summary(conn, match_id)
    return {"ok": True, "odds": odds}


@app.post("/api/matches/{match_id}/ai-analyze")
def run_ai_analysis(
    match_id: str,
    body: AIAnalyzeRequest,
    x_groq_api_key: str | None = Header(default=None),
    x_groq_fast_model: str | None = Header(default=None),
    x_groq_analyst_model: str | None = Header(default=None),
) -> dict[str, Any]:
    settings = load_settings()
    visitor_key = (body.api_key or x_groq_api_key or "").strip()
    active_key = visitor_key or ("" if is_public_web_mode() else settings.groq_api_key.strip())
    if not active_key:
        raise HTTPException(
            status_code=400,
            detail="Groq API anahtarı tanımlı değil. Lütfen Ayarlar sayfasından kendi groq.com API anahtarınızı tarayıcınıza kaydedin.",
        )

    with get_conn() as conn:
        row = conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Maç bulunamadı")

        if body.refresh_news:
            existing_news = conn.execute(
                "SELECT COUNT(*) FROM match_news_injuries WHERE match_id = ?", (match_id,)
            ).fetchone()[0]
            if existing_news == 0:
                enrich_match_context(conn, match_id)

        news_rows = conn.execute(
            "SELECT * FROM match_news_injuries WHERE match_id = ? ORDER BY id DESC",
            (match_id,),
        ).fetchall()
        news_items = [dict(n) for n in news_rows]
        analysis = analyze_match_patterns(conn, match_id, lookback_days=body.lookback_days)

    pref_fast = (body.fast_model or x_groq_fast_model or "").strip() or settings.groq_fast_model
    pref_analyst = (
        body.analyst_model or x_groq_analyst_model or ""
    ).strip() or settings.groq_analyst_model
    fast_model = resolve_valid_model(active_key, pref_fast, role="fast")
    analyst_model = resolve_valid_model(active_key, pref_analyst, role="analyst")
    if (
        not visitor_key
        and not is_public_web_mode()
        and (fast_model != settings.groq_fast_model or analyst_model != settings.groq_analyst_model)
    ):
        settings.groq_fast_model = fast_model
        settings.groq_analyst_model = analyst_model
        save_settings(settings)

    try:
        news_summary = summarize_news_and_injuries(
            api_key=active_key,
            model=fast_model,
            home_team=row["home_team"],
            away_team=row["away_team"],
            news_items=news_items,
        )
        analyst_report = generate_prematch_report(
            api_key=active_key,
            model=analyst_model,
            match_row=dict(row),
            analysis=analysis,
            news_summary=news_summary,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    with get_conn() as conn:
        saved = save_ai_report(
            conn,
            match_id=match_id,
            model_fast=fast_model,
            model_analyst=analyst_model,
            news_summary=news_summary,
            analyst_report=analyst_report,
        )

    return {"ai_report": saved, "news_injuries": news_items}


@app.get("/api/archive/overview")
def archive_overview(lookback_days: int = Query(default=7)) -> dict[str, Any]:
    with get_conn() as conn:
        counts = conn.execute(
            """
            SELECT sport, status, COUNT(*) as cnt
            FROM matches
            GROUP BY sport, status
            """
        ).fetchall()
        odds_count = conn.execute("SELECT COUNT(*) FROM odds_snapshots").fetchone()[0]
        sync_logs = conn.execute(
            "SELECT * FROM sync_runs ORDER BY id DESC LIMIT 20"
        ).fetchall()

        # Quick historical pattern summary on finished matches in window
        recent_rows = conn.execute(
            """
            SELECT m.sport, m.home_score, m.away_score,
                   (SELECT o.home_odd FROM odds_snapshots o WHERE o.match_id = m.id AND o.market IN ('1X2', 'ML') ORDER BY o.id DESC LIMIT 1) as h_odd,
                   (SELECT o.away_odd FROM odds_snapshots o WHERE o.match_id = m.id AND o.market IN ('1X2', 'ML') ORDER BY o.id DESC LIMIT 1) as a_odd
            FROM matches m
            WHERE m.status = 'finished'
              AND m.home_score IS NOT NULL
              AND m.away_score IS NOT NULL
              AND m.match_date >= date('now', ?)
            """,
            (f"-{max(1, lookback_days)} days",),
        ).fetchall()

    # Aggregate favorite-band outcomes across recent finished matches
    fb_fav_total = 0
    fb_fav_won = 0
    fb_over25 = 0
    fb_btts = 0
    fb_total = 0
    bk_total = 0
    bk_home_won = 0
    bk_pts_sum = 0

    for r in recent_rows:
        hs, as_ = int(r["home_score"]), int(r["away_score"])
        if r["sport"] == "football":
            fb_total += 1
            if (hs + as_) >= 3:
                fb_over25 += 1
            if hs > 0 and as_ > 0:
                fb_btts += 1
            if r["h_odd"] and r["a_odd"]:
                if r["h_odd"] <= 1.85 or r["a_odd"] <= 1.85:
                    fb_fav_total += 1
                    fav_is_home = r["h_odd"] <= r["a_odd"]
                    if (fav_is_home and hs > as_) or (not fav_is_home and as_ > hs):
                        fb_fav_won += 1
        else:
            bk_total += 1
            bk_pts_sum += hs + as_
            if hs > as_:
                bk_home_won += 1

    return {
        "counts": [dict(c) for c in counts],
        "odds_snapshots": odds_count,
        "recent_syncs": [dict(s) for s in sync_logs],
        "window_stats": {
            "lookback_days": lookback_days,
            "football_finished": fb_total,
            "football_over25_pct": round((fb_over25 / fb_total) * 100, 1) if fb_total else None,
            "football_btts_pct": round((fb_btts / fb_total) * 100, 1) if fb_total else None,
            "football_strong_fav_count": fb_fav_total,
            "football_strong_fav_win_pct": round((fb_fav_won / fb_fav_total) * 100, 1) if fb_fav_total else None,
            "basketball_finished": bk_total,
            "basketball_home_win_pct": round((bk_home_won / bk_total) * 100, 1) if bk_total else None,
            "basketball_avg_total_pts": round(bk_pts_sum / bk_total, 1) if bk_total else None,
        },
    }


@app.post("/api/matches/{match_id}/context", dependencies=[Depends(require_admin_if_web)])
def update_match_context(match_id: str, body: MatchContextUpdate) -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT sport FROM matches WHERE id = ?", (match_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Maç bulunamadı")

        updates = body.model_dump(exclude_none=True)
        if body.weather_fav_penalty is None and any(
            k in updates for k in ("weather_temp_c", "weather_precip_mm", "weather_wind_kmh")
        ):
            updates["weather_fav_penalty"] = compute_weather_fav_penalty(
                row["sport"],
                updates.get("weather_temp_c"),
                updates.get("weather_precip_mm"),
                updates.get("weather_wind_kmh"),
            )
        ctx = upsert_match_context_factors(conn, match_id, updates)
    return {"ok": True, "context_factors": ctx}


@app.get("/api/bogey-pairs")
def list_bogey_pairs() -> dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM bogey_pairs ORDER BY id DESC").fetchall()
    return {"pairs": [dict(r) for r in rows]}


@app.post("/api/bogey-pairs", dependencies=[Depends(require_admin_if_web)])
def add_bogey_pair(body: BogeyPairCreate) -> dict[str, Any]:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO bogey_pairs (team_a, team_b, upset_team, bogey_strength, note)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(team_a, team_b) DO UPDATE SET
                upset_team = excluded.upset_team,
                bogey_strength = excluded.bogey_strength,
                note = excluded.note
            """,
            (
                body.team_a.strip(),
                body.team_b.strip(),
                body.upset_team.strip(),
                max(0.1, min(1.0, body.bogey_strength)),
                body.note.strip(),
            ),
        )
        rows = conn.execute("SELECT * FROM bogey_pairs ORDER BY id DESC").fetchall()
    return {"ok": True, "pairs": [dict(r) for r in rows]}


@app.post("/api/calibration/run", dependencies=[Depends(require_admin_if_web)])
def run_calibration(body: CalibrationRunRequest) -> dict[str, Any]:
    with get_conn() as conn:
        try:
            res = run_calibration_backtest(
                conn,
                lookback_days=body.lookback_days,
                sport=body.sport,
                apply_best=body.apply_best,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    return res


@app.get("/api/calibration/latest")
def get_latest_calibration() -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM calibration_runs ORDER BY id DESC LIMIT 1"
        ).fetchone()
    if not row:
        return {"run": None}
    data = dict(row)
    data["grid"] = json.loads(data.pop("grid_json"))
    return {"run": data}


@app.get("/api/archive/patterns")
def get_archive_patterns(lookback_days: int = Query(default=7)) -> dict[str, Any]:
    with get_conn() as conn:
        return compute_pattern_matrix(conn, lookback_days=lookback_days)


@app.get("/api/learning/overview")
def learning_overview() -> dict[str, Any]:
    with get_conn() as conn:
        return get_learning_overview(conn)


@app.post("/api/learning/evolve", dependencies=[Depends(require_admin_if_web)])
def trigger_learning_evolution() -> dict[str, Any]:
    with get_conn() as conn:
        return run_daily_evolution(conn, force=True, sync_yesterday=True)


@app.get("/api/predictions")
def get_predictions(
    match_date: str | None = Query(default=None, alias="date"),
    outcome: str = Query(default="all"),
    sport: str = Query(default="all"),
    limit: int = Query(default=200, le=500),
) -> dict[str, Any]:
    with get_conn() as conn:
        return list_predictions_ledger(
            conn,
            match_date=match_date,
            outcome=outcome,
            sport=sport,
            limit=limit,
        )


@app.post("/api/predictions/scan-day")
def scan_day_predictions(body: SyncDateRequest, lookback_days: int = Query(default=7)) -> dict[str, Any]:
    target = body.date or date.today().isoformat()
    with get_conn() as conn:
        return scan_and_log_day_predictions(conn, target_date_iso=target, lookback_days=lookback_days)


@app.get("/api/live/ticker")
def live_ticker(
    match_date: str | None = Query(default=None, alias="date"),
    force: bool = Query(default=False),
) -> dict[str, Any]:
    return fetch_live_ticker(get_conn, target_date_iso=match_date, force=force)


@app.get("/api/matches/{match_id}/live")
def get_match_live_details(match_id: str, force: bool = Query(default=False)) -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone()

    if not row and match_id.startswith("mackolik:"):
        fetch_live_ticker(get_conn, force=True)
        with get_conn() as conn:
            row = conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone()

    if not row:
        raise HTTPException(status_code=404, detail="Maç bulunamadı")

    ticker = fetch_live_ticker(get_conn, target_date_iso=row["match_date"], force=force)
    with get_conn() as conn:
        fresh = conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone()

    espn_live = fetch_espn_live_summary(
        sport=fresh["sport"],
        league=fresh["league"],
        match_date=fresh["match_date"],
        home_team=fresh["home_team"],
        away_team=fresh["away_team"],
    )
    stats_obj = json.loads(fresh["stats_json"] or "{}")
    matching_events = [e for e in ticker["recent_events"] if e["match_id"] == match_id]

    return {
        "match": {
            "id": fresh["id"],
            "status": fresh["status"],
            "status_detail": fresh["status_detail"],
            "home_score": fresh["home_score"],
            "away_score": fresh["away_score"],
            "ht_home_score": fresh["ht_home_score"],
            "ht_away_score": fresh["ht_away_score"],
            "red_cards": stats_obj.get("red_cards", {"home": 0, "away": 0}),
            "quarters": json.loads(fresh["quarters_json"] or "[]"),
            "stats": stats_obj,
        },
        "espn_live": espn_live,
        "mackolik_events": matching_events,
    }


def _resolve_frontend_dist() -> Path | None:
    env_dist = os.environ.get("FRONTEND_DIST_DIR", "").strip()
    cand = Path(env_dist) if env_dist else (Path(__file__).resolve().parent.parent.parent / "dist")
    if cand.is_dir() and (cand / "index.html").is_file():
        return cand.resolve()
    return None


_DIST_DIR = _resolve_frontend_dist()
if _DIST_DIR is not None:
    _assets_dir = _DIST_DIR / "assets"
    if _assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(_assets_dir)), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API ucu bulunamadı")
        if full_path:
            target = (_DIST_DIR / full_path).resolve()
            if target.is_relative_to(_DIST_DIR) and target.is_file():
                return FileResponse(str(target))
        return FileResponse(str(_DIST_DIR / "index.html"))
