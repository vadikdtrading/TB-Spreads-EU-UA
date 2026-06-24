from __future__ import annotations

from datetime import date
import pandas as pd
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware

from data_sources import fetch_energycharts, fetch_oree_range, fetch_nbu_eur, attach_fx_to_ua
from spreads import top_bottom_spread, bess_arbitrage_proxy

app = FastAPI(title="DAM Top-Bottom Spread API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def load_prices(start: date, end: date, zones: str, include_ua: bool):
    frames = []
    zone_list = [z.strip() for z in zones.split(",") if z.strip()]
    if zone_list:
        frames.append(fetch_energycharts(zone_list, start, end))
    if include_ua:
        ua = fetch_oree_range(start, end)
        fx = fetch_nbu_eur(start, end)
        frames.append(attach_fx_to_ua(ua, fx))
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/spreads")
def get_spreads(start: date, end: date, zones: str = Query("DE-LU,PL,HU,RO,SK"), include_ua: bool = True, metric: str = "TB2"):
    n = 2 if metric.upper() == "TB2" else 4
    prices = load_prices(start, end, zones, include_ua)
    tb = top_bottom_spread(prices, n=n)
    tb = tb.rename(columns={"date_local": "date", f"TB{n}": "spread", f"top{n}_avg": "top_avg", f"bottom{n}_avg": "bottom_avg"})
    return tb[["date", "zone", "spread", "top_avg", "bottom_avg", "hours"]].to_dict(orient="records")


@app.get("/api/bess")
def get_bess(start: date, end: date, zones: str = Query("DE-LU,PL,HU,RO,SK"), include_ua: bool = True, duration_h: int = 2, rte: float = 0.88):
    prices = load_prices(start, end, zones, include_ua)
    out = bess_arbitrage_proxy(prices, duration_h=duration_h, round_trip_efficiency=rte)
    out = out.rename(columns={"date_local": "date"})
    return out.to_dict(orient="records")
