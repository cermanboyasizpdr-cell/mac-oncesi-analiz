from __future__ import annotations

from datetime import date, timedelta
import json
import sqlite3
from typing import Any

from app.config import CalibrationWeights, load_settings
from app.db import get_match_context_factors, get_match_odds_summary


def _implied_probs_1x2(
    h: float | None, d: float | None, a: float | None
) -> tuple[float | None, float | None, float | None]:
    if not (h and a and h > 1.0 and a > 1.0):
        return None, None, None
    inv_h = 1.0 / h
    inv_d = (1.0 / d) if (d and d > 1.0) else 0.0
    inv_a = 1.0 / a
    total = inv_h + inv_d + inv_a
    if total <= 0:
        return None, None, None
    return (
        round((inv_h / total) * 100, 1),
        round((inv_d / total) * 100, 1) if inv_d > 0 else None,
        round((inv_a / total) * 100, 1),
    )


def _implied_prob_two_way(o1: float | None, o2: float | None) -> tuple[float | None, float | None]:
    if not (o1 and o2 and o1 > 1.0 and o2 > 1.0):
        return None, None
    i1 = 1.0 / o1
    i2 = 1.0 / o2
    tot = i1 + i2
    return round((i1 / tot) * 100, 1), round((i2 / tot) * 100, 1)


def compute_team_recent_form(
    conn: sqlite3.Connection,
    team_name: str,
    sport: str,
    before_date: str,
    limit: int = 5,
) -> dict[str, Any]:
    rows = conn.execute(
        """
        SELECT home_team, away_team, home_score, away_score, match_date
        FROM matches
        WHERE sport = ?
          AND status = 'finished'
          AND match_date < ?
          AND home_score IS NOT NULL
          AND away_score IS NOT NULL
          AND (home_team = ? OR away_team = ?)
        ORDER BY match_date DESC, kickoff_time DESC
        LIMIT ?
        """,
        (sport, before_date, team_name, team_name, limit),
    ).fetchall()

    if not rows:
        return {
            "games": 0,
            "ppg": None,
            "win_rate": None,
            "avg_scored": None,
            "avg_conceded": None,
            "over25_rate": None,
            "btts_rate": None,
            "wdl": [],
        }

    pts = 0
    wins = 0
    scored = 0
    conceded = 0
    over25 = 0
    btts = 0
    wdl: list[str] = []

    for r in rows:
        is_home = r["home_team"] == team_name
        gf = int(r["home_score"] if is_home else r["away_score"])
        ga = int(r["away_score"] if is_home else r["home_score"])
        scored += gf
        conceded += ga
        if gf > ga:
            wins += 1
            pts += 3 if sport == "football" else 2
            wdl.append("W")
        elif gf == ga:
            pts += 1
            wdl.append("D")
        else:
            wdl.append("L")
        if sport == "football":
            if (gf + ga) >= 3:
                over25 += 1
            if gf > 0 and ga > 0:
                btts += 1

    n = len(rows)
    return {
        "games": n,
        "ppg": round(pts / n, 2),
        "win_rate": round((wins / n) * 100, 1),
        "avg_scored": round(scored / n, 2),
        "avg_conceded": round(conceded / n, 2),
        "over25_rate": round((over25 / n) * 100, 1) if sport == "football" else None,
        "btts_rate": round((btts / n) * 100, 1) if sport == "football" else None,
        "wdl": wdl,
    }


