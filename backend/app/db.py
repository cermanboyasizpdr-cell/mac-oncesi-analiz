from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from app.config import get_db_path


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def init_db(db_path: Path | None = None) -> None:
    target = db_path or get_db_path()
    with sqlite3.connect(target) as conn:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS matches (
                id TEXT PRIMARY KEY,
                source TEXT NOT NULL,
                external_id TEXT,
                sport TEXT NOT NULL,
                country TEXT DEFAULT '',
                league TEXT NOT NULL,
                match_date TEXT NOT NULL,
                kickoff_time TEXT DEFAULT '',
                kickoff_at TEXT NOT NULL,
                home_team TEXT NOT NULL,
                away_team TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'scheduled',
                status_detail TEXT DEFAULT '',
                home_score INTEGER,
                away_score INTEGER,
                ht_home_score INTEGER,
                ht_away_score INTEGER,
                quarters_json TEXT DEFAULT '[]',
                stats_json TEXT DEFAULT '{}',
                records_json TEXT DEFAULT '{}',
                updated_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_matches_sport_date
                ON matches(sport, match_date, status);
            CREATE INDEX IF NOT EXISTS idx_matches_teams
                ON matches(home_team, away_team);

            CREATE TABLE IF NOT EXISTS odds_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                match_id TEXT NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
                bookmaker TEXT NOT NULL,
                market TEXT NOT NULL,
                home_odd REAL,
                draw_odd REAL,
                away_odd REAL,
                over_odd REAL,
                under_odd REAL,
                line_value REAL,
                is_opening INTEGER NOT NULL DEFAULT 0,
                captured_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_odds_match_market
                ON odds_snapshots(match_id, market, captured_at);

            CREATE TABLE IF NOT EXISTS match_news_injuries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                match_id TEXT NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
                team TEXT DEFAULT '',
                kind TEXT NOT NULL DEFAULT 'news',
                player_name TEXT DEFAULT '',
                severity TEXT NOT NULL DEFAULT 'medium',
                title TEXT NOT NULL,
                snippet TEXT DEFAULT '',
                source TEXT NOT NULL,
                url TEXT DEFAULT '',
                published_at TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                UNIQUE(match_id, title, source)
            );

            CREATE TABLE IF NOT EXISTS ai_reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                match_id TEXT NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
                model_fast TEXT NOT NULL,
                model_analyst TEXT NOT NULL,
                news_summary TEXT NOT NULL,
                analyst_report_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sync_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                adapter TEXT NOT NULL,
                target_date TEXT NOT NULL,
                status TEXT NOT NULL,
                matches_upserted INTEGER NOT NULL DEFAULT 0,
                message TEXT DEFAULT '',
                ran_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS match_context_factors (
                match_id TEXT PRIMARY KEY REFERENCES matches(id) ON DELETE CASCADE,
                bogey_score REAL NOT NULL DEFAULT 0.0,
                bogey_note TEXT DEFAULT '',
                is_post_international INTEGER NOT NULL DEFAULT 0,
                home_intl_players INTEGER NOT NULL DEFAULT 0,
                away_intl_players INTEGER NOT NULL DEFAULT 0,
                weather_city TEXT DEFAULT '',
                weather_temp_c REAL,
                weather_precip_mm REAL,
                weather_wind_kmh REAL,
                weather_fav_penalty REAL NOT NULL DEFAULT 0.0,
                home_need_score REAL NOT NULL DEFAULT 5.0,
                away_need_score REAL NOT NULL DEFAULT 5.0,
                home_league_rank INTEGER,
                away_league_rank INTEGER,
                notes TEXT DEFAULT '',
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS bogey_pairs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                team_a TEXT NOT NULL,
                team_b TEXT NOT NULL,
                upset_team TEXT NOT NULL,
                bogey_strength REAL NOT NULL DEFAULT 0.6,
                note TEXT DEFAULT '',
                UNIQUE(team_a, team_b)
            );

            CREATE TABLE IF NOT EXISTS calibration_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                lookback_days INTEGER NOT NULL,
                sample_matches INTEGER NOT NULL,
                best_w_market REAL NOT NULL,
                best_w_pattern REAL NOT NULL,
                best_w_upset REAL NOT NULL,
                brier_score REAL NOT NULL,
                hit_rate REAL NOT NULL,
                upset_catch_rate REAL NOT NULL,
                baseline_fav_hit_rate REAL NOT NULL,
                grid_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS prediction_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                match_id TEXT NOT NULL UNIQUE REFERENCES matches(id) ON DELETE CASCADE,
                sport TEXT NOT NULL,
                match_date TEXT NOT NULL,
                market TEXT NOT NULL,
                predicted_prob REAL NOT NULL,
                odd REAL,
                upset_risk_score REAL NOT NULL DEFAULT 0.0,
                weights_json TEXT NOT NULL,
                outcome TEXT NOT NULL DEFAULT 'pending',
                graded_at TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS learning_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_date TEXT NOT NULL,
                finished_pool INTEGER NOT NULL,
                graded_count INTEGER NOT NULL,
                hits_count INTEGER NOT NULL,
                brier_score REAL,
                upset_catch_rate REAL,
                summary TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )

        # Seed well-known bogey matchups if empty
        cnt = conn.execute("SELECT COUNT(*) FROM bogey_pairs").fetchone()[0]
        if cnt == 0:
            conn.executemany(
                """
                INSERT OR IGNORE INTO bogey_pairs (team_a, team_b, upset_team, bogey_strength, note)
                VALUES (?, ?, ?, ?, ?)
                """,
                [
                    ("Beşiktaş", "Kasımpaşa", "Kasımpaşa", 0.75, "Kasımpaşa, Beşiktaş'a karşı tarihsel olarak ters sonuç üretebilen rakip."),
                    ("Fenerbahçe", "Konyaspor", "Konyaspor", 0.55, "İç/dış saha dengesinde zaman zaman sürpriz puan kaybı."),
                    ("Galatasaray", "Hatayspor", "Hatayspor", 0.50, "Geçiş oyununda favoriye karşı ters eşleşme riski."),
                    ("Trabzonspor", "Alanyaspor", "Alanyaspor", 0.55, "Deplasman veya iç sahada yüksek tempolu ters eşleşme."),
                    ("Manchester City", "Tottenham", "Tottenham", 0.65, "Tottenham, Manchester City'ye karşı kontra ataklarla ters sonuç alabiliyor."),
                    ("Arsenal", "Fulham", "Fulham", 0.50, "Londra derbilerinde puan kaybı riski."),
                    ("Real Madrid", "Rayo Vallecano", "Rayo Vallecano", 0.55, "Madrid derbilerinde favoriyi zorlayan oyun yapısı."),
                    ("Bayern", "M'gladbach", "M'gladbach", 0.65, "Bundesliga'da Bayern'e karşı klasik ters rakip."),
                ],
            )


