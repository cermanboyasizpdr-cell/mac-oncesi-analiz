from __future__ import annotations

from datetime import datetime
import sqlite3
from typing import Any

import httpx

from app.db import record_odds_snapshot, upsert_match, upsert_news_injury


ESPN_LEAGUES: list[tuple[str, str, str]] = [
    ("football", "soccer/tur.1", "Türkiye - Süper Lig"),
    ("football", "soccer/eng.1", "İngiltere - Premier Lig"),
    ("football", "soccer/esp.1", "İspanya - La Liga"),
    ("football", "soccer/ita.1", "İtalya - Serie A"),
    ("football", "soccer/ger.1", "Almanya - Bundesliga"),
    ("football", "soccer/fra.1", "Fransa - Ligue 1"),
    ("football", "soccer/uefa.champions", "UEFA Şampiyonlar Ligi"),
    ("basketball", "basketball/nba", "ABD - NBA"),
]

HEADERS = {"User-Agent": "Mozilla/5.0"}


def _normalize_name(name: str) -> str:
    tr_map = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    cleaned = name.translate(tr_map).lower()
    for drop in ("fc", "sk", "fk", "jk", "cf", "afc", "bc", "spor", "kulubu"):
        cleaned = cleaned.replace(f" {drop}", "")
    return "".join(ch for ch in cleaned if ch.isalnum())


def _find_existing_match_id(
    conn: sqlite3.Connection, sport: str, match_date: str, home_team: str, away_team: str
) -> str | None:
    rows = conn.execute(
        "SELECT id, home_team, away_team FROM matches WHERE sport = ? AND match_date = ?",
        (sport, match_date),
    ).fetchall()
    nh = _normalize_name(home_team)
    na = _normalize_name(away_team)
    for r in rows:
        rh = _normalize_name(r["home_team"])
        ra = _normalize_name(r["away_team"])
        if (nh in rh or rh in nh) and (na in ra or ra in na):
            return str(r["id"])
    return None


def _extract_stats(competitors: list[dict[str, Any]]) -> dict[str, Any]:
    stats_out: dict[str, Any] = {}
    for comp in competitors:
        side = "home" if comp.get("homeAway") == "home" else "away"
        side_stats: dict[str, float] = {}
        for st in comp.get("statistics") or []:
            name = st.get("name")
            val_raw = st.get("displayValue")
            try:
                side_stats[str(name)] = float(str(val_raw).replace("%", ""))
            except Exception:
                continue
        if side_stats:
            stats_out[side] = side_stats
    return stats_out


def _extract_records(competitors: list[dict[str, Any]]) -> dict[str, str]:
    records_out: dict[str, str] = {}
    for comp in competitors:
        side = "home" if comp.get("homeAway") == "home" else "away"
        recs = comp.get("records") or []
        if recs:
            records_out[side] = str(recs[0].get("summary", ""))
    return records_out


def _extract_quarters(competitors: list[dict[str, Any]]) -> list[dict[str, Any]]:
    home_q: list[float] = []
    away_q: list[float] = []
    for comp in competitors:
        vals = [float(ls.get("value", 0)) for ls in (comp.get("linescores") or [])]
        if comp.get("homeAway") == "home":
            home_q = vals
        else:
            away_q = vals
    quarters = []
    for idx in range(max(len(home_q), len(away_q))):
        quarters.append(
            {
                "period": f"P{idx + 1}",
                "home": int(home_q[idx]) if idx < len(home_q) else 0,
                "away": int(away_q[idx]) if idx < len(away_q) else 0,
            }
        )
    return quarters


def _american_to_decimal(american: Any) -> float | None:
    try:
        val = float(american)
    except Exception:
        return None
    if val == 0:
        return None
    if val > 0:
        return round(1.0 + (val / 100.0), 2)
    return round(1.0 + (100.0 / abs(val)), 2)