def compute_team_deep_stats(
    conn: sqlite3.Connection,
    team_name: str,
    sport: str,
    before_date: str,
    limit: int = 10,
) -> dict[str, Any]:
    """Compute rich statistical profile (HT/FT splits, goal lines, clean sheets, shot/corner avgs, recent log)."""
    rows = conn.execute(
        """
        SELECT id, match_date, league, home_team, away_team,
               home_score, away_score, ht_home_score, ht_away_score,
               stats_json, quarters_json
        FROM matches
        WHERE sport = ?
          AND status = 'finished'
          AND match_date <= ?
          AND home_score IS NOT NULL
          AND away_score IS NOT NULL
          AND (home_team = ? OR away_team = ?)
        ORDER BY match_date DESC, kickoff_time DESC
        LIMIT ?
        """,
        (sport, before_date, team_name, team_name, limit),
    ).fetchall()

    if not rows:
        return {"games": 0, "recent_matches": [], "splits": {}, "averages": {}}

    n = len(rows)
    wins = draws = losses = 0
    gf_tot = ga_tot = 0
    ht_gf_tot = ht_ga_tot = ht_cnt = 0
    sh_gf_tot = sh_ga_tot = 0
    o15 = o25 = o35 = btts = clean_sheets = failed_to_score = ht_o05 = 0
    home_games = home_wins = home_gf = home_ga = 0
    away_games = away_wins = away_gf = away_ga = 0

    shot_vals: list[float] = []
    sog_vals: list[float] = []
    corner_vals: list[float] = []
    poss_vals: list[float] = []
    foul_vals: list[float] = []
    q_totals = [0.0, 0.0, 0.0, 0.0]
    q_cnt = 0

    recent_matches: list[dict[str, Any]] = []

    for r in rows:
        is_home = r["home_team"] == team_name
        gf = int(r["home_score"] if is_home else r["away_score"])
        ga = int(r["away_score"] if is_home else r["home_score"])
        opp = r["away_team"] if is_home else r["home_team"]

        gf_tot += gf
        ga_tot += ga
        if gf > ga:
            wins += 1
            res_char = "W"
        elif gf == ga:
            draws += 1
            res_char = "D"
        else:
            losses += 1
            res_char = "L"

        if is_home:
            home_games += 1
            home_gf += gf
            home_ga += ga
            if gf > ga:
                home_wins += 1
        else:
            away_games += 1
            away_gf += gf
            away_ga += ga
            if gf > ga:
                away_wins += 1

        if gf == 0:
            failed_to_score += 1
        if ga == 0:
            clean_sheets += 1

        tot_g = gf + ga
        if sport == "football":
            if tot_g >= 2:
                o15 += 1
            if tot_g >= 3:
                o25 += 1
            if tot_g >= 4:
                o35 += 1
            if gf > 0 and ga > 0:
                btts += 1

        ht_str = None
        if r["ht_home_score"] is not None and r["ht_away_score"] is not None:
            ht_gf = int(r["ht_home_score"] if is_home else r["ht_away_score"])
            ht_ga = int(r["ht_away_score"] if is_home else r["ht_home_score"])
            ht_gf_tot += ht_gf
            ht_ga_tot += ht_ga
            sh_gf_tot += max(0, gf - ht_gf)
            sh_ga_tot += max(0, ga - ht_ga)
            ht_cnt += 1
            if (ht_gf + ht_ga) >= 1:
                ht_o05 += 1
            ht_str = f"{r['ht_home_score']}-{r['ht_away_score']}"

        # Pull ESPN/match stats if available
        try:
            st_obj = json.loads(r["stats_json"] or "{}")
        except Exception:
            st_obj = {}
        side_key = "home" if is_home else "away"
        side_st = st_obj.get(side_key) or {}
        if "totalShots" in side_st:
            shot_vals.append(float(side_st["totalShots"]))
        if "shotsOnTarget" in side_st:
            sog_vals.append(float(side_st["shotsOnTarget"]))
        if "wonCorners" in side_st:
            corner_vals.append(float(side_st["wonCorners"]))
        if "possessionPct" in side_st:
            poss_vals.append(float(side_st["possessionPct"]))
        if "foulsCommitted" in side_st:
            foul_vals.append(float(side_st["foulsCommitted"]))

        if sport == "basketball":
            try:
                qs = json.loads(r["quarters_json"] or "[]")
            except Exception:
                qs = []
            if len(qs) >= 4:
                q_cnt += 1
                for qi in range(4):
                    q_totals[qi] += float(qs[qi].get(side_key, 0))

        recent_matches.append(
            {
                "date": r["match_date"],
                "venue": "Ev" if is_home else "Dep",
                "opponent": opp,
                "score": f"{r['home_score']}-{r['away_score']}",
                "ht_score": ht_str,
                "result": res_char,
                "gf": gf,
                "ga": ga,
            }
        )

    def _avg(lst: list[float]) -> float | None:
        return round(sum(lst) / len(lst), 1) if lst else None

    averages: dict[str, Any] = {
        "scored": round(gf_tot / n, 2),
        "conceded": round(ga_tot / n, 2),
        "total_per_game": round((gf_tot + ga_tot) / n, 2),
        "ht_scored": round(ht_gf_tot / ht_cnt, 2) if ht_cnt else None,
        "ht_conceded": round(ht_ga_tot / ht_cnt, 2) if ht_cnt else None,
        "sh_scored": round(sh_gf_tot / ht_cnt, 2) if ht_cnt else None,
        "sh_conceded": round(sh_ga_tot / ht_cnt, 2) if ht_cnt else None,
        "shots": _avg(shot_vals),
        "shots_on_target": _avg(sog_vals),
        "corners": _avg(corner_vals),
        "possession": _avg(poss_vals),
        "fouls": _avg(foul_vals),
        "quarters_avg": [round(q / q_cnt, 1) for q in q_totals] if q_cnt else [],
    }

    rates: dict[str, Any] = {
        "win_pct": round(wins / n * 100, 1),
        "draw_pct": round(draws / n * 100, 1),
        "loss_pct": round(losses / n * 100, 1),
        "clean_sheet_pct": round(clean_sheets / n * 100, 1),
        "failed_to_score_pct": round(failed_to_score / n * 100, 1),
    }
    if sport == "football":
        rates.update(
            {
                "over15_pct": round(o15 / n * 100, 1),
                "over25_pct": round(o25 / n * 100, 1),
                "over35_pct": round(o35 / n * 100, 1),
                "btts_pct": round(btts / n * 100, 1),
                "ht_over05_pct": round(ht_o05 / ht_cnt * 100, 1) if ht_cnt else None,
            }
        )

    splits = {
        "home": {
            "games": home_games,
            "win_pct": round(home_wins / home_games * 100, 1) if home_games else None,
            "avg_scored": round(home_gf / home_games, 2) if home_games else None,
            "avg_conceded": round(home_ga / home_games, 2) if home_games else None,
        },
        "away": {
            "games": away_games,
            "win_pct": round(away_wins / away_games * 100, 1) if away_games else None,
            "avg_scored": round(away_gf / away_games, 2) if away_games else None,
            "avg_conceded": round(away_ga / away_games, 2) if away_games else None,
        },
    }

    return {
        "games": n,
        "record": {"wins": wins, "draws": draws, "losses": losses},
        "averages": averages,
        "rates": rates,
        "splits": splits,
        "recent_matches": recent_matches,
    }


