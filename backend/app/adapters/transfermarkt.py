from __future__ import annotations

import sqlite3
from typing import Any
from urllib.parse import quote_plus

from bs4 import BeautifulSoup
import httpx

from app.db import upsert_news_injury


HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8",
}


def fetch_transfermarkt_injuries(
    conn: sqlite3.Connection, match_id: str, team_name: str
) -> dict[str, Any]:
    """Best-effort Transfermarkt injury/suspension lookup for a football team."""
    search_url = f"https://www.transfermarkt.com.tr/schnellsuche/ergebnis/schnellsuche?query={quote_plus(team_name)}"
    try:
        with httpx.Client(headers=HEADERS, timeout=10.0, follow_redirects=True) as client:
            res = client.get(search_url)
            if res.status_code in (403, 429):
                return {"status": "blocked", "added": 0}
            res.raise_for_status()
            soup = BeautifulSoup(res.text, "html.parser")
            team_tokens = [
                t.lower()
                for t in team_name.replace("-", " ").split()
                if len(t) >= 3 and t.lower() not in ("fc", "fk", "sk", "jk", "cf", "ac", "as", "sc")
            ]
            club_link = None
            for cand in soup.select('table.items a[href*="/startseite/verein/"]'):
                cand_text = (cand.get_text(" ", strip=True) or str(cand.get("title", ""))).lower()
                if any(tok in cand_text for tok in team_tokens):
                    club_link = cand
                    break
            if not club_link:
                return {"status": "not_found", "added": 0}

            href = str(club_link.get("href", ""))
            inj_href = href.replace("/startseite/", "/sperrenundverletzungen/")
            inj_url = f"https://www.transfermarkt.com.tr{inj_href}"
            inj_res = client.get(inj_url)
            if inj_res.status_code in (403, 429):
                return {"status": "blocked", "added": 0}
            inj_res.raise_for_status()

            inj_soup = BeautifulSoup(inj_res.text, "html.parser")
            added = 0
            for row in inj_soup.select("table.items tbody tr"):
                player_el = row.select_one("td.hauptlink a")
                reason_cells = row.select("td")
                if not player_el or len(reason_cells) < 3:
                    continue
                player = player_el.get_text(strip=True)
                reason = reason_cells[2].get_text(" ", strip=True)
                is_susp = any(w in reason.lower() for w in ("ceza", "kart", "sperre", "ban"))
                upsert_news_injury(
                    conn,
                    {
                        "match_id": match_id,
                        "team": team_name,
                        "kind": "suspension" if is_susp else "injury",
                        "player_name": player,
                        "severity": "high",
                        "title": f"{player} - {reason or 'Eksik'}",
                        "snippet": f"Transfermarkt kaydı ({team_name}): {reason}",
                        "source": "Transfermarkt",
                        "url": inj_url,
                        "published_at": "",
                    },
                )
                added += 1
            return {"status": "ok", "added": added}
    except Exception as exc:
        return {"status": "error", "added": 0, "message": str(exc)}