@contextmanager
def get_conn(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    target = db_path or get_db_path()
    conn = sqlite3.connect(target, timeout=20.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=15000;")
    conn.execute("PRAGMA foreign_keys=ON;")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def upsert_match(conn: sqlite3.Connection, data: dict[str, Any]) -> str:
    now = utc_now_iso()
    quarters_json = json.dumps(data.get("quarters", []), ensure_ascii=False)
    stats_json = json.dumps(data.get("stats", {}), ensure_ascii=False)
    records_json = json.dumps(data.get("records", {}), ensure_ascii=False)

    existing = conn.execute(
        "SELECT id, stats_json, records_json, quarters_json FROM matches WHERE id = ?",
        (data["id"],),
    ).fetchone()

    if existing:
        old_stats = json.loads(existing["stats_json"] or "{}")
        new_stats = data.get("stats") or {}
        merged_stats = {**old_stats, **new_stats}

        old_records = json.loads(existing["records_json"] or "{}")
        new_records = data.get("records") or {}
        merged_records = {**old_records, **new_records}

        old_quarters = json.loads(existing["quarters_json"] or "[]")
        merged_quarters = data.get("quarters") or old_quarters

        conn.execute(
            """
            UPDATE matches SET
                country = COALESCE(NULLIF(?, ''), country),
                league = COALESCE(NULLIF(?, ''), league),
                kickoff_time = COALESCE(NULLIF(?, ''), kickoff_time),
                kickoff_at = COALESCE(NULLIF(?, ''), kickoff_at),
                status = ?,
                status_detail = ?,
                home_score = COALESCE(?, home_score),
                away_score = COALESCE(?, away_score),
                ht_home_score = COALESCE(?, ht_home_score),
                ht_away_score = COALESCE(?, ht_away_score),
                quarters_json = ?,
                stats_json = ?,
                records_json = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                data.get("country", ""),
                data.get("league", ""),
                data.get("kickoff_time", ""),
                data.get("kickoff_at", ""),
                data.get("status", "scheduled"),
                data.get("status_detail", ""),
                data.get("home_score"),
                data.get("away_score"),
                data.get("ht_home_score"),
                data.get("ht_away_score"),
                json.dumps(merged_quarters, ensure_ascii=False),
                json.dumps(merged_stats, ensure_ascii=False),
                json.dumps(merged_records, ensure_ascii=False),
                now,
                data["id"],
            ),
        )
    else:
        conn.execute(
            """
            INSERT INTO matches (
                id, source, external_id, sport, country, league, match_date,
                kickoff_time, kickoff_at, home_team, away_team, status, status_detail,
                home_score, away_score, ht_home_score, ht_away_score,
                quarters_json, stats_json, records_json, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                data["id"],
                data.get("source", "unknown"),
                str(data.get("external_id", "")),
                data.get("sport", "football"),
                data.get("country", ""),
                data.get("league", "Genel"),
                data["match_date"],
                data.get("kickoff_time", ""),
                data.get("kickoff_at", f"{data['match_date']}T00:00:00"),
                data["home_team"],
                data["away_team"],
                data.get("status", "scheduled"),
                data.get("status_detail", ""),
                data.get("home_score"),
                data.get("away_score"),
                data.get("ht_home_score"),
                data.get("ht_away_score"),
                quarters_json,
                stats_json,
                records_json,
                now,
            ),
        )
    return data["id"]


def record_odds_snapshot(
    conn: sqlite3.Connection,
    match_id: str,
    bookmaker: str,
    market: str,
    home_odd: float | None = None,
    draw_odd: float | None = None,
    away_odd: float | None = None,
    over_odd: float | None = None,
    under_odd: float | None = None,
    line_value: float | None = None,
) -> None:
    if not any(v and v > 1.0 for v in (home_odd, draw_odd, away_odd, over_odd, under_odd)):
        return

    opening_exists = conn.execute(
        "SELECT 1 FROM odds_snapshots WHERE match_id = ? AND market = ? AND is_opening = 1 LIMIT 1",
        (match_id, market),
    ).fetchone()

    latest = conn.execute(
        """
        SELECT home_odd, draw_odd, away_odd, over_odd, under_odd, line_value
        FROM odds_snapshots
        WHERE match_id = ? AND market = ?
        ORDER BY id DESC LIMIT 1
        """,
        (match_id, market),
    ).fetchone()

    if latest and (
        latest["home_odd"] == home_odd
        and latest["draw_odd"] == draw_odd
        and latest["away_odd"] == away_odd
        and latest["over_odd"] == over_odd
        and latest["under_odd"] == under_odd
        and latest["line_value"] == line_value
    ):
        return

    conn.execute(
        """
        INSERT INTO odds_snapshots (
            match_id, bookmaker, market, home_odd, draw_odd, away_odd,
            over_odd, under_odd, line_value, is_opening, captured_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            match_id,
            bookmaker,
            market,
            home_odd,
            draw_odd,
            away_odd,
            over_odd,
            under_odd,
            line_value,
            0 if opening_exists else 1,
            utc_now_iso(),
        ),
    )


def upsert_news_injury(conn: sqlite3.Connection, item: dict[str, Any]) -> None:
    conn.execute(
        """
        INSERT OR IGNORE INTO match_news_injuries (
            match_id, team, kind, player_name, severity, title, snippet,
            source, url, published_at, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            item["match_id"],
            item.get("team", ""),
            item.get("kind", "news"),
            item.get("player_name", ""),
            item.get("severity", "medium"),
            item["title"],
            item.get("snippet", ""),
            item.get("source", "rss"),
            item.get("url", ""),
            item.get("published_at", ""),
            utc_now_iso(),
        ),
    )


def get_match_odds_summary(conn: sqlite3.Connection, match_id: str) -> dict[str, Any]:
    rows = conn.execute(
        """
        SELECT * FROM odds_snapshots
        WHERE match_id = ?
        ORDER BY id ASC
        """,
        (match_id,),
    ).fetchall()

    summary: dict[str, Any] = {}
    for row in rows:
        mkt = row["market"]
        entry = summary.setdefault(
            mkt,
            {
                "bookmaker": row["bookmaker"],
                "opening": None,
                "latest": None,
                "snapshots_count": 0,
            },
        )
        snap = {
            "home_odd": row["home_odd"],
            "draw_odd": row["draw_odd"],
            "away_odd": row["away_odd"],
            "over_odd": row["over_odd"],
            "under_odd": row["under_odd"],
            "line_value": row["line_value"],
            "captured_at": row["captured_at"],
        }
        if entry["opening"] is None or row["is_opening"] == 1:
            if entry["opening"] is None:
                entry["opening"] = snap
        entry["latest"] = snap
        entry["snapshots_count"] += 1
    return summary


def detect_bogey_for_match(
    conn: sqlite3.Connection,
    sport: str,
    home_team: str,
    away_team: str,
    match_date: str,
) -> tuple[float, str]:
    """Detect bogey-team upset risk from H2H archive and curated bogey_pairs.

    Returns (signed_bogey_for_home, note):
    - Negative means home favorite faces a bogey underdog (or away underdog has bogey edge).
    - Positive means away favorite faces a bogey home underdog.
    """
    h_low = home_team.lower()
    a_low = away_team.lower()

    pairs = conn.execute("SELECT * FROM bogey_pairs").fetchall()
    for p in pairs:
        ta = p["team_a"].lower()
        tb = p["team_b"].lower()
        if (ta in h_low and tb in a_low) or (tb in h_low and ta in a_low):
            upset_low = p["upset_team"].lower()
            strength = float(p["bogey_strength"])
            # If away team is the bogey upset team, bias against home (-strength); else +strength
            signed = -strength if upset_low in a_low else strength
            return round(signed, 2), str(p["note"] or f"Kayıtlı ters eşleşme ({p['upset_team']})")

    # Check H2H history in local archive
    h2h_rows = conn.execute(
        """
        SELECT home_team, away_team, home_score, away_score
        FROM matches
        WHERE sport = ?
          AND status = 'finished'
          AND match_date < ?
          AND home_score IS NOT NULL
          AND away_score IS NOT NULL
          AND ((home_team = ? AND away_team = ?) OR (home_team = ? AND away_team = ?))
        ORDER BY match_date DESC
        LIMIT 8
        """,
        (sport, match_date, home_team, away_team, away_team, home_team),
    ).fetchall()

    if len(h2h_rows) >= 2:
        home_pts = 0
        away_pts = 0
        for r in h2h_rows:
            hs, as_ = int(r["home_score"]), int(r["away_score"])
            if r["home_team"] == home_team:
                if hs > as_:
                    home_pts += 3
                elif hs == as_:
                    home_pts += 1
                    away_pts += 1
                else:
                    away_pts += 3
            else:
                if as_ > hs:
                    home_pts += 3
                elif as_ == hs:
                    home_pts += 1
                    away_pts += 1
                else:
                    away_pts += 3
        diff = (home_pts - away_pts) / (len(h2h_rows) * 3.0)
        return round(max(-0.8, min(0.8, diff)), 2), f"Arşiv H2H ({len(h2h_rows)} maç)"

    return 0.0, ""


def get_match_context_factors(conn: sqlite3.Connection, match_id: str) -> dict[str, Any]:
    row = conn.execute(
        "SELECT * FROM match_context_factors WHERE match_id = ?", (match_id,)
    ).fetchone()
    if row:
        return dict(row)

    m = conn.execute(
        "SELECT sport, home_team, away_team, match_date FROM matches WHERE id = ?",
        (match_id,),
    ).fetchone()
    bogey_score, bogey_note = (
        detect_bogey_for_match(conn, m["sport"], m["home_team"], m["away_team"], m["match_date"])
        if m
        else (0.0, "")
    )
    return {
        "match_id": match_id,
        "bogey_score": bogey_score,
        "bogey_note": bogey_note,
        "is_post_international": 0,
        "home_intl_players": 0,
        "away_intl_players": 0,
        "weather_city": "",
        "weather_temp_c": None,
        "weather_precip_mm": None,
        "weather_wind_kmh": None,
        "weather_fav_penalty": 0.0,
        "home_need_score": 5.0,
        "away_need_score": 5.0,
        "home_league_rank": None,
        "away_league_rank": None,
        "notes": "",
    }


def upsert_match_context_factors(
    conn: sqlite3.Connection, match_id: str, updates: dict[str, Any]
) -> dict[str, Any]:
    current = get_match_context_factors(conn, match_id)
    merged = {**current, **{k: v for k, v in updates.items() if v is not None}, "match_id": match_id}
    conn.execute(
        """
        INSERT INTO match_context_factors (
            match_id, bogey_score, bogey_note, is_post_international,
            home_intl_players, away_intl_players, weather_city,
            weather_temp_c, weather_precip_mm, weather_wind_kmh,
            weather_fav_penalty, home_need_score, away_need_score,
            home_league_rank, away_league_rank, notes, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(match_id) DO UPDATE SET
            bogey_score = excluded.bogey_score,
            bogey_note = excluded.bogey_note,
            is_post_international = excluded.is_post_international,
            home_intl_players = excluded.home_intl_players,
            away_intl_players = excluded.away_intl_players,
            weather_city = excluded.weather_city,
            weather_temp_c = excluded.weather_temp_c,
            weather_precip_mm = excluded.weather_precip_mm,
            weather_wind_kmh = excluded.weather_wind_kmh,
            weather_fav_penalty = excluded.weather_fav_penalty,
            home_need_score = excluded.home_need_score,
            away_need_score = excluded.away_need_score,
            home_league_rank = excluded.home_league_rank,
            away_league_rank = excluded.away_league_rank,
            notes = excluded.notes,
            updated_at = excluded.updated_at
        """,
        (
            match_id,
            float(merged.get("bogey_score", 0.0)),
            str(merged.get("bogey_note", "")),
            int(bool(merged.get("is_post_international", 0))),
            int(merged.get("home_intl_players", 0)),
            int(merged.get("away_intl_players", 0)),
            str(merged.get("weather_city", "")),
            merged.get("weather_temp_c"),
            merged.get("weather_precip_mm"),
            merged.get("weather_wind_kmh"),
            float(merged.get("weather_fav_penalty", 0.0)),
            float(merged.get("home_need_score", 5.0)),
            float(merged.get("away_need_score", 5.0)),
            merged.get("home_league_rank"),
            merged.get("away_league_rank"),
            str(merged.get("notes", "")),
            utc_now_iso(),
        ),
    )
    return get_match_context_factors(conn, match_id)
