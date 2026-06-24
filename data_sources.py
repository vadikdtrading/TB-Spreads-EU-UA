"""Production data loaders with retries and Parquet cache."""
from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Iterable
import logging
import time

import pandas as pd
import requests
from bs4 import BeautifulSoup

from config import EU_ZONES, UA_ZONE
from settings import settings
from storage import read_cache, write_cache

log = logging.getLogger(__name__)

ENERGY_CHARTS_PRICE_URL = "https://api.energy-charts.info/price"
OREE_PRICECTR_URL = "https://www.oree.com.ua/index.php/pricectr"
NBU_FX_URL = "https://bank.gov.ua/NBU_Exchange/exchange_site"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; tb-spread-dashboard-production/1.0; market analytics)"
}


def _get(url: str, params: dict | None = None) -> requests.Response:
    last_exc = None
    for attempt in range(1, settings.request_retries + 1):
        try:
            r = requests.get(url, params=params or {}, headers=HEADERS, timeout=settings.request_timeout_s)
            r.raise_for_status()
            return r
        except Exception as exc:
            last_exc = exc
            time.sleep(min(2 ** attempt, 10))
    raise RuntimeError(f"Request failed after {settings.request_retries} retries: {url}; {last_exc}")


def _json(url: str, params: dict) -> object:
    return _get(url, params).json()


def _text(url: str, params: dict | None = None) -> str:
    r = _get(url, params)
    if not r.encoding or r.encoding.lower() in {"iso-8859-1", "windows-1252"}:
        r.encoding = "utf-8"
    return r.text


# ---------- Energy-Charts ----------
def fetch_energycharts_zone_live(bzn: str, start: date, end: date) -> pd.DataFrame:
    js = _json(ENERGY_CHARTS_PRICE_URL, {"bzn": bzn, "start": start.isoformat(), "end": end.isoformat()})
    if "unix_seconds" not in js or "price" not in js:
        raise ValueError(f"Unexpected Energy-Charts response for {bzn}: keys={list(js)[:10]}")
    tz = EU_ZONES[bzn].timezone
    df = pd.DataFrame({
        "datetime_utc": pd.to_datetime(js["unix_seconds"], unit="s", utc=True),
        "price_eur": pd.to_numeric(js["price"], errors="coerce"),
    }).dropna(subset=["price_eur"])
    df["datetime_local"] = df["datetime_utc"].dt.tz_convert(tz)
    df["date_local"] = df["datetime_local"].dt.date
    df["hour_local"] = df["datetime_local"].dt.hour + 1
    df["zone"] = bzn
    return df[["datetime_utc", "datetime_local", "date_local", "hour_local", "zone", "price_eur"]]


def fetch_energycharts_zone(bzn: str, start: date, end: date, force_refresh: bool = False) -> pd.DataFrame:
    key = f"eu_{bzn}_{start}_{end}"
    if not force_refresh:
        cached = read_cache(key, settings.cache_ttl_hours_eu)
        if cached is not None:
            return cached
    df = fetch_energycharts_zone_live(bzn, start, end)
    write_cache(key, df)
    return df


def fetch_energycharts(zones: Iterable[str], start: date, end: date, sleep_s: float = 0.15, force_refresh: bool = False) -> pd.DataFrame:
    frames, errors = [], []
    for z in zones:
        try:
            frames.append(fetch_energycharts_zone(z, start, end, force_refresh=force_refresh))
            time.sleep(sleep_s)
        except Exception as exc:
            log.warning("EU zone load failed: %s: %s", z, exc)
            errors.append((z, str(exc)))
    if not frames:
        raise RuntimeError(f"No EU data loaded. Errors: {errors}")
    df = pd.concat(frames, ignore_index=True)
    df.attrs["errors"] = errors
    return df


