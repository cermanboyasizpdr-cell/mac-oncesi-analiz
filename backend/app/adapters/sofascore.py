from __future__ import annotations

import sqlite3
from typing import Any

import httpx

from app.adapters.espn import _find_existing_match_id
from app.db import upsert_match


HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
    "Referer": "https://www.sofascore.com/",
}


def sync_sofascore_date(conn: sqlite3.Connection, target_date_iso: str) -> dict[str, Any]:
    """Best-effort Sofascore sync; gracefully reports 403/bot-protection if blocked."""
    synced = 0
    blocked_sports: list[str] = []

    with httpx.Client(headers=HEADERS, timeout=8.0, follow_redirects=True) as client:
        for sport in ("football", "basketball"):
            url = f"https://api.sofascore.com/api/v1/sport/{sport}/scheduled-events/{target_date_iso}"
            try:
                resp = client.get(url)
                if resp.status_code == 403:
                    blocked_sports.append(sport)
                    continue
                resp.raise_for_status()
                events = resp.json().get("events") or []
            except Exception:
                blocked_sports.append(sport)
                continue

            for ev in events[:120]:
                home = (ev.get("homeTeam") or {}).get("name", "").strip()
                away = (ev.get("awayTeam") or {}).get("name", "").strip()
                if not home or not away:
                    continue
                status_type = (ev.get("status") or {}).get("type", "notstarted")
                status = (
                    "finished"
                    if status_type == "finished"
                    else ("live" if status_type == "inprogress" else "scheduled")
                )
                h_score = (ev.get("homeScore") or {}).get("current")
                a_score = (ev.get("awayScore") or {}).get("current")
                league = ((ev.get("tournament") or {}).get("name") or "Sofascore").strip()

                existing_id = _find_existing_match_id(conn, sport, target_date_iso, home, away)
                match_id = existing_id or f"sofascore:{sport}:{ev.get('id')}"

                upsert_match(
                    conn,
                    {
                        "id": match_id,
                        "source": "sofascore",
                        "external_id": str(ev.get("id", "")),
                        "sport": sport,
                        "league": league,
                        "match_date": target_date_iso,
                        "kickoff_at": f"{target_date_iso}T00:00:00",
                        "home_team": home,
                        "away_team": away,
                        "status": status,
                        "home_score": h_score,
                        "away_score": a_score,
                    },
                )
                synced += 1

    if blocked_sports and synced == 0:
        return {
            "adapter": "sofascore",
            "status": "blocked",
            "count": 0,
            "message": "Sofascore API bot koruması (403) döndürdü; Mackolik ve ESPN ile devam edildi.",
        }

    return {
        "adapter": "sofascore",
        "status": "ok",
        "count": synced,
        "message": f"Sofascore üzerinden {synced} maç güncellendi.",
    }
