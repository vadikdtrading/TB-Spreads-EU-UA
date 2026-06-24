from __future__ import annotations

from datetime import datetime, timezone, timedelta
from pathlib import Path
import pandas as pd

from settings import settings


def cache_path(key: str) -> Path:
    safe = key.replace("/", "_").replace(":", "_").replace(" ", "_")
    return settings.cache_dir / f"{safe}.parquet"


def is_fresh(path: Path, ttl_hours: int) -> bool:
    if not path.exists():
        return False
    modified = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
    return datetime.now(timezone.utc) - modified < timedelta(hours=ttl_hours)


def read_cache(key: str, ttl_hours: int) -> pd.DataFrame | None:
    path = cache_path(key)
    if not is_fresh(path, ttl_hours):
        return None
    try:
        return pd.read_parquet(path)
    except Exception:
        return None


def write_cache(key: str, df: pd.DataFrame) -> None:
    path = cache_path(key)
    tmp = path.with_suffix(".tmp.parquet")
    df.to_parquet(tmp, index=False)
    tmp.replace(path)
