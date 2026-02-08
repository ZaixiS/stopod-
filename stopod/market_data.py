"""Market data via Yahoo Finance (free, no API key required)."""

import logging
import yfinance as yf
from concurrent.futures import ThreadPoolExecutor, as_completed

from stopod.models import MarketSnapshot

log = logging.getLogger(__name__)


def get_snapshot(ticker: str) -> MarketSnapshot:
    """Fetch current market snapshot for a single ticker."""
    try:
        t = yf.Ticker(ticker)
        info = t.info
        return MarketSnapshot(
            price=info.get("currentPrice", info.get("regularMarketPrice", 0.0)),
            change_pct=_calc_change(info),
            volume=info.get("volume", info.get("regularMarketVolume", 0)),
            avg_volume=info.get("averageVolume", 0),
            market_cap=info.get("marketCap", 0.0),
            day_high=info.get("dayHigh", info.get("regularMarketDayHigh", 0.0)),
            day_low=info.get("dayLow", info.get("regularMarketDayLow", 0.0)),
            prev_close=info.get("previousClose", info.get("regularMarketPreviousClose", 0.0)),
        )
    except Exception as e:
        log.warning(f"yfinance failed for {ticker}: {e}")
        return MarketSnapshot()


def _calc_change(info: dict) -> float:
    price = info.get("currentPrice", info.get("regularMarketPrice", 0))
    prev = info.get("previousClose", info.get("regularMarketPreviousClose", 0))
    if prev and price:
        return round((price - prev) / prev * 100, 2)
    return 0.0


def get_snapshots(tickers: list[str], max_workers: int = 5) -> dict[str, MarketSnapshot]:
    """Fetch snapshots for all tickers in parallel."""
    snapshots: dict[str, MarketSnapshot] = {}
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {pool.submit(get_snapshot, t): t for t in tickers}
        for fut in as_completed(futures):
            ticker = futures[fut]
            try:
                snapshots[ticker] = fut.result()
            except Exception as e:
                log.error(f"Snapshot failed for {ticker}: {e}")
                snapshots[ticker] = MarketSnapshot()
    return snapshots
