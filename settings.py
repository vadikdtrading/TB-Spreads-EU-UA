from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

@dataclass
class Settings:
    cache_dir: Path = Path(os.getenv("CACHE_DIR", "cache"))
    cache_ttl_hours_eu: int = int(os.getenv("CACHE_TTL_HOURS_EU", "6"))
    cache_ttl_hours_ua: int = int(os.getenv("CACHE_TTL_HOURS_UA", "6"))
    cache_ttl_hours_fx: int = int(os.getenv("CACHE_TTL_HOURS_FX", "24"))
    request_timeout_s: int = int(os.getenv("REQUEST_TIMEOUT_S", "30"))
    request_retries: int = int(os.getenv("REQUEST_RETRIES", "3"))
    default_days: int = int(os.getenv("DEFAULT_DAYS", "90"))
    default_zones: str = os.getenv("DEFAULT_ZONES", "DE-LU,PL,HU,RO,SK")
    app_password: str = os.getenv("APP_PASSWORD", "")
    enable_api: bool = os.getenv("ENABLE_API", "true").lower() == "true"

settings = Settings()
settings.cache_dir.mkdir(exist_ok=True)
