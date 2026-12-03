from __future__ import annotations

from datetime import datetime
import sqlite3
from typing import Any

import httpx

from app.db import record_odds_snapshot, upsert_match


MACKOLIK_URL = "https://vd.mackolik.com/livedata"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Referer": "https://www.mackolik.com/",
}


def _to_float(val: Any) -> float | None:
    try:
        num = float(str(val).replace(",", "."))
        return num if num > 1.0 else None
    except Exception:
        return None


def _to_int(val: Any) -> int | None:
    try:
        return int(val)
    except Exception:
        return None


def _parse_ht_score(ht_str: Any) -> tuple[int | None, int | None]:
    if not isinstance(ht_str, str) or "-" not in ht_str:
        return None, None
    parts = ht_str.strip().split("-")
    if len(parts) != 2:
        return None, None
    return _to_int(parts[0].strip()), _to_int(parts[1].strip())


def _map_status(sport: str, code: int, detail: str) -> str:
    detail_up = (detail or "").upper()
    if detail_up in ("MS", "UZ", "PEN") or code in (4, 6, 7, 13):
        return "finished"
    if sport == "football" and code in (1, 2, 3, 5):
        return "live"
    if sport == "basketball" and code in (14, 15, 16, 17, 18):
        return "live"
    return "scheduled"


def sync_mackolik_date(conn: sqlite3.Connection, target_date_iso: str) -> dict[str, Any]:
    """Fetch fixtures, results, and odds from Mackolik livedata for YYYY-MM-DD."""
    dt = datetime.strptime(target_date_iso, "%Y-%m-%d")
    date_param = dt.strftime("%d/%m/%Y")

    try:
        with httpx.Client(headers=HEADERS, timeout=15.0, follow_redirects=True) as client:
            resp = client.get(MACKOLIK_URL, params={"date": date_param})
            resp.raise_for_status()
            payload = resp.json()
    except Exception as exc:
        return {"adapter": "mackolik", "status": "error", "count": 0, "message": str(exc)}

    rows = payload.get("m") or []
    count = 0
    for row in rows:
        if not isinstance(row, list) or len(row) < 37:
            continue

        ext_id = str(row[0])
        home_team = str(row[2] or "").strip()
        away_team = str(row[4] or "").strip()
        if not home_team or not away_team:
            continue

        status_code = int(row[5]) if isinstance(row[5], int) else 0
        status_detail = str(row[6] or "").strip()
        sport_flag = row[23] if len(row) > 23 else 1
        sport = "basketball" if (sport_flag == 2 or status_code >= 12) else "football"
        status = _map_status(sport, status_code, status_detail)

        if status_detail.upper() in ("ERT.", "İPT.", "IPT.") or status_code in (9, 10, 11):
            continue

        kickoff_time = str(row[16] or "00:00").strip() or "00:00"
        kickoff_at = f"{target_date_iso}T{kickoff_time}:00"

        ht_home, ht_away = _parse_ht_score(row[7])
        home_score = _to_int(row[12]) if status in ("finished", "live") else None
        away_score = _to_int(row[13]) if status in ("finished", "live") else None

        extra_meta = row[15] if isinstance(row[15], dict) else {}
        stats_patch: dict[str, Any] = {}
        k1 = _to_int(extra_meta.get("k1"))
        k2 = _to_int(extra_meta.get("k2"))
        if k1 is not None or k2 is not None:
            stats_patch["red_cards"] = {"home": k1 or 0, "away": k2 or 0}

        league_meta = row[36] if isinstance(row[36], list) else []
        country = str(league_meta[1]) if len(league_meta) > 1 else ""
        league_name = str(league_meta[3]) if len(league_meta) > 3 else "Genel"
        full_league = f"{country} - {league_name}".strip(" -") if country else league_name

        match_id = f"mackolik:{ext_id}"
        upsert_match(
            conn,
            {
                "id": match_id,
                "source": "mackolik",
                "external_id": ext_id,
                "sport": sport,
                "country": country,
                "league": full_league,
                "match_date": target_date_iso,
                "kickoff_time": kickoff_time,
                "kickoff_at": kickoff_at,
                "home_team": home_team,
                "away_team": away_team,
                "status": status,
                "status_detail": status_detail,
                "home_score": home_score,
                "away_score": away_score,
                "ht_home_score": ht_home,
                "ht_away_score": ht_away,
                "stats": stats_patch,
            },
        )

        # Odds: [18]=MS1, [19]=MSX, [20]=MS2, [21]=Alt 2.5, [22]=Ust 2.5
        odd_1 = _to_float(row[18])
        odd_x = _to_float(row[19])
        odd_2 = _to_float(row[20])
        if odd_1 and odd_2:
            if sport == "football" and odd_x:
                record_odds_snapshot(
                    conn,
                    match_id=match_id,
                    bookmaker="mackolik_iddaa",
                    market="1X2",
                    home_odd=odd_1,
                    draw_odd=odd_x,
                    away_odd=odd_2,
                )
            elif sport == "basketball":
                record_odds_snapshot(
                    conn,
                    match_id=match_id,
                    bookmaker="mackolik_iddaa",
                    market="ML",
                    home_odd=odd_1,
                    away_odd=odd_2,
                )

        odd_under = _to_float(row[21])
        odd_over = _to_float(row[22])
        if odd_under and odd_over and sport == "football":
            record_odds_snapshot(
                conn,
                match_id=match_id,
                bookmaker="mackolik_iddaa",
                market="OU_2_5",
                over_odd=odd_over,
                under_odd=odd_under,
                line_value=2.5,
            )

        count += 1

    live_events: list[dict[str, Any]] = []
    for ev in payload.get("e") or []:
        if not isinstance(ev, list) or len(ev) < 19:
            continue
        live_events.append(
            {
                "event_id": ev[0],
                "match_id": f"mackolik:{ev[1]}",
                "league": str(ev[5] or ""),
                "home_team": str(ev[8] or ""),
                "away_team": str(ev[10] or ""),
                "clock_time": str(ev[11] or ""),
                "home_score": _to_int(ev[14]) or 0,
                "away_score": _to_int(ev[15]) or 0,
                "minute": str(ev[18] or ""),
            }
        )

    return {
        "adapter": "mackolik",
        "status": "ok",
        "count": count,
        "live_events": live_events,
        "message": f"{date_param} için {count} maç senkronize edildi.",
    }
