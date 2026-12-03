from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
import json
import sqlite3
import threading
import time
from typing import Any

import httpx

from app.adapters.espn import (
    ESPN_LEAGUES,
    _american_to_decimal,
    _extract_quarters,
    _extract_records,
    _extract_stats,
    _find_existing_match_id,
    _normalize_name,
)
from app.adapters.mackolik import MACKOLIK_URL, _map_status, _parse_ht_score, _to_float, _to_int
from app.db import get_match_odds_summary, record_odds_snapshot, upsert_match


HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Referer": "https://www.mackolik.com/",
}

_TICKER_LOCK = threading.Lock()
_TICKER_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_CACHE_TTL_SECONDS = 8.0


def _espn_endpoint_for_match(sport: str, league: str) -> str | None:
    low = (league or "").lower()
    if sport == "basketball":
        if "nba" in low:
            return "basketball/nba"
        return None
    mapping = [
        ("türkiye", "soccer/tur.1"),
        ("süper lig", "soccer/tur.1"),
        ("ingiltere", "soccer/eng.1"),
        ("premier", "soccer/eng.1"),
        ("ispanya", "soccer/esp.1"),
        ("la liga", "soccer/esp.1"),
        ("italya", "soccer/ita.1"),
        ("serie a", "soccer/ita.1"),
        ("almanya", "soccer/ger.1"),
        ("bundesliga", "soccer/ger.1"),
        ("fransa", "soccer/fra.1"),
        ("ligue 1", "soccer/fra.1"),
        ("şampiyonlar", "soccer/uefa.champions"),
    ]
    for tok, ep in mapping:
        if tok in low:
            return ep
    return None


def _fetch_mackolik_json(target_date_iso: str) -> dict[str, Any]:
    dt = date.fromisoformat(target_date_iso)
    date_param = dt.strftime("%d/%m/%Y")
    try:
        with httpx.Client(headers=HEADERS, timeout=6.0, follow_redirects=True) as client:
            r = client.get(MACKOLIK_URL, params={"date": date_param})
            r.raise_for_status()
            return r.json() or {}
    except Exception:
        return {}


def _fetch_single_espn_scoreboard(
    sport: str, endpoint: str, league_label: str, date_compact: str
) -> list[dict[str, Any]]:
    url = f"https://site.api.espn.com/apis/site/v2/sports/{endpoint}/scoreboard"
    try:
        with httpx.Client(headers={"User-Agent": "Mozilla/5.0"}, timeout=4.0) as client:
            r = client.get(url, params={"dates": date_compact})
            r.raise_for_status()
            events = r.json().get("events") or []
    except Exception:
        return []

    parsed: list[dict[str, Any]] = []
    for ev in events:
        comps = ev.get("competitions") or []
        if not comps:
            continue
        comp = comps[0]
        competitors = comp.get("competitors") or []
        home_comp = next((c for c in competitors if c.get("homeAway") == "home"), None)
        away_comp = next((c for c in competitors if c.get("homeAway") == "away"), None)
        if not home_comp or not away_comp:
            continue
        home_team = str(home_comp.get("team", {}).get("displayName", "")).strip()
        away_team = str(away_comp.get("team", {}).get("displayName", "")).strip()
        if not home_team or not away_team:
            continue
        state = (ev.get("status") or {}).get("type", {}).get("state", "pre")
        status = "finished" if state == "post" else ("live" if state == "in" else "scheduled")
        status_detail = str((ev.get("status") or {}).get("type", {}).get("shortDetail", ""))
        kickoff_iso = str(ev.get("date") or "")
        kickoff_time = kickoff_iso[11:16] if len(kickoff_iso) >= 16 else "00:00"
        home_score = (
            int(home_comp["score"])
            if status != "scheduled" and str(home_comp.get("score", "")).isdigit()
            else None
        )
        away_score = (
            int(away_comp["score"])
            if status != "scheduled" and str(away_comp.get("score", "")).isdigit()
            else None
        )
        parsed.append(
            {
                "event_id": str(ev.get("id", "")),
                "sport": sport,
                "league": league_label,
                "home_team": home_team,
                "away_team": away_team,
                "status": status,
                "status_detail": status_detail,
                "kickoff_time": kickoff_time,
                "kickoff_iso": kickoff_iso,
                "home_score": home_score,
                "away_score": away_score,
                "quarters": _extract_quarters(competitors) if sport == "basketball" else [],
                "stats": _extract_stats(competitors),
                "records": _extract_records(competitors),
                "odds": [o for o in (comp.get("odds") or []) if isinstance(o, dict)],
            }
        )
    return parsed


