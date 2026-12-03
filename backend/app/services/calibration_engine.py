from __future__ import annotations

from datetime import date, timedelta
import json
import sqlite3
from typing import Any

from app.config import CalibrationWeights, load_settings, save_settings
from app.db import get_match_context_factors, get_match_odds_summary, utc_now_iso
from app.services.pattern_engine import (
    _injury_impact,
    compute_upset_equation,
    extract_odds_features,
)


CANDIDATE_GRID: list[tuple[str, float, float, float]] = [
    ("Oran/İstatistik Baskın (%70 / %25 / %5)", 0.70, 0.25, 0.05),
    ("Oran Odaklı (%55 / %30 / %15)", 0.55, 0.30, 0.15),
    ("Dengeli Karma (%45 / %35 / %20)", 0.45, 0.35, 0.20),
    ("Pattern + Ters Sonuç (%30 / %45 / %25)", 0.30, 0.45, 0.25),
    ("Ters Sonuç Baskın (%30 / %30 / %40)", 0.30, 0.30, 0.40),
    ("Pattern Ağırlıklı (%25 / %50 / %25)", 0.25, 0.50, 0.25),
    ("Sürpriz Avcısı (%35 / %25 / %40)", 0.35, 0.25, 0.40),
]


def _fast_pattern_rates(
    history: list[dict[str, Any]],
    target_p_home: float,
    target_date: str,
    window_days: int = 7,
) -> tuple[float | None, float | None, float | None, int]:
    """Fast prior-only band lookup for historical calibration."""
    min_d = (date.fromisoformat(target_date) - timedelta(days=window_days)).isoformat()
    matched = [
        h
        for h in history
        if min_d <= h["match_date"] < target_date and abs(h["p_home"] - target_p_home) <= 7.0
    ]
    n = len(matched)
    if n == 0:
        return None, None, None, 0
    hw = sum(1 for h in matched if h["y"] == "1")
    dr = sum(1 for h in matched if h["y"] == "X")
    aw = sum(1 for h in matched if h["y"] == "2")
    return round((hw / n) * 100, 1), round((dr / n) * 100, 1), round((aw / n) * 100, 1), n


