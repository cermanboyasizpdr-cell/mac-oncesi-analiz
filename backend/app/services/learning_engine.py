from __future__ import annotations

from datetime import date, timedelta
import json
import sqlite3
from typing import Any

from app.adapters.espn import sync_espn_date
from app.adapters.mackolik import sync_mackolik_date
from app.db import get_match_odds_summary, utc_now_iso
from app.services.calibration_engine import run_calibration_backtest
from app.services.pattern_engine import analyze_match_patterns


def log_prediction_snapshot(
    conn: sqlite3.Connection,
    match_id: str,
    sport: str,
    match_date: str,
    top_pick: dict[str, Any] | None,
    upset_risk_score: float,
    weights_used: dict[str, float],
) -> None:
    """Persist pre-match top prediction once so finished results grade model accuracy automatically."""
    if not top_pick:
        return
    conn.execute(
        """
        INSERT INTO prediction_logs (
            match_id, sport, match_date, market, predicted_prob, odd,
            upset_risk_score, weights_json, outcome, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)
        ON CONFLICT(match_id) DO UPDATE SET
            market = CASE WHEN prediction_logs.outcome = 'pending' THEN excluded.market ELSE prediction_logs.market END,
            predicted_prob = CASE WHEN prediction_logs.outcome = 'pending' THEN excluded.predicted_prob ELSE prediction_logs.predicted_prob END,
            odd = CASE WHEN prediction_logs.outcome = 'pending' THEN excluded.odd ELSE prediction_logs.odd END,
            upset_risk_score = CASE WHEN prediction_logs.outcome = 'pending' THEN excluded.upset_risk_score ELSE prediction_logs.upset_risk_score END,
            weights_json = CASE WHEN prediction_logs.outcome = 'pending' THEN excluded.weights_json ELSE prediction_logs.weights_json END
        """,
        (
            match_id,
            sport,
            match_date,
            str(top_pick["market"]),
            float(top_pick["probability"]),
            top_pick.get("odd"),
            float(upset_risk_score),
            json.dumps(weights_used, ensure_ascii=False),
            utc_now_iso(),
        ),
    )


def _grade_market(market: str, hs: int, as_: int) -> str:
    if "MS 1" in market or "Ev Sahibi Kazanır" in market:
        return "won" if hs > as_ else "lost"
    if "MS X" in market:
        return "won" if hs == as_ else "lost"
    if "MS 2" in market or "Deplasman Kazanır" in market:
        return "won" if as_ > hs else "lost"
    if "2.5 Üst" in market:
        return "won" if (hs + as_) >= 3 else "lost"
    if "2.5 Alt" in market:
        return "won" if (hs + as_) <= 2 else "lost"
    if "KG Var" in market:
        return "won" if (hs > 0 and as_ > 0) else "lost"
    return "pending"


def evaluate_finished_predictions(conn: sqlite3.Connection) -> dict[str, int]:
    """Grade all pending prediction_logs whose matches have now finished."""
    pending = conn.execute(
        """
        SELECT p.id, p.market, m.home_score, m.away_score
        FROM prediction_logs p
        JOIN matches m ON m.id = p.match_id
        WHERE p.outcome = 'pending'
          AND m.status = 'finished'
          AND m.home_score IS NOT NULL
          AND m.away_score IS NOT NULL
        """
    ).fetchall()

    now = utc_now_iso()
    graded = 0
    hits = 0
    for row in pending:
        outcome = _grade_market(row["market"], int(row["home_score"]), int(row["away_score"]))
        if outcome == "pending":
            continue
        conn.execute(
            "UPDATE prediction_logs SET outcome = ?, graded_at = ? WHERE id = ?",
            (outcome, now, row["id"]),
        )
        graded += 1
        if outcome == "won":
            hits += 1

    return {"graded": graded, "hits": hits}