def extract_odds_features(odds_summary: dict[str, Any], sport: str) -> dict[str, Any]:
    main_key = "1X2" if "1X2" in odds_summary else ("ML" if "ML" in odds_summary else None)
    main = odds_summary.get(main_key) if main_key else None
    latest = (main or {}).get("latest") or {}
    opening = (main or {}).get("opening") or {}

    h_odd = latest.get("home_odd")
    d_odd = latest.get("draw_odd")
    a_odd = latest.get("away_odd")
    p_home, p_draw, p_away = _implied_probs_1x2(h_odd, d_odd, a_odd)

    home_drift = None
    away_drift = None
    if opening.get("home_odd") and h_odd:
        home_drift = round(((h_odd - opening["home_odd"]) / opening["home_odd"]) * 100, 1)
    if opening.get("away_odd") and a_odd:
        away_drift = round(((a_odd - opening["away_odd"]) / opening["away_odd"]) * 100, 1)

    ou = odds_summary.get("OU_2_5") or odds_summary.get("TOTAL") or {}
    ou_latest = ou.get("latest") or {}
    p_over, p_under = _implied_prob_two_way(ou_latest.get("over_odd"), ou_latest.get("under_odd"))

    return {
        "has_main_odds": bool(h_odd and a_odd),
        "home_odd": h_odd,
        "draw_odd": d_odd,
        "away_odd": a_odd,
        "p_home": p_home,
        "p_draw": p_draw,
        "p_away": p_away,
        "home_drift_pct": home_drift,
        "away_drift_pct": away_drift,
        "over_odd": ou_latest.get("over_odd"),
        "under_odd": ou_latest.get("under_odd"),
        "line_value": ou_latest.get("line_value") or (2.5 if sport == "football" else None),
        "p_over": p_over,
        "p_under": p_under,
    }


def _injury_impact(conn: sqlite3.Connection, match_id: str, home_team: str, away_team: str) -> dict[str, Any]:
    rows = conn.execute(
        "SELECT team, kind, severity FROM match_news_injuries WHERE match_id = ?",
        (match_id,),
    ).fetchall()
    weights = {"high": 1.0, "medium": 0.5, "low": 0.15}
    home_imp = 0.0
    away_imp = 0.0
    inj_count = 0

    h_tok = home_team.lower().split()[0]
    a_tok = away_team.lower().split()[0]

    for r in rows:
        if r["kind"] not in ("injury", "suspension"):
            continue
        inj_count += 1
        w = weights.get(r["severity"], 0.3)
        t_low = (r["team"] or "").lower()
        if h_tok and h_tok in t_low:
            home_imp += w
        elif a_tok and a_tok in t_low:
            away_imp += w
        else:
            home_imp += w * 0.25
            away_imp += w * 0.25

    return {
        "home_impact": round(home_imp, 2),
        "away_impact": round(away_imp, 2),
        "injury_items": inj_count,
    }


def compute_upset_equation(
    sport: str,
    odds_features: dict[str, Any],
    context_factors: dict[str, Any],
    injuries: dict[str, Any],
    w_upset: float = 0.20,
) -> dict[str, Any]:
    """Explicit Ters Sonuc (Upset) Equation.

    Combines 5 non-statistical upset drivers:
    1. Bogey team / H2H historical trap (e.g., Kasimpasa vs Besiktas)
    2. Post-international-break fatigue & national-team player load
    3. Weather penalty against technical/heavy favorite
    4. Points-need / motivation asymmetry
    5. Injury & suspension asymmetry
    """
    p_h = odds_features.get("p_home")
    p_a = odds_features.get("p_away")
    if p_h is not None and p_a is not None:
        if p_h >= p_a + 6.0:
            fav_side = "home"
        elif p_a >= p_h + 6.0:
            fav_side = "away"
        else:
            fav_side = "balanced"
    else:
        fav_side = "balanced"

    # 1) Bogey H2H score: negative = anti-home, positive = anti-away (pro-home)
    bogey_raw = float(context_factors.get("bogey_score") or 0.0)
    if fav_side == "home":
        bogey_upset = max(-0.35, -bogey_raw)
    elif fav_side == "away":
        bogey_upset = max(-0.35, bogey_raw)
    else:
        bogey_upset = abs(bogey_raw) * 0.3

    # 2) Post-international break & national players
    is_intl = bool(context_factors.get("is_post_international"))
    h_intl = int(context_factors.get("home_intl_players") or 0)
    a_intl = int(context_factors.get("away_intl_players") or 0)
    if fav_side == "home":
        intl_diff = max(0, h_intl - a_intl)
    elif fav_side == "away":
        intl_diff = max(0, a_intl - h_intl)
    else:
        intl_diff = abs(h_intl - a_intl) // 2

    intl_mult = 1.0 if is_intl else 0.3
    intl_upset = min(0.95, (0.35 if is_intl else 0.0) + (intl_diff * 0.06 * intl_mult))

    # 3) Weather penalty against favorite (0..1)
    weather_pen = float(context_factors.get("weather_fav_penalty") or 0.0)
    weather_upset = weather_pen if fav_side != "balanced" else weather_pen * 0.35

    # 4) Points need / motivation asymmetry
    h_need = float(context_factors.get("home_need_score") if context_factors.get("home_need_score") is not None else 5.0)
    a_need = float(context_factors.get("away_need_score") if context_factors.get("away_need_score") is not None else 5.0)
    if fav_side == "home":
        need_gap = a_need - h_need  # positive if underdog needs points more
    elif fav_side == "away":
        need_gap = h_need - a_need
    else:
        need_gap = 0.0
    motivation_upset = max(-0.35, min(0.85, need_gap / 6.0))

    # 5) Injury asymmetry against favorite
    h_inj = float(injuries.get("home_impact") or 0.0)
    a_inj = float(injuries.get("away_impact") or 0.0)
    if fav_side == "home":
        inj_gap = h_inj - a_inj
    elif fav_side == "away":
        inj_gap = a_inj - h_inj
    else:
        inj_gap = 0.0
    injury_upset = max(-0.30, min(0.85, inj_gap * 0.35))

    components = [
        {
            "key": "bogey_h2h",
            "label": "Ters Takım / H2H Faktörü",
            "weight": 0.28,
            "score": round(bogey_upset, 2),
            "detail": context_factors.get("bogey_note") or f"H2H skoru: {bogey_raw:+.2f}",
        },
        {
            "key": "international",
            "label": "Milli Maç Dönüşü & Milli Oyuncu",
            "weight": 0.22,
            "score": round(intl_upset, 2),
            "detail": (
                f"Milli ara sonrası: {'Evet' if is_intl else 'Hayır'} | "
                f"Milli oyuncu: Ev {h_intl} - Dep {a_intl}"
            ),
        },
        {
            "key": "weather",
            "label": "Hava Koşulları (Favoriye Etki)",
            "weight": 0.16,
            "score": round(weather_upset, 2),
            "detail": (
                f"{context_factors.get('weather_city') or 'Şehir belirtilmedi'}: "
                f"{context_factors.get('weather_temp_c') if context_factors.get('weather_temp_c') is not None else '-'}°C, "
                f"Yağış {context_factors.get('weather_precip_mm') if context_factors.get('weather_precip_mm') is not None else '-'}mm, "
                f"Rüzgar {context_factors.get('weather_wind_kmh') if context_factors.get('weather_wind_kmh') is not None else '-'}km/s"
            ),
        },
        {
            "key": "motivation",
            "label": "Puana İhtiyaç / Motivasyon",
            "weight": 0.20,
            "score": round(motivation_upset, 2),
            "detail": f"Ev ihtiyacı: {h_need:.1f}/10 vs Dep ihtiyacı: {a_need:.1f}/10",
        },
        {
            "key": "injuries",
            "label": "Sakatlık & Eksik Asimetrisi",
            "weight": 0.14,
            "score": round(injury_upset, 2),
            "detail": f"Eksik skoru: Ev {h_inj:.1f} - Dep {a_inj:.1f}",
        },
    ]

    raw_pressure = sum(c["weight"] * c["score"] for c in components)
    upset_risk_score = round(max(0.0, min(100.0, (raw_pressure + 0.15) * 95.0)), 1)

    # Convert upset pressure into probability point shifts scaled by calibrated w_upset
    max_shift = max(4.0, min(32.0, w_upset * 85.0))
    fav_shift = round(raw_pressure * max_shift, 1)

    shift_home = 0.0
    shift_draw = 0.0
    shift_away = 0.0
    if fav_side == "home":
        shift_home = -fav_shift
        if sport == "football":
            shift_draw = round(fav_shift * 0.45, 1)
            shift_away = round(fav_shift * 0.55, 1)
        else:
            shift_away = fav_shift
    elif fav_side == "away":
        shift_away = -fav_shift
        if sport == "football":
            shift_draw = round(fav_shift * 0.45, 1)
            shift_home = round(fav_shift * 0.55, 1)
        else:
            shift_home = fav_shift

    # Adverse weather suppresses Over 2.5 goals
    shift_over = round(-(weather_pen * max_shift * 0.55), 1) if sport == "football" else 0.0

    return {
        "favorite_side": fav_side,
        "raw_pressure": round(raw_pressure, 3),
        "upset_risk_score": upset_risk_score,
        "shift_home": shift_home,
        "shift_draw": shift_draw,
        "shift_away": shift_away,
        "shift_over": shift_over,
        "components": components,
    }


