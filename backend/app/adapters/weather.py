from __future__ import annotations

from datetime import datetime
from typing import Any

import httpx


TEAM_CITY_COORDS: dict[str, tuple[str, float, float]] = {
    "galatasaray": ("İstanbul", 41.103, 28.991),
    "fenerbahçe": ("İstanbul", 40.987, 29.036),
    "beşiktaş": ("İstanbul", 41.039, 28.994),
    "kasımpaşa": ("İstanbul", 41.033, 28.972),
    "başakşehir": ("İstanbul", 41.123, 28.808),
    "eyüpspor": ("İstanbul", 41.049, 28.932),
    "trabzonspor": ("Trabzon", 41.005, 39.644),
    "göztepe": ("İzmir", 38.400, 27.081),
    "samsunspor": ("Samsun", 41.230, 36.456),
    "konyaspor": ("Konya", 37.946, 32.487),
    "antalyaspor": ("Antalya", 36.897, 30.654),
    "alanyaspor": ("Alanya", 36.535, 32.043),
    "kayserispor": ("Kayseri", 38.737, 35.423),
    "sivasspor": ("Sivas", 39.728, 36.985),
    "gaziantep": ("Gaziantep", 37.131, 37.381),
    "hatayspor": ("Mersin", 36.774, 34.544),
    "rizespor": ("Rize", 41.025, 40.587),
    "bodrum": ("Bodrum", 37.041, 27.434),
    "adana demirspor": ("Adana", 37.064, 35.374),
    "ankaragücü": ("Ankara", 39.961, 32.607),
    "gençlerbirliği": ("Ankara", 39.961, 32.607),
    "dynamo kiev": ("Kyiv", 50.450, 30.523),
    "dinamo kiev": ("Kyiv", 50.450, 30.523),
    "shakhtar": ("Lviv", 49.839, 24.029),
    "tottenham": ("London", 51.604, -0.066),
    "arsenal": ("London", 51.555, -0.108),
    "chelsea": ("London", 51.481, -0.191),
    "fulham": ("London", 51.475, -0.221),
    "liverpool": ("Liverpool", 53.431, -2.961),
    "manchester": ("Manchester", 53.483, -2.200),
    "real madrid": ("Madrid", 40.453, -3.688),
    "atletico madrid": ("Madrid", 40.436, -3.599),
    "barcelona": ("Barcelona", 41.381, 2.122),
    "bayern": ("Munich", 48.218, 11.624),
    "dortmund": ("Dortmund", 51.492, 7.451),
    "inter": ("Milan", 45.478, 9.124),
    "milan": ("Milan", 45.478, 9.124),
    "juventus": ("Turin", 45.109, 7.641),
    "napoli": ("Naples", 40.828, 14.193),
    "psg": ("Paris", 48.841, 2.253),
    "benfica": ("Lisbon", 38.753, -9.185),
    "porto": ("Porto", 41.161, -8.583),
    "ajax": ("Amsterdam", 52.314, 4.941),
}

GENERIC_CLUB_WORDS = {
    "fc", "fk", "sk", "jk", "cf", "ac", "as", "sc", "cd", "rc", "bk", "ik",
    "dynamo", "dinamo", "real", "inter", "sporting", "united", "city", "athletic",
    "atletico", "olympic", "olympique", "lokomotiv", "spartak", "zenit", "cska",
}


def _resolve_city_coords(home_team: str, country: str = "") -> tuple[str, float, float] | None:
    low = home_team.lower()
    for key, val in TEAM_CITY_COORDS.items():
        if key in low:
            return val

    # Pick meaningful city-like tokens (skip generic club prefixes like FC/Dynamo/Real)
    tokens = [t for t in home_team.replace("-", " ").split() if t.lower() not in GENERIC_CLUB_WORDS and len(t) >= 3]
    query = tokens[-1] if tokens else country
    if not query or len(query) < 3:
        return None
    try:
        with httpx.Client(timeout=6.0) as client:
            r = client.get(
                "https://geocoding-api.open-meteo.com/v1/search",
                params={"name": query, "count": 3, "language": "tr"},
            )
            r.raise_for_status()
            results = r.json().get("results") or []
            if results:
                # Prefer populated places over mountain peaks / features
                c_low = (country or "").lower()
                for res in results:
                    fcode = str(res.get("feature_code", ""))
                    res_country = str(res.get("country", "")).lower()
                    if fcode.startswith("PP") and (not c_low or c_low in res_country or res_country in c_low):
                        return str(res.get("name", query)), float(res["latitude"]), float(res["longitude"])
                for res in results:
                    if str(res.get("feature_code", "")).startswith("PP"):
                        return str(res.get("name", query)), float(res["latitude"]), float(res["longitude"])
    except Exception:
        return None
    return None


def compute_weather_fav_penalty(
    sport: str, temp_c: float | None, precip_mm: float | None, wind_kmh: float | None
) -> float:
    """Compute adverse-weather penalty on technical/heavy favorite (0 to 1.0)."""
    if sport == "basketball":
        return 0.0  # Indoor arena

    penalty = 0.0
    if precip_mm is not None:
        if precip_mm >= 4.0:
            penalty += 0.45
        elif precip_mm >= 1.5:
            penalty += 0.25
        elif precip_mm >= 0.4:
            penalty += 0.10

    if wind_kmh is not None:
        if wind_kmh >= 38.0:
            penalty += 0.35
        elif wind_kmh >= 24.0:
            penalty += 0.18

    if temp_c is not None:
        if temp_c <= 1.0 or temp_c >= 33.0:
            penalty += 0.20
        elif temp_c <= 5.0 or temp_c >= 29.0:
            penalty += 0.08

    return round(min(1.0, penalty), 2)


def fetch_match_weather(
    sport: str, home_team: str, match_date: str, kickoff_time: str = "20:00", country: str = ""
) -> dict[str, Any]:
    if sport == "basketball":
        return {
            "weather_city": "Kapalı Salon",
            "weather_temp_c": 21.0,
            "weather_precip_mm": 0.0,
            "weather_wind_kmh": 0.0,
            "weather_fav_penalty": 0.0,
        }

    coords = _resolve_city_coords(home_team, country)
    if not coords:
        return {}

    city, lat, lon = coords
    try:
        hour = int((kickoff_time or "20:00").split(":")[0])
        hour = max(0, min(23, hour))
    except Exception:
        hour = 20

    try:
        with httpx.Client(timeout=8.0) as client:
            resp = client.get(
                "https://api.open-meteo.com/v1/forecast",
                params={
                    "latitude": lat,
                    "longitude": lon,
                    "hourly": "temperature_2m,precipitation,windspeed_10m",
                    "start_date": match_date,
                    "end_date": match_date,
                    "timezone": "auto",
                },
            )
            resp.raise_for_status()
            hourly = resp.json().get("hourly") or {}
    except Exception:
        return {}

    temps = hourly.get("temperature_2m") or []
    precs = hourly.get("precipitation") or []
    winds = hourly.get("windspeed_10m") or []

    if hour >= len(temps):
        return {}

    temp_c = float(temps[hour]) if temps[hour] is not None else None
    precip_mm = float(precs[hour]) if hour < len(precs) and precs[hour] is not None else None
    wind_kmh = float(winds[hour]) if hour < len(winds) and winds[hour] is not None else None
    penalty = compute_weather_fav_penalty(sport, temp_c, precip_mm, wind_kmh)

    return {
        "weather_city": city,
        "weather_temp_c": temp_c,
        "weather_precip_mm": precip_mm,
        "weather_wind_kmh": wind_kmh,
        "weather_fav_penalty": penalty,
    }