def _apply_mackolik_payload(
    conn: sqlite3.Connection, target_date_iso: str, payload: dict[str, Any]
) -> list[dict[str, Any]]:
    rows = payload.get("m") or []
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
        ht_home, ht_away = _parse_ht_score(row[7])
        home_score = _to_int(row[12]) if status in ("finished", "live") else None
        away_score = _to_int(row[13]) if status in ("finished", "live") else None
        extra_meta = row[15] if isinstance(row[15], dict) else {}
        stats_patch = {
            "red_cards": {
                "home": _to_int(extra_meta.get("k1")) or 0,
                "away": _to_int(extra_meta.get("k2")) or 0,
            }
        }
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
                "kickoff_at": f"{target_date_iso}T{kickoff_time}:00",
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
        odd_1 = _to_float(row[18])
        odd_x = _to_float(row[19])
        odd_2 = _to_float(row[20])
        if odd_1 and odd_2:
            if sport == "football" and odd_x:
                record_odds_snapshot(conn, match_id, "mackolik_iddaa", "1X2", home_odd=odd_1, draw_odd=odd_x, away_odd=odd_2)
            elif sport == "basketball":
                record_odds_snapshot(conn, match_id, "mackolik_iddaa", "ML", home_odd=odd_1, away_odd=odd_2)
        odd_under = _to_float(row[21])
        odd_over = _to_float(row[22])
        if odd_under and odd_over and sport == "football":
            record_odds_snapshot(conn, match_id, "mackolik_iddaa", "OU_2_5", over_odd=odd_over, under_odd=odd_under, line_value=2.5)

    live_events: list[dict[str, Any]] = []
    for ev in payload.get("e") or []:
        if not isinstance(ev, list) or len(ev) < 19:
            continue
        m_id = f"mackolik:{ev[1]}"
        # Ensure clicked ticker events never 404 even for late-night/previous-day games
        exists = conn.execute("SELECT 1 FROM matches WHERE id = ?", (m_id,)).fetchone()
        minute_str = str(ev[18] or "")
        h_sc = _to_int(ev[14]) or 0
        a_sc = _to_int(ev[15]) or 0
        if not exists and ev[8] and ev[10]:
            upsert_match(
                conn,
                {
                    "id": m_id,
                    "source": "mackolik",
                    "external_id": str(ev[1]),
                    "sport": "football",
                    "league": str(ev[5] or "Genel"),
                    "match_date": target_date_iso,
                    "kickoff_time": str(ev[11] or "00:00"),
                    "kickoff_at": f"{target_date_iso}T00:00:00",
                    "home_team": str(ev[8]),
                    "away_team": str(ev[10]),
                    "status": "finished" if minute_str == "MS" else "live",
                    "status_detail": minute_str,
                    "home_score": h_sc,
                    "away_score": a_sc,
                },
            )
        live_events.append(
            {
                "event_id": ev[0],
                "match_id": m_id,
                "league": str(ev[5] or ""),
                "home_team": str(ev[8] or ""),
                "away_team": str(ev[10] or ""),
                "clock_time": str(ev[11] or ""),
                "home_score": h_sc,
                "away_score": a_sc,
                "minute": minute_str,
            }
        )
    return live_events