def _similarity_score(
    target_odds: dict[str, Any],
    cand_odds: dict[str, Any],
    target_league: str,
    cand_league: str,
    target_form_diff: float | None,
    cand_form_diff: float | None,
) -> float:
    score = 0.0
    weight_sum = 0.0

    if target_odds["p_home"] is not None and cand_odds["p_home"] is not None:
        diff_h = abs(target_odds["p_home"] - cand_odds["p_home"])
        diff_a = abs((target_odds["p_away"] or 0) - (cand_odds["p_away"] or 0))
        sim_ml = max(0.0, 100.0 - ((diff_h + diff_a) * 1.85))
        score += sim_ml * 0.50
        weight_sum += 0.50

    if target_odds["p_over"] is not None and cand_odds["p_over"] is not None:
        diff_ou = abs(target_odds["p_over"] - cand_odds["p_over"])
        sim_ou = max(0.0, 100.0 - (diff_ou * 2.0))
        score += sim_ou * 0.22
        weight_sum += 0.22

    if target_form_diff is not None and cand_form_diff is not None:
        diff_f = abs(target_form_diff - cand_form_diff)
        sim_f = max(0.0, 100.0 - (diff_f * 28.0))
        score += sim_f * 0.18
        weight_sum += 0.18

    t_country = target_league.split("-")[0].strip().lower()
    c_country = cand_league.split("-")[0].strip().lower()
    if target_league.lower() == cand_league.lower():
        score += 100.0 * 0.10
        weight_sum += 0.10
    elif t_country and t_country == c_country:
        score += 65.0 * 0.10
        weight_sum += 0.10
    else:
        score += 30.0 * 0.10
        weight_sum += 0.10

    if weight_sum == 0:
        return 0.0
    return round(score / weight_sum, 1)


def _verdict_from_confidence(
    conf: float,
    edge: float | None,
    odd_val: float | None = None,
    prob: float = 0.0,
    market: str = "",
) -> str:
    if odd_val is not None:
        is_two_way = "2.5" in market
        min_edge = 3.5 if is_two_way else 3.0
        min_prob = 54.0 if is_two_way else 52.0
        min_odd = 1.50
        if min_odd <= odd_val <= 2.50 and (edge is not None and edge >= min_edge) and prob >= min_prob and conf >= 56.0:
            return "Güçlü Uyum"
        if odd_val >= 1.45 and (edge is not None and edge >= 2.0) and prob >= 50.0 and conf >= 54.0:
            return "Orta Değer"
        if conf >= 44.0 and odd_val >= 1.35:
            return "Riskli"
        return "Pas Geç"

    if conf >= 68 and (edge is None or edge >= 1.5):
        return "Güçlü Uyum"
    if conf >= 54 and (edge is None or edge >= -3.0):
        return "Orta Değer"
    if conf >= 42:
        return "Riskli"
    return "Pas Geç"


