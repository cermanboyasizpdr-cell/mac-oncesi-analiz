from __future__ import annotations

from typing import Any

import httpx

from app.adapters.espn import _normalize_name


STANDINGS_MAP: list[tuple[str, str, str]] = [
    ("football", "türkiye", "soccer/tur.1"),
    ("football", "süper lig", "soccer/tur.1"),
    ("football", "ingiltere", "soccer/eng.1"),
    ("football", "premier", "soccer/eng.1"),
    ("football", "ispanya", "soccer/esp.1"),
    ("football", "la liga", "soccer/esp.1"),
    ("football", "italya", "soccer/ita.1"),
    ("football", "serie a", "soccer/ita.1"),
    ("football", "almanya", "soccer/ger.1"),
    ("football", "bundesliga", "soccer/ger.1"),
    ("football", "fransa", "soccer/fra.1"),
    ("football", "ligue 1", "soccer/fra.1"),
    ("basketball", "nba", "basketball/nba"),
]


def _pick_espn_standings_endpoint(sport: str, league: str) -> str | None:
    low = league.lower()
    for sp, token, endpoint in STANDINGS_MAP:
        if sp == sport and token in low:
            return endpoint
    return None


def _need_score_from_table(rank: int, total_teams: int, pts: float, leader_pts: float, relegation_pts: float | None) -> float:
    """Estimate motivation / need-for-points score (0-10)."""
    if total_teams <= 2:
        return 5.0
    # Title race
    if rank <= 3 or (leader_pts - pts) <= 6:
        return 8.5 if rank > 1 else 7.5
    # European / playoff zone
    if rank <= max(5, int(total_teams * 0.3)):
        return 7.2
    # Relegation danger
    if rank >= total_teams - 4:
        return 9.2
    if relegation_pts is not None and (pts - relegation_pts) <= 5:
        return 8.5
    # Comfortable mid-table
    return 4.2


def fetch_standings_need_scores(
    sport: str, league: str, home_team: str, away_team: str
) -> dict[str, Any]:
    endpoint = _pick_espn_standings_endpoint(sport, league)
    if not endpoint:
        return {}

    url = f"https://site.api.espn.com/apis/v2/sports/{endpoint}/standings"
    try:
        with httpx.Client(headers={"User-Agent": "Mozilla/5.0"}, timeout=8.0) as client:
            resp = client.get(url)
            resp.raise_for_status()
            data = resp.json()
    except Exception:
        return {}

    entries: list[dict[str, Any]] = []
    for child in data.get("children") or [data]:
        standings = child.get("standings") or {}
        for idx, ent in enumerate(standings.get("entries") or []):
            team_name = str((ent.get("team") or {}).get("displayName", ""))
            stats = {s.get("name"): s.get("value") for s in (ent.get("stats") or [])}
            pts = float(stats.get("points") or stats.get("winPercent") or 0)
            rank = int(stats.get("rank") or (idx + 1))
            entries.append({"team": team_name, "norm": _normalize_name(team_name), "rank": rank, "pts": pts})

    if not entries:
        return {}

    entries.sort(key=lambda x: x["rank"])
    total = len(entries)
    leader_pts = entries[0]["pts"]
    rel_idx = max(0, total - 3)
    relegation_pts = entries[rel_idx]["pts"] if sport == "football" else None

    nh = _normalize_name(home_team)
    na = _normalize_name(away_team)

    out: dict[str, Any] = {}
    for ent in entries:
        en = ent["norm"]
        if not en:
            continue
        if en in nh or nh in en:
            out["home_league_rank"] = ent["rank"]
            out["home_need_score"] = _need_score_from_table(
                ent["rank"], total, ent["pts"], leader_pts, relegation_pts
            )
        if en in na or na in en:
            out["away_league_rank"] = ent["rank"]
            out["away_need_score"] = _need_score_from_table(
                ent["rank"], total, ent["pts"], leader_pts, relegation_pts
            )
    return out