def _apply_espn_events(
    conn: sqlite3.Connection, target_date_iso: str, events: list[dict[str, Any]]
) -> None:
    for ev in events:
        existing_id = _find_existing_match_id(
            conn, ev["sport"], target_date_iso, ev["home_team"], ev["away_team"]
        )
        match_id = existing_id or f"espn:{ev['sport']}:{ev['event_id']}"
        upsert_match(
            conn,
            {
                "id": match_id,
                "source": "espn",
                "external_id": ev["event_id"],
                "sport": ev["sport"],
                "league": ev["league"],
                "match_date": target_date_iso,
                "kickoff_time": ev["kickoff_time"],
                "kickoff_at": ev["kickoff_iso"] or f"{target_date_iso}T00:00:00",
                "home_team": ev["home_team"],
                "away_team": ev["away_team"],
                "status": ev["status"],
                "status_detail": ev["status_detail"],
                "home_score": ev["home_score"],
                "away_score": ev["away_score"],
                "quarters": ev["quarters"],
                "stats": ev["stats"],
                "records": ev["records"],
            },
        )
        if ev["odds"]:
            odd_obj = ev["odds"][0]
            h_ml = _american_to_decimal((odd_obj.get("homeTeamOdds") or {}).get("moneyLine"))
            a_ml = _american_to_decimal((odd_obj.get("awayTeamOdds") or {}).get("moneyLine"))
            d_ml = _american_to_decimal((odd_obj.get("drawOdds") or {}).get("moneyLine"))
            if h_ml and a_ml:
                record_odds_snapshot(
                    conn,
                    match_id,
                    "espn_consensus",
                    "1X2" if (ev["sport"] == "football" and d_ml) else "ML",
                    home_odd=h_ml,
                    draw_odd=d_ml,
                    away_odd=a_ml,
                )


def _find_espn_event_id(
    endpoint: str, match_date: str, home_team: str, away_team: str
) -> tuple[str | None, dict[str, Any] | None]:
    date_compact = match_date.replace("-", "")
    url = f"https://site.api.espn.com/apis/site/v2/sports/{endpoint}/scoreboard"
    try:
        with httpx.Client(headers={"User-Agent": "Mozilla/5.0"}, timeout=4.5) as client:
            r = client.get(url, params={"dates": date_compact})
            r.raise_for_status()
            events = r.json().get("events") or []
    except Exception:
        return None, None

    nh = _normalize_name(home_team)
    na = _normalize_name(away_team)
    for ev in events:
        comp = (ev.get("competitions") or [{}])[0]
        comps = comp.get("competitors") or []
        hc = next((c for c in comps if c.get("homeAway") == "home"), None)
        ac = next((c for c in comps if c.get("homeAway") == "away"), None)
        if not hc or not ac:
            continue
        eh = _normalize_name(str(hc.get("team", {}).get("displayName", "")))
        ea = _normalize_name(str(ac.get("team", {}).get("displayName", "")))
        if (nh in eh or eh in nh) and (na in ea or ea in na):
            return str(ev.get("id")), ev
    return None, None