def discover_emerging_bogey_teams(conn: sqlite3.Connection, lookback_days: int = 14) -> list[dict[str, Any]]:
    """Scan recent upsets against <=1.75 home favorites to surface emerging bogey teams."""
    min_date = (date.today() - timedelta(days=lookback_days)).isoformat()
    rows = conn.execute(
        """
        SELECT m.home_team, m.away_team, m.home_score, m.away_score, o.home_odd
        FROM matches m
        JOIN odds_snapshots o ON o.match_id = m.id AND o.market = '1X2'
        WHERE m.sport = 'football'
          AND m.status = 'finished'
          AND m.match_date >= ?
          AND o.home_odd <= 1.75
          AND m.home_score <= m.away_score
        GROUP BY m.id
        """,
        (min_date,),
    ).fetchall()

    away_counts: dict[str, int] = {}
    for r in rows:
        t = str(r["away_team"])
        away_counts[t] = away_counts.get(t, 0) + 1

    emerging = [
        {"team": team, "away_upsets_vs_fav": cnt}
        for team, cnt in sorted(away_counts.items(), key=lambda x: x[1], reverse=True)
        if cnt >= 2
    ]
    return emerging[:10]


def run_daily_evolution(conn: sqlite3.Connection, force: bool = False, sync_yesterday: bool = True) -> dict[str, Any]:
    """Self-improvement loop: pull yesterday's finals, grade predictions, re-calibrate weights on growing archive."""
    today_str = date.today().isoformat()
    last_event = conn.execute("SELECT * FROM learning_events ORDER BY id DESC LIMIT 1").fetchone()
    finished_pool = conn.execute("SELECT COUNT(*) FROM matches WHERE status = 'finished'").fetchone()[0]

    if not force and last_event and last_event["run_date"] == today_str:
        # Still grade any newly finished predictions quickly without re-running full calibration
        eval_res = evaluate_finished_predictions(conn)
        return {
            "ran_calibration": False,
            "reason": "Bugünkü otomatik kalibrasyon zaten tamamlandı.",
            "evaluated": eval_res,
            "finished_pool": finished_pool,
        }

    if sync_yesterday:
        yest = (date.today() - timedelta(days=1)).isoformat()
        try:
            sync_mackolik_date(conn, yest)
            sync_espn_date(conn, yest)
        except Exception:
            pass

    eval_res = evaluate_finished_predictions(conn)
    finished_pool = conn.execute("SELECT COUNT(*) FROM matches WHERE status = 'finished'").fetchone()[0]

    brier = None
    upset_catch = None
    cal_msg = "Kalibrasyon için yeterli yeni oranlı maç bekleniyor"
    ran_cal = False
    try:
        cal = run_calibration_backtest(conn, lookback_days=30, sport="football", apply_best=True)
        brier = cal["best"]["brier_score"]
        upset_catch = cal["best"]["upset_catch_rate"]
        cal_msg = (
            f"Yeni ağırlık: {cal['best']['label']} • Brier {brier} • "
            f"Sürpriz Yakalama %{upset_catch} ({cal['sample_matches']} maç)"
        )
        ran_cal = True
    except ValueError:
        pass

    summary = (
        f"Havuz {finished_pool} bitmiş maç; {eval_res['graded']} tahmin değerlendirildi "
        f"({eval_res['hits']} isabet). {cal_msg}"
    )
    conn.execute(
        """
        INSERT INTO learning_events (
            run_date, finished_pool, graded_count, hits_count,
            brier_score, upset_catch_rate, summary, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            today_str,
            finished_pool,
            eval_res["graded"],
            eval_res["hits"],
            brier,
            upset_catch,
            summary,
            utc_now_iso(),
        ),
    )

    return {
        "ran_calibration": ran_cal,
        "evaluated": eval_res,
        "finished_pool": finished_pool,
        "brier_score": brier,
        "upset_catch_rate": upset_catch,
        "summary": summary,
    }


def get_learning_overview(conn: sqlite3.Connection) -> dict[str, Any]:
    totals = conn.execute(
        """
        SELECT
            COUNT(*) as total,
            SUM(CASE WHEN outcome = 'won' THEN 1 ELSE 0 END) as won,
            SUM(CASE WHEN outcome = 'lost' THEN 1 ELSE 0 END) as lost,
            SUM(CASE WHEN outcome = 'pending' THEN 1 ELSE 0 END) as pending
        FROM prediction_logs
        """
    ).fetchone()

    recent_preds = conn.execute(
        """
        SELECT p.*, m.home_team, m.away_team, m.home_score, m.away_score, m.league
        FROM prediction_logs p
        JOIN matches m ON m.id = p.match_id
        ORDER BY p.id DESC
        LIMIT 15
        """
    ).fetchall()

    history = conn.execute(
        "SELECT * FROM learning_events ORDER BY id DESC LIMIT 12"
    ).fetchall()

    emerging = discover_emerging_bogey_teams(conn, lookback_days=14)
    won = int(totals["won"] or 0)
    lost = int(totals["lost"] or 0)
    graded_total = won + lost

    return {
        "stats": {
            "total_logged": int(totals["total"] or 0),
            "won": won,
            "lost": lost,
            "pending": int(totals["pending"] or 0),
            "accuracy_pct": round((won / graded_total) * 100, 1) if graded_total > 0 else None,
        },
        "recent_predictions": [dict(r) for r in recent_preds],
        "learning_history": [dict(h) for h in history],
        "emerging_bogey_teams": emerging,
    }


def list_predictions_ledger(
    conn: sqlite3.Connection,
    match_date: str | None = None,
    outcome: str = "all",
    sport: str = "all",
    limit: int = 200,
) -> dict[str, Any]:
    """Return logged predictions with full odds, live/final scores, and flat-stake ROI."""
    evaluate_finished_predictions(conn)

    clauses: list[str] = []
    params: list[Any] = []
    if match_date and match_date != "all":
        clauses.append("p.match_date = ?")
        params.append(match_date)
    if outcome != "all":
        clauses.append("p.outcome = ?")
        params.append(outcome)
    if sport != "all":
        clauses.append("p.sport = ?")
        params.append(sport)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(
        f"""
        SELECT p.*, m.league, m.home_team, m.away_team, m.kickoff_time,
               m.status as match_status, m.status_detail, m.home_score, m.away_score,
               m.ht_home_score, m.ht_away_score
        FROM prediction_logs p
        JOIN matches m ON m.id = p.match_id
        {where_sql}
        ORDER BY p.match_date DESC, m.kickoff_time ASC, p.predicted_prob DESC
        LIMIT ?
        """,
        [*params, limit],
    ).fetchall()

    items: list[dict[str, Any]] = []
    won = lost = pending = 0
    won_odds_sum = 0.0
    won_odds_cnt = 0
    roi_units = 0.0
    roi_staked = 0

    for r in rows:
        odds_sum = get_match_odds_summary(conn, r["match_id"])
        main_o = (odds_sum.get("1X2") or odds_sum.get("ML") or {}).get("latest") or {}
        ou_o = (odds_sum.get("OU_2_5") or odds_sum.get("TOTAL") or {}).get("latest") or {}

        pick_odd = r["odd"]
        if pick_odd is None:
            mkt = r["market"]
            if "MS 1" in mkt or "Ev Sahibi" in mkt:
                pick_odd = main_o.get("home_odd")
            elif "MS X" in mkt:
                pick_odd = main_o.get("draw_odd")
            elif "MS 2" in mkt or "Deplasman" in mkt:
                pick_odd = main_o.get("away_odd")
            elif "2.5 Üst" in mkt:
                pick_odd = ou_o.get("over_odd")
            elif "2.5 Alt" in mkt:
                pick_odd = ou_o.get("under_odd")

        out = r["outcome"]
        if out == "won":
            won += 1
            if pick_odd and pick_odd > 1.0:
                won_odds_sum += float(pick_odd)
                won_odds_cnt += 1
                roi_units += float(pick_odd) - 1.0
                roi_staked += 1
        elif out == "lost":
            lost += 1
            if pick_odd and pick_odd > 1.0:
                roi_units -= 1.0
                roi_staked += 1
        else:
            pending += 1

        items.append(
            {
                "id": r["id"],
                "match_id": r["match_id"],
                "sport": r["sport"],
                "match_date": r["match_date"],
                "kickoff_time": r["kickoff_time"],
                "league": r["league"],
                "home_team": r["home_team"],
                "away_team": r["away_team"],
                "match_status": r["match_status"],
                "status_detail": r["status_detail"],
                "home_score": r["home_score"],
                "away_score": r["away_score"],
                "ht_home_score": r["ht_home_score"],
                "ht_away_score": r["ht_away_score"],
                "market": r["market"],
                "predicted_prob": r["predicted_prob"],
                "odd": pick_odd,
                "upset_risk_score": r["upset_risk_score"],
                "outcome": out,
                "odds_line": {
                    "home": main_o.get("home_odd"),
                    "draw": main_o.get("draw_odd"),
                    "away": main_o.get("away_odd"),
                    "over25": ou_o.get("over_odd"),
                    "under25": ou_o.get("under_odd"),
                },
                "created_at": r["created_at"],
            }
        )

    graded = won + lost
    return {
        "summary": {
            "total": len(items),
            "won": won,
            "lost": lost,
            "pending": pending,
            "hit_rate_pct": round((won / graded) * 100, 1) if graded > 0 else None,
            "avg_winning_odd": round(won_odds_sum / won_odds_cnt, 2) if won_odds_cnt > 0 else None,
            "roi_pct": round((roi_units / roi_staked) * 100, 1) if roi_staked > 0 else None,
            "net_units": round(roi_units, 2) if roi_staked > 0 else None,
        },
        "predictions": items,
    }


def scan_and_log_day_predictions(
    conn: sqlite3.Connection, target_date_iso: str, lookback_days: int = 7, limit: int = 50
) -> dict[str, Any]:
    """Scan matches with odds on target_date and log ONLY empirically verified Value+Pattern picks."""
    rows = conn.execute(
        """
        SELECT DISTINCT m.id, m.sport, m.match_date
        FROM matches m
        JOIN odds_snapshots o ON o.match_id = m.id
        WHERE m.match_date = ?
        ORDER BY m.kickoff_time ASC
        LIMIT ?
        """,
        (target_date_iso, limit),
    ).fetchall()

    scanned = 0
    for r in rows:
        an = analyze_match_patterns(conn, r["id"], lookback_days=lookback_days, include_deep_stats=False)
        if not an["odds_features"].get("has_main_odds"):
            continue
        qualified = []
        for s in an["prediction_scale"]:
            odd = s.get("odd")
            if not odd or not (1.50 <= odd <= 2.50):
                continue
            edge = s.get("edge_pct") or 0.0
            prob = s["probability"]
            if "2.5" in s["market"]:
                if edge >= 3.5 and prob >= 54.0:
                    qualified.append(s)
            elif "MS 1" in s["market"] or "MS 2" in s["market"] or "ML" in s["market"]:
                if edge >= 3.0 and prob >= 52.0 and an["upset_equation"]["upset_risk_score"] < 46.0:
                    qualified.append(s)
        if not qualified:
            continue
        qualified.sort(key=lambda s: (s["probability"] / 100.0) * float(s["odd"]), reverse=True)
        best_pick = qualified[0]
        log_prediction_snapshot(
            conn,
            match_id=r["id"],
            sport=r["sport"],
            match_date=r["match_date"],
            top_pick=best_pick,
            upset_risk_score=an["upset_equation"]["upset_risk_score"],
            weights_used=an["weights_used"],
        )
        scanned += 1

    eval_res = evaluate_finished_predictions(conn)
    return {"date": target_date_iso, "scanned": scanned, "evaluated": eval_res}