# ---------- OREE ----------
def parse_oree_pricectr_html(html: str, year: int | None = None, month: int | None = None) -> pd.DataFrame:
    soup = BeautifulSoup(html, "lxml")
    rows = []
    for table in soup.find_all("table"):
        for tr in table.find_all("tr"):
            cells = [c.get_text(" ", strip=True).replace("\xa0", " ") for c in tr.find_all(["td", "th"])]
            if len(cells) < 25:
                continue
            dt = pd.to_datetime(cells[0], format="%d.%m.%Y", errors="coerce")
            if pd.isna(dt):
                continue
            if year is not None and dt.year != year:
                continue
            if month is not None and dt.month != month:
                continue
            for h in range(1, 25):
                raw = cells[h].replace(" ", "").replace(",", ".")
                price = pd.to_numeric(raw, errors="coerce")
                if pd.notna(price):
                    local_ts = pd.Timestamp(dt.date()).tz_localize(UA_ZONE.timezone) + pd.Timedelta(hours=h - 1)
                    rows.append({
                        "datetime_utc": local_ts.tz_convert("UTC"),
                        "datetime_local": local_ts,
                        "date_local": local_ts.date(),
                        "hour_local": h,
                        "zone": UA_ZONE.code,
                        "price_uah": float(price),
                    })
    if not rows:
        raise ValueError("Could not find OREE hourly DAM table in HTML")
    return pd.DataFrame(rows).drop_duplicates(["date_local", "hour_local", "zone"]).sort_values(["date_local", "hour_local"])


def fetch_oree_month_live(year: int, month: int) -> pd.DataFrame:
    attempted = []
    for params in [
        {"date": f"{month:02d}.{year}"},
        {"month": f"{month:02d}", "year": str(year)},
        {},
    ]:
        try:
            attempted.append(params)
            html = _text(OREE_PRICECTR_URL, params=params)
            return parse_oree_pricectr_html(html, year=year, month=month)
        except Exception as exc:
            log.info("OREE attempt failed params=%s: %s", params, exc)
    raise RuntimeError(f"Failed to fetch/parse OREE month {year}-{month:02d}; attempted={attempted}")


def fetch_oree_month(year: int, month: int, force_refresh: bool = False) -> pd.DataFrame:
    key = f"ua_oree_{year}_{month:02d}"
    if not force_refresh:
        cached = read_cache(key, settings.cache_ttl_hours_ua)
        if cached is not None:
            return cached
    df = fetch_oree_month_live(year, month)
    write_cache(key, df)
    return df


def fetch_oree_range(start: date, end: date, force_refresh: bool = False) -> pd.DataFrame:
    months = pd.period_range(start, end, freq="M")
    frames = [fetch_oree_month(p.year, p.month, force_refresh=force_refresh) for p in months]
    df = pd.concat(frames, ignore_index=True)
    mask = (pd.to_datetime(df["date_local"]) >= pd.Timestamp(start)) & (pd.to_datetime(df["date_local"]) <= pd.Timestamp(end))
    return df.loc[mask].reset_index(drop=True)


# ---------- NBU FX ----------
def fetch_nbu_eur_live(start: date, end: date) -> pd.DataFrame:
    js = _json(NBU_FX_URL, {
        "start": pd.Timestamp(start).strftime("%Y%m%d"),
        "end": pd.Timestamp(end).strftime("%Y%m%d"),
        "valcode": "eur",
        "sort": "exchangedate",
        "order": "asc",
        "json": "",
    })
    df = pd.DataFrame(js)
    if df.empty:
        raise ValueError("NBU returned empty FX dataset")
    df["date_local"] = pd.to_datetime(df["exchangedate"], format="%d.%m.%Y", errors="coerce").dt.date
    df["uah_per_eur"] = pd.to_numeric(df["rate"], errors="coerce")
    return df[["date_local", "uah_per_eur"]].dropna().drop_duplicates("date_local")


def fetch_nbu_eur(start: date, end: date, force_refresh: bool = False) -> pd.DataFrame:
    key = f"fx_eur_uah_{start}_{end}"
    if not force_refresh:
        cached = read_cache(key, settings.cache_ttl_hours_fx)
        if cached is not None:
            return cached
    df = fetch_nbu_eur_live(start, end)
    write_cache(key, df)
    return df


def attach_fx_to_ua(ua: pd.DataFrame, fx: pd.DataFrame) -> pd.DataFrame:
    ua = ua.copy()
    fx_idx = fx.copy()
    fx_idx["date_local"] = pd.to_datetime(fx_idx["date_local"])
    full_dates = pd.date_range(pd.to_datetime(ua["date_local"]).min(), pd.to_datetime(ua["date_local"]).max(), freq="D")
    fx_full = (fx_idx.set_index("date_local")[["uah_per_eur"]]
               .reindex(full_dates).ffill().bfill().rename_axis("date_local").reset_index())
    fx_full["date_local"] = fx_full["date_local"].dt.date
    ua = ua.merge(fx_full, on="date_local", how="left")
    ua["price_eur"] = ua["price_uah"] / ua["uah_per_eur"]
    return ua
