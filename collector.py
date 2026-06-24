from __future__ import annotations

from datetime import date, timedelta
import argparse
import logging

from config import DEFAULT_ZONES
from data_sources import fetch_energycharts, fetch_oree_range, fetch_nbu_eur, attach_fx_to_ua

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)


def collect(days: int = 120, zones: list[str] | None = None, force_refresh: bool = True) -> None:
    end = date.today()
    start = end - timedelta(days=days)
    zones = zones or DEFAULT_ZONES
    log.info("Collecting EU prices: %s %s..%s", zones, start, end)
    eu = fetch_energycharts(zones, start, end, force_refresh=force_refresh)
    log.info("EU rows: %s", len(eu))
    log.info("Collecting UA OREE prices")
    ua = fetch_oree_range(start, end, force_refresh=force_refresh)
    log.info("UA rows: %s", len(ua))
    log.info("Collecting NBU FX")
    fx = fetch_nbu_eur(start, end, force_refresh=force_refresh)
    ua_eur = attach_fx_to_ua(ua, fx)
    log.info("UA with FX rows: %s", len(ua_eur))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=120)
    parser.add_argument("--zones", default=",".join(DEFAULT_ZONES))
    parser.add_argument("--no-force", action="store_true")
    args = parser.parse_args()
    collect(days=args.days, zones=[z.strip() for z in args.zones.split(",") if z.strip()], force_refresh=not args.no_force)
