from __future__ import annotations

from datetime import datetime, timedelta, timezone
import html
import re
import sqlite3
from time import mktime
from typing import Any
from urllib.parse import quote_plus

import feedparser
import httpx

from app.db import upsert_news_injury


HEADERS = {"User-Agent": "Mozilla/5.0"}

INJURY_KEYWORDS = (
    "sakat",
    "sakatlık",
    "sakatlik",
    "injury",
    "injured",
    "out",
    "ameliyat",
    "kadro dışı",
    "eksik",
    "oynayamayacak",
    "doubtful",
    "questionable",
)
SUSPENSION_KEYWORDS = ("cezalı", "cezali", "kırmızı kart", "suspended", "suspension", "ban")


def _clean_html(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def _classify_item(title: str, snippet: str) -> tuple[str, str]:
    combined = f"{title} {snippet}".lower()
    if any(k in combined for k in SUSPENSION_KEYWORDS):
        return "suspension", "high"
    if any(k in combined for k in INJURY_KEYWORDS):
        sev = "high" if any(x in combined for x in ("oynayamayacak", "kadroda yok", "ameliyat", "out")) else "medium"
        return "injury", sev
    return "news", "low"


def fetch_match_news_and_injuries(
    conn: sqlite3.Connection,
    match_id: str,
    home_team: str,
    away_team: str,
    sport: str,
    custom_feeds: list[str] | None = None,
) -> dict[str, Any]:
    """Pull recent (<=14d) pre-match news, injuries, and suspensions from Google News RSS + custom RSS."""
    queries = [
        f'"{home_team}" (sakat OR cezalı OR kadro OR injury) when:14d',
        f'"{away_team}" (sakat OR cezalı OR kadro OR injury) when:14d',
        f'"{home_team}" "{away_team}" when:14d',
    ]
    if sport == "basketball":
        queries.append(f'"{home_team}" OR "{away_team}" injury report when:14d')

    feeds_to_read: list[tuple[str, str]] = []
    for q in queries:
        encoded = quote_plus(q)
        feeds_to_read.append(
            (
                "Google News TR",
                f"https://news.google.com/rss/search?q={encoded}&hl=tr&gl=TR&ceid=TR:tr",
            )
        )
    for url in custom_feeds or []:
        if url.strip():
            feeds_to_read.append(("Özel RSS", url.strip()))

    added = 0
    seen_titles: set[str] = set()
    team_tokens = [t.lower() for t in (home_team.split() + away_team.split()) if len(t) >= 4]
    cutoff_dt = datetime.now(timezone.utc) - timedelta(days=21)

    with httpx.Client(headers=HEADERS, timeout=8.0, follow_redirects=True) as client:
        for source_label, feed_url in feeds_to_read:
            try:
                resp = client.get(feed_url)
                resp.raise_for_status()
                parsed = feedparser.parse(resp.text)
            except Exception:
                continue

            for entry in (parsed.entries or [])[:8]:
                pub_struct = entry.get("published_parsed")
                if pub_struct:
                    pub_dt = datetime.fromtimestamp(mktime(pub_struct), tz=timezone.utc)
                    if pub_dt < cutoff_dt:
                        continue
                title = _clean_html(str(entry.get("title", "")))
                if not title or title in seen_titles:
                    continue
                snippet = _clean_html(str(entry.get("summary", "")))
                combined_low = f"{title} {snippet}".lower()

                # Filter out articles unrelated to either team
                if team_tokens and not any(tok in combined_low for tok in team_tokens):
                    continue

                seen_titles.add(title)
                kind, severity = _classify_item(title, snippet)
                matched_team = (
                    home_team
                    if home_team.lower().split()[0] in combined_low
                    else (away_team if away_team.lower().split()[0] in combined_low else "")
                )
                entry_source = (
                    str((entry.get("source") or {}).get("title", "")) or source_label
                )

                upsert_news_injury(
                    conn,
                    {
                        "match_id": match_id,
                        "team": matched_team,
                        "kind": kind,
                        "player_name": "",
                        "severity": severity,
                        "title": title,
                        "snippet": snippet[:450],
                        "source": entry_source,
                        "url": str(entry.get("link", "")),
                        "published_at": str(entry.get("published", "")),
                    },
                )
                added += 1

    return {"added": added, "queries": len(feeds_to_read)}