def sync_espn_date(conn: sqlite3.Connection, target_date_iso: str) -> dict[str, Any]:
    """Fetch fixtures, detailed match statistics, quarter scores, and odds from ESPN."""
    date_compact = datetime.strptime(target_date_iso, "%Y-%m-%d").strftime("%Y%m%d")
    count = 0
    errors: list[str] = []

    with httpx.Client(headers=HEADERS, timeout=12.0, follow_redirects=True) as client:
        for sport, endpoint, league_label in ESPN_LEAGUES:
            url = f"https://site.api.espn.com/apis/site/v2/sports/{endpoint}/scoreboard"
            try:
                resp = client.get(url, params={"dates": date_compact})
                resp.raise_for_status()
                data = resp.json()
            except Exception as exc:
                errors.append(f"{endpoint}: {exc}")
                continue

            for ev in data.get("events") or []:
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

                kickoff_iso = str(ev.get("date") or f"{target_date_iso}T00:00:00Z")
                kickoff_time = kickoff_iso[11:16] if len(kickoff_iso) >= 16 else "00:00"

                home_score = int(home_comp["score"]) if status != "scheduled" and str(home_comp.get("score", "")).isdigit() else None
                away_score = int(away_comp["score"]) if status != "scheduled" and str(away_comp.get("score", "")).isdigit() else None

                existing_id = _find_existing_match_id(conn, sport, target_date_iso, home_team, away_team)
                match_id = existing_id or f"espn:{sport}:{ev.get('id')}"

                upsert_match(
                    conn,
                    {
                        "id": match_id,
                        "source": "espn",
                        "external_id": str(ev.get("id", "")),
                        "sport": sport,
                        "country": "",
                        "league": league_label,
                        "match_date": target_date_iso,
                        "kickoff_time": kickoff_time,
                        "kickoff_at": kickoff_iso,
                        "home_team": home_team,
                        "away_team": away_team,
                        "status": status,
                        "status_detail": status_detail,
                        "home_score": home_score,
                        "away_score": away_score,
                        "quarters": _extract_quarters(competitors) if sport == "basketball" else [],
                        "stats": _extract_stats(competitors),
                        "records": _extract_records(competitors),
                    },
                )

                # Capture ESPN odds if available
                odds_list = [o for o in (comp.get("odds") or []) if isinstance(o, dict)]
                if odds_list:
                    odd_obj = odds_list[0]
                    home_ml = _american_to_decimal((odd_obj.get("homeTeamOdds") or {}).get("moneyLine"))
                    away_ml = _american_to_decimal((odd_obj.get("awayTeamOdds") or {}).get("moneyLine"))
                    draw_ml = _american_to_decimal((odd_obj.get("drawOdds") or {}).get("moneyLine"))
                    if home_ml and away_ml:
                        record_odds_snapshot(
                            conn,
                            match_id=match_id,
                            bookmaker="espn_consensus",
                            market="1X2" if (sport == "football" and draw_ml) else "ML",
                            home_odd=home_ml,
                            draw_odd=draw_ml,
                            away_odd=away_ml,
                        )
                    over_under = odd_obj.get("overUnder")
                    if over_under:
                        try:
                            record_odds_snapshot(
                                conn,
                                match_id=match_id,
                                bookmaker="espn_consensus",
                                market="TOTAL" if sport == "basketball" else "OU_2_5",
                                over_odd=1.90,
                                under_odd=1.90,
                                line_value=float(over_under),
                            )
                        except Exception:
                            pass

                count += 1

    return {
        "adapter": "espn",
        "status": "ok" if count > 0 or not errors else "warning",
        "count": count,
        "message": f"ESPN üzerinden {count} maç/istatistik güncellendi." + (f" ({len(errors)} uyarı)" if errors else ""),
    }


def sync_espn_nba_injuries(conn: sqlite3.Connection, match_id: str, home_team: str, away_team: str) -> int:
    """Attach official NBA injury list entries for the two teams of a basketball match."""
    url = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries"
    try:
        with httpx.Client(headers=HEADERS, timeout=10.0) as client:
            resp = client.get(url)
            resp.raise_for_status()
            payload = resp.json()
    except Exception:
        return 0

    nh = _normalize_name(home_team)
    na = _normalize_name(away_team)
    added = 0

    for team_block in payload.get("injuries") or []:
        t_name = str(team_block.get("displayName", ""))
        nt = _normalize_name(t_name)
        if not (nt in nh or nh in nt or nt in na or na in nt):
            continue
        for inj in team_block.get("injuries") or []:
            athlete = (inj.get("athlete") or {}).get("displayName", "Bilinmeyen Oyuncu")
            status = str(inj.get("status", "Out"))
            detail = str(inj.get("shortComment") or inj.get("longComment") or status)
            severity = "high" if status.lower() in ("out", "doubtful") else "medium"
            upsert_news_injury(
                conn,
                {
                    "match_id": match_id,
                    "team": t_name,
                    "kind": "injury",
                    "player_name": athlete,
                    "severity": severity,
                    "title": f"{athlete} ({status})",
                    "snippet": detail,
                    "source": "ESPN NBA Injuries",
                    "url": "https://www.espn.com/nba/injuries",
                    "published_at": str(inj.get("date", "")),
                },
            )
            added += 1
    return added