def analyze_match_patterns(
    conn: sqlite3.Connection,
    match_id: str,
    lookback_days: int = 7,
    weights_override: CalibrationWeights | None = None,
    include_deep_stats: bool = True,
) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone()
    if not row:
        raise ValueError("Maç bulunamadı")

    cal = weights_override or load_settings().calibration
    w_sum = cal.w_market + cal.w_pattern + cal.w_upset
    w_mkt = cal.w_market / w_sum if w_sum > 0 else 0.45
    w_pat = cal.w_pattern / w_sum if w_sum > 0 else 0.35
    w_ups = cal.w_upset / w_sum if w_sum > 0 else 0.20

    sport = row["sport"]
    match_date = row["match_date"]
    home_team = row["home_team"]
    away_team = row["away_team"]

    odds_summary = get_match_odds_summary(conn, match_id)
    target_odds = extract_odds_features(odds_summary, sport)
    home_form = compute_team_recent_form(conn, home_team, sport, match_date, limit=5)
    away_form = compute_team_recent_form(conn, away_team, sport, match_date, limit=5)
    if include_deep_stats:
        home_deep = compute_team_deep_stats(conn, home_team, sport, match_date, limit=10)
        away_deep = compute_team_deep_stats(conn, away_team, sport, match_date, limit=10)
        h2h_rows = conn.execute(
            """
            SELECT match_date, league, home_team, away_team, home_score, away_score, ht_home_score, ht_away_score
            FROM matches
            WHERE sport = ?
              AND status = 'finished'
              AND match_date < ?
              AND home_score IS NOT NULL
              AND away_score IS NOT NULL
              AND ((home_team = ? AND away_team = ?) OR (home_team = ? AND away_team = ?))
            ORDER BY match_date DESC
            LIMIT 10
            """,
            (sport, match_date, home_team, away_team, away_team, home_team),
        ).fetchall()
        h2h_history = [dict(h) for h in h2h_rows]
    else:
        home_deep = {"games": 0, "recent_matches": [], "splits": {}, "averages": {}}
        away_deep = {"games": 0, "recent_matches": [], "splits": {}, "averages": {}}
        h2h_history = []
    injuries = _injury_impact(conn, match_id, home_team, away_team)
    context_factors = get_match_context_factors(conn, match_id)
    upset_eq = compute_upset_equation(sport, target_odds, context_factors, injuries, w_upset=w_ups)

    target_form_diff = (
        (home_form["ppg"] - away_form["ppg"])
        if (home_form["ppg"] is not None and away_form["ppg"] is not None)
        else None
    )

    params: list[Any] = [sport, match_id, match_date]
    date_filter = ""
    if lookback_days > 0:
        ref_dt = date.fromisoformat(match_date)
        min_date = (ref_dt - timedelta(days=lookback_days)).isoformat()
        date_filter = "AND match_date >= ?"
        params.append(min_date)

    candidates = conn.execute(
        f"""
        SELECT * FROM matches
        WHERE sport = ?
          AND id != ?
          AND status = 'finished'
          AND match_date < ?
          {date_filter}
          AND home_score IS NOT NULL
          AND away_score IS NOT NULL
        ORDER BY match_date DESC, kickoff_time DESC
        LIMIT ?
        """,
        [*params, 200 if include_deep_stats else 80],
    ).fetchall()

    matched_history: list[dict[str, Any]] = []
    for cand in candidates:
        c_odds_sum = get_match_odds_summary(conn, cand["id"])
        c_odds = extract_odds_features(c_odds_sum, sport)

        if target_odds["has_main_odds"] and not c_odds["has_main_odds"]:
            if cand["league"] != row["league"]:
                continue

        c_h_form = compute_team_recent_form(conn, cand["home_team"], sport, cand["match_date"], limit=5)
        c_a_form = compute_team_recent_form(conn, cand["away_team"], sport, cand["match_date"], limit=5)
        c_form_diff = (
            (c_h_form["ppg"] - c_a_form["ppg"])
            if (c_h_form["ppg"] is not None and c_a_form["ppg"] is not None)
            else None
        )

        sim = _similarity_score(
            target_odds,
            c_odds,
            row["league"],
            cand["league"],
            target_form_diff,
            c_form_diff,
        )
        if sim < 64.0:
            continue

        hs = int(cand["home_score"])
        as_ = int(cand["away_score"])
        ht_h = cand["ht_home_score"]
        ht_a = cand["ht_away_score"]
        matched_history.append(
            {
                "id": cand["id"],
                "match_date": cand["match_date"],
                "league": cand["league"],
                "home_team": cand["home_team"],
                "away_team": cand["away_team"],
                "home_score": hs,
                "away_score": as_,
                "ht_score": f"{ht_h}-{ht_a}" if ht_h is not None and ht_a is not None else None,
                "similarity": sim,
                "home_odd": c_odds["home_odd"],
                "draw_odd": c_odds["draw_odd"],
                "away_odd": c_odds["away_odd"],
                "over_odd": c_odds["over_odd"],
                "under_odd": c_odds["under_odd"],
                "total_points": hs + as_,
                "is_home_win": hs > as_,
                "is_draw": hs == as_,
                "is_away_win": as_ > hs,
                "is_over25": (hs + as_) >= 3 if sport == "football" else None,
                "is_btts": (hs > 0 and as_ > 0) if sport == "football" else None,
            }
        )

    matched_history.sort(key=lambda x: (x["similarity"], x["match_date"]), reverse=True)
    top_matches = matched_history[:20]
    n = len(top_matches)
    reliability = "Yüksek Örneklem" if n >= 10 else ("Orta Örneklem" if n >= 5 else "Düşük Örneklem")

    empirical: dict[str, Any] = {"sample_size": n, "reliability": reliability}
    insights: list[str] = []
    scale: list[dict[str, Any]] = []

    # Effective market vs pattern weights with Bayesian shrinkage for small samples
    raw_pat_ratio = (w_pat / (w_mkt + w_pat)) if (w_mkt + w_pat) > 0 else 0.35
    cap_pat = 0.45 if n >= 15 else 0.35
    eff_pat_share = min(cap_pat, raw_pat_ratio) * (n / (n + 8.0)) if n > 0 else 0.0
    eff_mkt_share = 1.0 - eff_pat_share
    min_form_games = min(home_form["games"], away_form["games"])
    form_reliability = min(1.0, min_form_games / 4.0) if min_form_games > 0 else 0.0
    form_adj = max(-5.0, min(5.0, (target_form_diff or 0.0) * 2.2 * form_reliability))

    if sport == "football":
        hw_cnt = sum(1 for m in top_matches if m["is_home_win"])
        dr_cnt = sum(1 for m in top_matches if m["is_draw"])
        aw_cnt = sum(1 for m in top_matches if m["is_away_win"])
        ov_cnt = sum(1 for m in top_matches if m["is_over25"])
        bt_cnt = sum(1 for m in top_matches if m["is_btts"])

        def pct(c: int) -> float | None:
            return round((c / n) * 100, 1) if n > 0 else None

        empirical.update(
            {
                "home_win_pct": pct(hw_cnt),
                "draw_pct": pct(dr_cnt),
                "away_win_pct": pct(aw_cnt),
                "over25_pct": pct(ov_cnt),
                "under25_pct": pct(n - ov_cnt) if n > 0 else None,
                "btts_yes_pct": pct(bt_cnt),
                "avg_total_goals": round(sum(m["total_points"] for m in top_matches) / n, 2) if n > 0 else None,
            }
        )

        window_label = f"Son {lookback_days} gün" if lookback_days > 0 else "Tüm arşiv"
        if n > 0:
            insights.append(
                f"{window_label} içinde benzer oran ve form profilindeki {n} maçta "
                f"MS1 %{empirical['home_win_pct']} ({hw_cnt}/{n}), "
                f"2.5 Üst %{empirical['over25_pct']} ({ov_cnt}/{n}), "
                f"KG Var %{empirical['btts_yes_pct']} ({bt_cnt}/{n}) gerçekleşti."
            )
        else:
            insights.append(
                f"{window_label} penceresinde yeterli benzer geçmiş maç bulunamadı; "
                "Arşiv Tarayıcı üzerinden geçmiş günleri senkronize edebilirsiniz."
            )

        if upset_eq["upset_risk_score"] >= 52:
            insights.append(
                f"Ters Sonuç Denklemi yüksek sürpriz riski üretiyor (%{upset_eq['upset_risk_score']}): "
                f"favoriden {abs(upset_eq['shift_home'] or upset_eq['shift_away']):.1f} puan olasılık düşüldü."
            )
        if target_odds["home_drift_pct"] is not None and abs(target_odds["home_drift_pct"]) >= 4.0:
            direction = "düştü" if target_odds["home_drift_pct"] < 0 else "yükseldi"
            insights.append(
                f"Ev sahibi oranı açılıştan bu yana %{abs(target_odds['home_drift_pct'])} {direction}."
            )

        def _blend(mkt_p: float | None, pat_p: float | None, shift: float) -> float:
            if mkt_p is not None and pat_p is not None:
                base = (mkt_p * eff_mkt_share) + (pat_p * eff_pat_share)
            elif pat_p is not None:
                base = pat_p
            elif mkt_p is not None:
                base = mkt_p
            else:
                base = 33.3
            return max(4.0, min(92.0, base + shift))

        # Normalize 1X2 probabilities cleanly to sum ~100%
        raw_1 = _blend(target_odds["p_home"], empirical["home_win_pct"], form_adj + upset_eq["shift_home"])
        raw_x = _blend(target_odds["p_draw"], empirical["draw_pct"], upset_eq["shift_draw"])
        raw_2 = _blend(target_odds["p_away"], empirical["away_win_pct"], -form_adj + upset_eq["shift_away"])
        sum_1x2 = raw_1 + raw_x + raw_2
        p1 = round((raw_1 / sum_1x2) * 100, 1)
        px = round((raw_x / sum_1x2) * 100, 1)
        p2 = round(100.0 - p1 - px, 1)

        raw_ou_form = (((home_form["over25_rate"] or 50) + (away_form["over25_rate"] or 50)) / 2 - 50) * 0.14 * form_reliability
        ou_form_shift = max(-4.5, min(4.5, raw_ou_form))
        p_ov = round(_blend(target_odds["p_over"], empirical["over25_pct"], ou_form_shift + upset_eq["shift_over"]), 1)
        p_un = round(100.0 - p_ov, 1)
        raw_btts_form = (((home_form["btts_rate"] or 50) + (away_form["btts_rate"] or 50)) / 2 - 50) * 0.16 * form_reliability
        p_btts = round(
            _blend(None, empirical["btts_yes_pct"], max(-4.5, min(4.5, raw_btts_form)) + upset_eq["shift_over"] * 0.5),
            1,
        )

        markets_spec = [
            ("MS 1 (Ev Sahibi)", p1, target_odds["p_home"], empirical["home_win_pct"], target_odds["home_odd"]),
            ("MS X (Beraberlik)", px, target_odds["p_draw"], empirical["draw_pct"], target_odds["draw_odd"]),
            ("MS 2 (Deplasman)", p2, target_odds["p_away"], empirical["away_win_pct"], target_odds["away_odd"]),
            ("2.5 Üst", p_ov, target_odds["p_over"], empirical["over25_pct"], target_odds["over_odd"]),
            ("2.5 Alt", p_un, target_odds["p_under"], empirical["under25_pct"], target_odds["under_odd"]),
            ("KG Var", p_btts, None, empirical["btts_yes_pct"], None),
        ]

        sample_bonus = min(14.0, n * 1.4)
        for label, prob, mkt_p, pat_p, odd_val in markets_spec:
            edge = round(prob - mkt_p, 1) if mkt_p is not None else None
            conf = round(max(15.0, min(95.0, (prob * 0.78) + sample_bonus + (max(0.0, edge or 0.0) * 0.8))), 1)
            scale.append(
                {
                    "market": label,
                    "odd": odd_val,
                    "probability": prob,
                    "market_implied": mkt_p,
                    "pattern_rate": pat_p,
                    "edge_pct": edge,
                    "confidence": conf,
                    "verdict": _verdict_from_confidence(conf, edge, odd_val, prob, label),
                }
            )
    else:
        hw_cnt = sum(1 for m in top_matches if m["is_home_win"])
        aw_cnt = sum(1 for m in top_matches if m["is_away_win"])
        avg_tot = round(sum(m["total_points"] for m in top_matches) / n, 1) if n > 0 else None
        avg_margin = round(sum((m["home_score"] - m["away_score"]) for m in top_matches) / n, 1) if n > 0 else None

        empirical.update(
            {
                "home_win_pct": round((hw_cnt / n) * 100, 1) if n > 0 else None,
                "away_win_pct": round((aw_cnt / n) * 100, 1) if n > 0 else None,
                "avg_total_points": avg_tot,
                "avg_home_margin": avg_margin,
            }
        )

        window_label = f"Son {lookback_days} gün" if lookback_days > 0 else "Tüm arşiv"
        if n > 0:
            insights.append(
                f"{window_label} içinde benzer profildeki {n} basketbol maçında "
                f"Ev Sahibi %{empirical['home_win_pct']} ({hw_cnt}/{n}) kazandı; "
                f"ortalama toplam sayı {avg_tot}."
            )
        else:
            insights.append(
                f"{window_label} penceresinde benzer basketbol maçı bulunamadı; arşiv taramasını çalıştırabilirsiniz."
            )

        def _blend_ml(mkt_p: float | None, pat_p: float | None, shift: float) -> float:
            if mkt_p is not None and pat_p is not None:
                base = (mkt_p * eff_mkt_share) + (pat_p * eff_pat_share)
            elif pat_p is not None:
                base = pat_p
            elif mkt_p is not None:
                base = mkt_p
            else:
                base = 50.0
            return max(6.0, min(94.0, base + shift))

        r_h = _blend_ml(target_odds["p_home"], empirical["home_win_pct"], form_adj + upset_eq["shift_home"])
        r_a = _blend_ml(target_odds["p_away"], empirical["away_win_pct"], -form_adj + upset_eq["shift_away"])
        ph = round((r_h / (r_h + r_a)) * 100, 1)
        pa = round(100.0 - ph, 1)

        sample_bonus = min(14.0, n * 1.4)
        for label, prob, mkt_p, pat_p, odd_val in (
            ("Ev Sahibi Kazanır (ML)", ph, target_odds["p_home"], empirical["home_win_pct"], target_odds["home_odd"]),
            ("Deplasman Kazanır (ML)", pa, target_odds["p_away"], empirical["away_win_pct"], target_odds["away_odd"]),
        ):
            edge = round(prob - mkt_p, 1) if mkt_p is not None else None
            conf = round(max(15.0, min(95.0, (prob * 0.78) + sample_bonus + (max(0.0, edge or 0.0) * 0.8))), 1)
            scale.append(
                {
                    "market": label,
                    "odd": odd_val,
                    "probability": prob,
                    "market_implied": mkt_p,
                    "pattern_rate": pat_p,
                    "edge_pct": edge,
                    "confidence": conf,
                    "verdict": _verdict_from_confidence(conf, edge, odd_val, prob, label),
                }
            )

    scale.sort(key=lambda x: x["confidence"], reverse=True)
    top_pick = scale[0] if scale else None
    overall_alignment = round(top_pick["confidence"], 1) if top_pick else 0.0

    return {
        "match_id": match_id,
        "lookback_days": lookback_days,
        "weights_used": {
            "w_market": round(w_mkt, 2),
            "w_pattern": round(w_pat, 2),
            "w_upset": round(w_ups, 2),
        },
        "overall_alignment": overall_alignment,
        "top_pick": top_pick,
        "odds_features": target_odds,
        "odds_summary": odds_summary,
        "home_form": home_form,
        "away_form": away_form,
        "home_deep_stats": home_deep,
        "away_deep_stats": away_deep,
        "h2h_history": h2h_history,
        "injury_impact": injuries,
        "context_factors": context_factors,
        "upset_equation": upset_eq,
        "empirical": empirical,
        "insights": insights,
        "prediction_scale": scale,
        "matched_matches": top_matches,
        "stats": json.loads(row["stats_json"] or "{}"),
        "records": json.loads(row["records_json"] or "{}"),
        "quarters": json.loads(row["quarters_json"] or "[]"),
    }