def run_calibration_backtest(
    conn: sqlite3.Connection,
    lookback_days: int = 30,
    sport: str = "football",
    apply_best: bool = True,
) -> dict[str, Any]:
    """Test multiple (market, pattern, upset) weight ratios on finished DB matches."""
    min_date = (
        (date.today() - timedelta(days=lookback_days)).isoformat()
        if lookback_days > 0
        else "1900-01-01"
    )
    rows = conn.execute(
        """
        SELECT * FROM matches
        WHERE sport = ?
          AND status = 'finished'
          AND match_date >= ?
          AND home_score IS NOT NULL
          AND away_score IS NOT NULL
        ORDER BY match_date ASC, kickoff_time ASC
        LIMIT 300
        """,
        (sport, min_date),
    ).fetchall()

    dataset: list[dict[str, Any]] = []
    for r in rows:
        odds_sum = get_match_odds_summary(conn, r["id"])
        of = extract_odds_features(odds_sum, sport)
        if not of["has_main_odds"] or of["p_home"] is None or of["p_away"] is None:
            continue
        hs, as_ = int(r["home_score"]), int(r["away_score"])
        if sport == "football":
            y = "1" if hs > as_ else ("X" if hs == as_ else "2")
            fav_y = "1" if of["p_home"] >= of["p_away"] else "2"
        else:
            y = "1" if hs > as_ else "2"
            fav_y = "1" if of["p_home"] >= of["p_away"] else "2"

        ctx = get_match_context_factors(conn, r["id"])
        inj = _injury_impact(conn, r["id"], r["home_team"], r["away_team"])
        dataset.append(
            {
                "id": r["id"],
                "match_date": r["match_date"],
                "p_home": of["p_home"],
                "p_draw": of["p_draw"] or 25.0,
                "p_away": of["p_away"],
                "odds_features": of,
                "ctx": ctx,
                "inj": inj,
                "y": y,
                "fav_y": fav_y,
                "is_upset": y != fav_y,
            }
        )

    if len(dataset) < 3:
        raise ValueError(
            "Kalibrasyon için oranlı bitmiş maç sayısı yetersiz (en az 3 maç gerekir). "
            "Önce Arşiv'den son 7 veya 30 günü çekin."
        )

    # Precompute prior pattern rates for each match
    for idx, item in enumerate(dataset):
        ph, px, pa, n = _fast_pattern_rates(dataset[:idx], item["p_home"], item["match_date"], window_days=7)
        item["pat_h"] = ph
        item["pat_x"] = px
        item["pat_a"] = pa
        item["pat_n"] = n

    baseline_fav_hits = sum(1 for d in dataset if not d["is_upset"])
    baseline_fav_rate = round((baseline_fav_hits / len(dataset)) * 100, 1)
    total_upsets = sum(1 for d in dataset if d["is_upset"])

    grid_results: list[dict[str, Any]] = []
    for label, wm, wp, wu in CANDIDATE_GRID:
        brier_sum = 0.0
        hits = 0
        upset_caught = 0

        for d in dataset:
            upset_eq = compute_upset_equation(sport, d["odds_features"], d["ctx"], d["inj"], w_upset=wu)
            raw_pat_ratio = (wp / (wm + wp)) if (wm + wp) > 0 else 0.35
            cap_pat = 0.45 if d["pat_n"] >= 15 else 0.35
            eff_pat = min(cap_pat, raw_pat_ratio) * (d["pat_n"] / (d["pat_n"] + 8.0)) if d["pat_n"] > 0 else 0.0
            eff_mkt = 1.0 - eff_pat

            ph = (d["p_home"] * eff_mkt + (d["pat_h"] if d["pat_h"] is not None else d["p_home"]) * eff_pat) + upset_eq["shift_home"]
            pa = (d["p_away"] * eff_mkt + (d["pat_a"] if d["pat_a"] is not None else d["p_away"]) * eff_pat) + upset_eq["shift_away"]

            if sport == "football":
                px = (d["p_draw"] * eff_mkt + (d["pat_x"] if d["pat_x"] is not None else d["p_draw"]) * eff_pat) + upset_eq["shift_draw"]
                ph, px, pa = max(2.0, ph), max(2.0, px), max(2.0, pa)
                tot = ph + px + pa
                q1, qx, q2 = ph / tot, px / tot, pa / tot
                y1 = 1.0 if d["y"] == "1" else 0.0
                yx = 1.0 if d["y"] == "X" else 0.0
                y2 = 1.0 if d["y"] == "2" else 0.0
                brier_sum += ((q1 - y1) ** 2 + (qx - yx) ** 2 + (q2 - y2) ** 2) / 3.0
                pred = max((("1", q1), ("X", qx), ("2", q2)), key=lambda t: t[1])[0]
                fav_prob = q1 if d["fav_y"] == "1" else q2
            else:
                ph, pa = max(2.0, ph), max(2.0, pa)
                tot = ph + pa
                q1, q2 = ph / tot, pa / tot
                y1 = 1.0 if d["y"] == "1" else 0.0
                y2 = 1.0 if d["y"] == "2" else 0.0
                brier_sum += ((q1 - y1) ** 2 + (q2 - y2) ** 2) / 2.0
                pred = "1" if q1 >= q2 else "2"
                fav_prob = q1 if d["fav_y"] == "1" else q2

            if pred == d["y"]:
                hits += 1
            if d["is_upset"] and (pred != d["fav_y"] or upset_eq["upset_risk_score"] >= 32.0 or fav_prob < 0.52):
                upset_caught += 1

        brier = round(brier_sum / len(dataset), 4)
        hit_rate = round((hits / len(dataset)) * 100, 1)
        upset_catch = round((upset_caught / total_upsets) * 100, 1) if total_upsets > 0 else 0.0

        grid_results.append(
            {
                "label": label,
                "w_market": wm,
                "w_pattern": wp,
                "w_upset": wu,
                "brier_score": brier,
                "hit_rate": hit_rate,
                "upset_catch_rate": upset_catch,
            }
        )

    grid_results.sort(key=lambda x: (x["brier_score"], -x["upset_catch_rate"], -x["hit_rate"]))
    best = grid_results[0]
    now = utc_now_iso()

    conn.execute(
        """
        INSERT INTO calibration_runs (
            lookback_days, sample_matches, best_w_market, best_w_pattern, best_w_upset,
            brier_score, hit_rate, upset_catch_rate, baseline_fav_hit_rate, grid_json, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            lookback_days,
            len(dataset),
            best["w_market"],
            best["w_pattern"],
            best["w_upset"],
            best["brier_score"],
            best["hit_rate"],
            best["upset_catch_rate"],
            baseline_fav_rate,
            json.dumps(grid_results, ensure_ascii=False),
            now,
        ),
    )

    if apply_best:
        settings = load_settings()
        settings.calibration = CalibrationWeights(
            w_market=best["w_market"],
            w_pattern=best["w_pattern"],
            w_upset=best["w_upset"],
            last_calibrated_at=now,
            sample_matches=len(dataset),
            best_brier_score=best["brier_score"],
            upset_catch_rate=best["upset_catch_rate"],
        )
        save_settings(settings)

    return {
        "lookback_days": lookback_days,
        "sample_matches": len(dataset),
        "total_upsets": total_upsets,
        "baseline_fav_hit_rate": baseline_fav_rate,
        "best": best,
        "grid": grid_results,
        "applied": apply_best,
    }