def fetch_espn_live_summary(
    sport: str, league: str, match_date: str, home_team: str, away_team: str
) -> dict[str, Any]:
    """Fetch live clock, key events (goals/cards), and leaders from ESPN summary (fast 4.5s timeout)."""
    endpoint = _espn_endpoint_for_match(sport, league)
    if not endpoint:
        return {}

    ev_id, ev_obj = _find_espn_event_id(endpoint, match_date, home_team, away_team)
    if not ev_id:
        return {}

    clock_detail = ""
    if ev_obj:
        clock_detail = str(((ev_obj.get("status") or {}).get("type") or {}).get("shortDetail", ""))

    url = f"https://site.api.espn.com/apis/site/v2/sports/{endpoint}/summary"
    try:
        with httpx.Client(headers={"User-Agent": "Mozilla/5.0"}, timeout=4.5) as client:
            r = client.get(url, params={"event": ev_id})
            r.raise_for_status()
            summary = r.json()
    except Exception:
        return {"clock_detail": clock_detail} if clock_detail else {}

    events_out: list[dict[str, Any]] = []
    for ke in summary.get("keyEvents") or []:
        ev_type = (ke.get("type") or {}).get("type", "")
        if ev_type in ("kickoff", "end-of-half", "end-of-match"):
            continue
        clock = (ke.get("clock") or {}).get("displayValue", "")
        team_name = (ke.get("team") or {}).get("displayName", "")
        short = ke.get("shortText") or ke.get("text") or (ke.get("type") or {}).get("text", "")
        events_out.append(
            {
                "minute": str(clock),
                "type": str(ev_type),
                "team": str(team_name),
                "text": str(short),
                "is_goal": bool(ke.get("scoringPlay")),
            }
        )

    leaders_out: list[dict[str, Any]] = []
    for team_lead in summary.get("leaders") or []:
        t_name = (team_lead.get("team") or {}).get("displayName", "")
        cats = []
        for cat in (team_lead.get("leaders") or [])[:3]:
            top_l = (cat.get("leaders") or [{}])[0]
            athlete = (top_l.get("athlete") or {}).get("displayName", "")
            val = top_l.get("displayValue", "")
            if athlete:
                cats.append(f"{cat.get('displayName', '')}: {athlete} ({val})")
        if cats:
            leaders_out.append({"team": t_name, "items": cats})

    return {
        "espn_event_id": ev_id,
        "clock_detail": clock_detail,
        "key_events": events_out,
        "leaders": leaders_out,
    }


def fetch_live_ticker(
    conn_factory,
    target_date_iso: str | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Fetch live scores & events concurrently without holding SQLite locks across HTTP I/O."""
    t_date = target_date_iso or date.today().isoformat()
    now = time.monotonic()

    with _TICKER_LOCK:
        cached = _TICKER_CACHE.get(t_date)
        if not force and cached and (now - cached[0]) < _CACHE_TTL_SECONDS:
            return cached[1]

        date_compact = t_date.replace("-", "")
        yesterday_iso = (date.fromisoformat(t_date) - timedelta(days=1)).isoformat()

        # Fetch Mackolik + all ESPN leagues in parallel BEFORE touching SQLite
        with ThreadPoolExecutor(max_workers=9) as pool:
            f_mk = pool.submit(_fetch_mackolik_json, t_date)
            f_espn = [
                pool.submit(_fetch_single_espn_scoreboard, sp, ep, lbl, date_compact)
                for sp, ep, lbl in ESPN_LEAGUES
            ]
            mk_payload = f_mk.result()
            espn_events: list[dict[str, Any]] = []
            for fut in f_espn:
                espn_events.extend(fut.result())

        with conn_factory() as conn:
            live_events = _apply_mackolik_payload(conn, t_date, mk_payload)
            if espn_events:
                _apply_espn_events(conn, t_date, espn_events)

            rows = conn.execute(
                """
                SELECT * FROM matches
                WHERE match_date IN (?, ?) AND status = 'live'
                ORDER BY sport ASC, kickoff_time ASC
                """,
                (t_date, yesterday_iso),
            ).fetchall()

            live_matches = []
            for r in rows:
                st = json.loads(r["stats_json"] or "{}")
                live_matches.append(
                    {
                        "id": r["id"],
                        "sport": r["sport"],
                        "league": r["league"],
                        "home_team": r["home_team"],
                        "away_team": r["away_team"],
                        "status_detail": r["status_detail"],
                        "home_score": r["home_score"],
                        "away_score": r["away_score"],
                        "ht_home_score": r["ht_home_score"],
                        "ht_away_score": r["ht_away_score"],
                        "red_cards": st.get("red_cards", {"home": 0, "away": 0}),
                        "quarters": json.loads(r["quarters_json"] or "[]"),
                        "odds": get_match_odds_summary(conn, r["id"]),
                    }
                )

        result = {
            "date": t_date,
            "live_count": len(live_matches),
            "live_matches": live_matches,
            "recent_events": live_events[:15],
            "sources": {
                "mackolik": "ok" if mk_payload else "warning",
                "espn": "ok",
            },
        }
        _TICKER_CACHE[t_date] = (time.monotonic(), result)
        return result
