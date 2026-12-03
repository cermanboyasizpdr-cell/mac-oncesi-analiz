from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


DEFAULT_RSS_FEEDS = [
    "https://www.ntvspor.net/rss/kategori/futbol",
    "https://www.ntvspor.net/rss/kategori/basketbol",
]

DEFAULT_FAST_MODEL = "openai/gpt-oss-20b"
DEFAULT_ANALYST_MODEL = "openai/gpt-oss-120b"


def get_data_dir() -> Path:
    env_dir = os.environ.get("MAC_ONCESI_DATA_DIR")
    if env_dir:
        path = Path(env_dir)
    else:
        path = Path(__file__).resolve().parent.parent / "data"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_db_path() -> Path:
    env_db = os.environ.get("MAC_ONCESI_DB_PATH")
    if env_db:
        path = Path(env_db)
        path.parent.mkdir(parents=True, exist_ok=True)
        return path
    return get_data_dir() / "mac_oncesi.db"


def get_config_path() -> Path:
    return get_data_dir() / "settings.json"


def is_public_web_mode() -> bool:
    return os.environ.get("PUBLIC_WEB_MODE", "").strip().lower() in ("1", "true", "yes", "on")


def get_admin_secret() -> str:
    return os.environ.get("ADMIN_SECRET", "").strip()


class CalibrationWeights(BaseModel):
    w_market: float = 0.45
    w_pattern: float = 0.35
    w_upset: float = 0.20
    last_calibrated_at: str = ""
    sample_matches: int = 0
    best_brier_score: float | None = None
    upset_catch_rate: float | None = None


class AppSettings(BaseModel):
    groq_api_key: str = ""
    groq_fast_model: str = DEFAULT_FAST_MODEL
    groq_analyst_model: str = DEFAULT_ANALYST_MODEL
    enabled_adapters: dict[str, bool] = Field(
        default_factory=lambda: {
            "mackolik": True,
            "espn": True,
            "sofascore": True,
            "news_rss": True,
        }
    )
    custom_rss_feeds: list[str] = Field(default_factory=lambda: list(DEFAULT_RSS_FEEDS))
    default_lookback_days: int = 7
    calibration: CalibrationWeights = Field(default_factory=CalibrationWeights)


def mask_api_key(key: str) -> str:
    clean = (key or "").strip()
    if not clean:
        return ""
    if len(clean) <= 10:
        return "*" * len(clean)
    return f"{clean[:6]}...{clean[-4:]}"


def load_settings() -> AppSettings:
    path = get_config_path()
    if not path.exists():
        return AppSettings()
    try:
        raw: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        return AppSettings(**raw)
    except Exception:
        return AppSettings()


def save_settings(settings: AppSettings) -> AppSettings:
    path = get_config_path()
    path.write_text(settings.model_dump_json(indent=2), encoding="utf-8")
    return settings
