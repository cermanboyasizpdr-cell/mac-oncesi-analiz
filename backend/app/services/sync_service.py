from __future__ import annotations

from datetime import date, timedelta
import sqlite3
from typing import Any

from app.adapters.espn import sync_espn_date, sync_espn_nba_injuries
from app.adapters.mackolik import sync_mackolik_date
from app.adapters.news_rss import fetch_match_news_and_injuries
from app.adapters.sofascore import sync_sofascore_date
from app.adapters.standings import fetch_standings_need_scores
from app.adapters.transfermarkt import fetch_transfermarkt_injuries
from app.adapters.weather import fetch_match_weather
from app.config import load_settings
from app.db import get_match_context_factors, upsert_match_context_factors, utc_now_iso


def _log_sync(
    conn: sqlite3.Connection, adapter: str, target_date: str, result: dict[str, Any]
) -> None:
    conn.execute(
        """
        INSERT INTO sync_runs (adapter, target_date, status, matches_upserted, message, ran_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            adapter,
            target_date,
            result.get("status", "ok"),
            int(result.get("count", 0)),
            str(result.get("message", "")),
            utc_now_iso(),
        ),
    )


def sync_single_date(conn: sqlite3.Connection, target_date_iso: str) -> list[dict[str, Any]]:
    settings = load_settings()
    enabled = settings.enabled_adapters
    results: list[dict[str, Any]] = []

    if enabled.get("mackolik", True):
        res = sync_mackolik_date(conn, target_date_iso)
        _log_sync(conn, "mackolik", target_date_iso, res)
        results.append(res)

    if enabled.get("espn", True):
        res = sync_espn_date(conn, target_date_iso)
        _log_sync(conn, "espn", target_date_iso, res)
        results.append(res)

    if enabled.get("sofascore", True):
        res = sync_sofascore_date(conn, target_date_iso)
        _log_sync(conn, "sofascore", target_date_iso, res)
        results.append(res)

    return results


def backfill_days(conn: sqlite3.Connection, days: int = 7, include_today: bool = True) -> dict[str, Any]:
    """Pull historical + current dates into SQLite for retrospective pattern analysis."""
    days = max(1, min(days, 30))
    today = date.today()
    start_offset = 0 if include_today else 1

    per_day: list[dict[str, Any]] = []
    total_upserted = 0

    for offset in range(start_offset, days + start_offset):
        d_iso = (today - timedelta(days=offset)).isoformat()
        # Only use fast reliable adapters for multi-day backfill (Mackolik + ESPN)
        day_results: list[dict[str, Any]] = []
        settings = load_settings()
        if settings.enabled_adapters.get("mackolik", True):
            r = sync_mackolik_date(conn, d_iso)
            _log_sync(conn, "mackolik", d_iso, r)
            total_upserted += int(r.get("count", 0))
            day_results.append(r)
        if settings.enabled_adapters.get("espn", True):
            r = sync_espn_date(conn, d_iso)
            _log_sync(conn, "espn", d_iso, r)
            total_upserted += int(r.get("count", 0))
            day_results.append(r)

        per_day.append({"date": d_iso, "results": day_results})

    return {
        "days": days,
        "total_upserted": total_upserted,
        "per_day": per_day,
    }


def enrich_match_context(conn: sqlite3.Connection, match_id: str) -> dict[str, Any]:
    """Fetch fresh pre-match news, injuries, and suspensions for a specific match."""
    row = conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone()
    if not row:
        raise ValueError("Maç bulunamadı")

    settings = load_settings()
    sport = row["sport"]
    home = row["home_team"]
    away = row["away_team"]
    details: dict[str, Any] = {}

    if settings.enabled_adapters.get("news_rss", True):
        details["news_rss"] = fetch_match_news_and_injuries(
            conn,
            match_id=match_id,
            home_team=home,
            away_team=away,
            sport=sport,
            custom_feeds=settings.custom_rss_feeds,
        )

    if sport == "basketball" and settings.enabled_adapters.get("espn", True):
        details["espn_nba_injuries"] = sync_espn_nba_injuries(conn, match_id, home, away)

    if sport == "football":
        details["transfermarkt_home"] = fetch_transfermarkt_injuries(conn, match_id, home)
        details["transfermarkt_away"] = fetch_transfermarkt_injuries(conn, match_id, away)

    # Pull weather forecast & league standings motivation scores
    context_updates: dict[str, Any] = {}
    weather_info = fetch_match_weather(
        sport=sport,
        home_team=home,
        match_date=row["match_date"],
        kickoff_time=row["kickoff_time"] or "20:00",
        country=row["country"] or "",
    )
    if weather_info:
        context_updates.update(weather_info)
        details["weather"] = weather_info

    standings_info = fetch_standings_need_scores(
        sport=sport,
        league=row["league"],
        home_team=home,
        away_team=away,
    )
    if standings_info:
        context_updates.update(standings_info)
        details["standings"] = standings_info

    # Check scraped news for international break mentions
    intl_hit = conn.execute(
        """
        SELECT 1 FROM match_news_injuries
        WHERE match_id = ?
          AND (LOWER(title) LIKE '%milli%' OR LOWER(snippet) LIKE '%milli takım%' OR LOWER(title) LIKE '%international break%')
        LIMIT 1
        """,
        (match_id,),
    ).fetchone()
    if intl_hit:
        context_updates["is_post_international"] = 1

    if context_updates:
        upsert_match_context_factors(conn, match_id, context_updates)
    else:
        # Ensure bogey detection initializes cleanly
        existing_ctx = get_match_context_factors(conn, match_id)
        upsert_match_context_factors(conn, match_id, existing_ctx)

    return details