def compute_pattern_matrix(conn: sqlite3.Connection, lookback_days: int = 7) -> dict[str, Any]:
    """Compute segmented historical pattern tables for Football (odds bands + HT/FT) & Basketball."""
    min_date = (
        (date.today() - timedelta(days=lookback_days)).isoformat()
        if lookback_days > 0
        else "1900-01-01"
    )
    rows = conn.execute(
        """
        SELECT m.id, m.sport, m.league, m.match_date, m.home_team, m.away_team,
               m.home_score, m.away_score, m.ht_home_score, m.ht_away_score,
               (SELECT o.home_odd FROM odds_snapshots o WHERE o.match_id = m.id AND o.market IN ('1X2', 'ML') ORDER BY o.id DESC LIMIT 1) as h_odd,
               (SELECT o.draw_odd FROM odds_snapshots o WHERE o.match_id = m.id AND o.market IN ('1X2', 'ML') ORDER BY o.id DESC LIMIT 1) as d_odd,
               (SELECT o.away_odd FROM odds_snapshots o WHERE o.match_id = m.id AND o.market IN ('1X2', 'ML') ORDER BY o.id DESC LIMIT 1) as a_odd,
               (SELECT o.over_odd FROM odds_snapshots o WHERE o.match_id = m.id AND o.market IN ('OU_2_5', 'TOTAL') ORDER BY o.id DESC LIMIT 1) as over_odd
        FROM matches m
        WHERE m.status = 'finished'
          AND m.match_date >= ?
          AND m.home_score IS NOT NULL
          AND m.away_score IS NOT NULL
        """,
        (min_date,),
    ).fetchall()

    bands_def: list[tuple[str, Any]] = [
        ("Ağır Ev Favorisi (1.10 - 1.45)", lambda r: r["h_odd"] and 1.10 <= r["h_odd"] <= 1.45),
        ("Net Ev Favorisi (1.46 - 1.85)", lambda r: r["h_odd"] and 1.46 <= r["h_odd"] <= 1.85),
        ("Dengeli Ev (1.86 - 2.40)", lambda r: r["h_odd"] and 1.86 <= r["h_odd"] <= 2.40),
        ("Deplasman Favorisi (Dep ≤ 1.85)", lambda r: r["a_odd"] and r["a_odd"] <= 1.85),
        ("Açık / Yüksek Skor Beklentisi (2.5Ü ≤ 1.65)", lambda r: r["over_odd"] and r["over_odd"] <= 1.65),
    ]

    fb_rows = [dict(r) for r in rows if r["sport"] == "football"]
    bk_rows = [dict(r) for r in rows if r["sport"] == "basketball"]

    football_bands: list[dict[str, Any]] = []
    for label, pred_fn in bands_def:
        sub = [r for r in fb_rows if pred_fn(r)]
        n = len(sub)
        if n == 0:
            football_bands.append({"band": label, "n": 0})
            continue
        ms1 = sum(1 for r in sub if r["home_score"] > r["away_score"])
        msx = sum(1 for r in sub if r["home_score"] == r["away_score"])
        ms2 = sum(1 for r in sub if r["away_score"] > r["home_score"])
        ov25 = sum(1 for r in sub if (r["home_score"] + r["away_score"]) >= 3)
        btts = sum(1 for r in sub if r["home_score"] > 0 and r["away_score"] > 0)
        ht_rows = [r for r in sub if r["ht_home_score"] is not None and r["ht_away_score"] is not None]
        ht_o05 = (
            round(
                sum(1 for r in ht_rows if (r["ht_home_score"] + r["ht_away_score"]) >= 1)
                / len(ht_rows)
                * 100,
                1,
            )
            if ht_rows
            else None
        )
        football_bands.append(
            {
                "band": label,
                "n": n,
                "ms1_pct": round(ms1 / n * 100, 1),
                "msx_pct": round(msx / n * 100, 1),
                "ms2_pct": round(ms2 / n * 100, 1),
                "over25_pct": round(ov25 / n * 100, 1),
                "btts_pct": round(btts / n * 100, 1),
                "ht_over05_pct": ht_o05,
            }
        )

    # HT / FT distribution
    ht_ft_counts: dict[str, int] = {}
    ht_ft_total = 0
    for r in fb_rows:
        if r["ht_home_score"] is None or r["ht_away_score"] is None:
            continue
        ht_ft_total += 1
        ht_res = "1" if r["ht_home_score"] > r["ht_away_score"] else ("X" if r["ht_home_score"] == r["ht_away_score"] else "2")
        ft_res = "1" if r["home_score"] > r["away_score"] else ("X" if r["home_score"] == r["away_score"] else "2")
        key = f"{ht_res}/{ft_res}"
        ht_ft_counts[key] = ht_ft_counts.get(key, 0) + 1

    ht_ft_dist = [
        {"pattern": k, "count": v, "pct": round(v / ht_ft_total * 100, 1)}
        for k, v in sorted(ht_ft_counts.items(), key=lambda item: item[1], reverse=True)
    ]

    # Basketball summary patterns
    bk_n = len(bk_rows)
    bk_ht_rows = [r for r in bk_rows if r["ht_home_score"] is not None and r["ht_away_score"] is not None]
    bk_ht_hold = (
        sum(
            1
            for r in bk_ht_rows
            if (r["ht_home_score"] > r["ht_away_score"] and r["home_score"] > r["away_score"])
            or (r["ht_away_score"] > r["ht_home_score"] and r["away_score"] > r["home_score"])
        )
    )
    basketball_patterns = {
        "n": bk_n,
        "home_win_pct": round(sum(1 for r in bk_rows if r["home_score"] > r["away_score"]) / bk_n * 100, 1) if bk_n else None,
        "avg_total_pts": round(sum(r["home_score"] + r["away_score"] for r in bk_rows) / bk_n, 1) if bk_n else None,
        "high_tempo_165_pct": round(sum(1 for r in bk_rows if (r["home_score"] + r["away_score"]) >= 165) / bk_n * 100, 1) if bk_n else None,
        "ht_leader_hold_pct": round(bk_ht_hold / len(bk_ht_rows) * 100, 1) if bk_ht_rows else None,
    }

    return {
        "lookback_days": lookback_days,
        "football_total": len(fb_rows),
        "football_bands": football_bands,
        "ht_ft_total": ht_ft_total,
        "ht_ft_distribution": ht_ft_dist,
        "basketball_patterns": basketball_patterns,
    }
