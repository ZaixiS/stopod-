"""News search via Google News RSS + Yahoo Finance (free, no API key).

DuckDuckGo has TLS issues in some environments, so we use:
  1. yfinance Ticker.news (Yahoo Finance API)
  2. Google News RSS feed (xml parsing)
Both are free and require no API keys.
"""

import logging
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from html import unescape

import requests
import yfinance as yf

from stopod.config import SEARCH_RESULTS_PER_STOCK
from stopod.models import RawFinding

log = logging.getLogger(__name__)

# Suppress SSL warnings for Google News RSS (proxy environments)
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


def _search_yfinance_news(ticker: str) -> list[RawFinding]:
    """Fetch news from Yahoo Finance via yfinance."""
    findings = []
    try:
        t = yf.Ticker(ticker)
        news_items = t.news or []
        for item in news_items[:SEARCH_RESULTS_PER_STOCK]:
            content = item.get("content", {})
            title = content.get("title", "")
            summary = content.get("summary", content.get("description", ""))
            url_info = content.get("canonicalUrl", content.get("clickThroughUrl", {}))
            url = url_info.get("url", "") if isinstance(url_info, dict) else ""
            pub_date = content.get("pubDate", "")
            provider = content.get("provider", {})
            provider_name = provider.get("displayName", "") if isinstance(provider, dict) else ""

            if not title:
                continue

            findings.append(RawFinding(
                source_channel="yahoo_finance",
                ticker=ticker,
                headline=title,
                summary=summary[:500] if summary else "",
                url=url,
                published_at=pub_date,
                source_type="secondary",
                key_quotes=[],
            ))
    except Exception as e:
        log.warning(f"yfinance news failed for {ticker}: {e}")
    return findings


def _search_google_news_rss(query: str, ticker: str,
                             max_results: int = SEARCH_RESULTS_PER_STOCK) -> list[RawFinding]:
    """Search Google News RSS feed."""
    findings = []
    try:
        url = (
            f"https://news.google.com/rss/search?"
            f"q={requests.utils.quote(query)}&hl=en-US&gl=US&ceid=US:en"
        )
        resp = requests.get(url, timeout=15, verify=False)
        resp.raise_for_status()

        root = ET.fromstring(resp.text)
        items = root.findall(".//item")

        for item in items[:max_results]:
            title_el = item.find("title")
            link_el = item.find("link")
            desc_el = item.find("description")
            pub_el = item.find("pubDate")
            source_el = item.find("source")

            title = title_el.text if title_el is not None and title_el.text else ""
            link = link_el.text if link_el is not None and link_el.text else ""
            desc = unescape(desc_el.text) if desc_el is not None and desc_el.text else ""
            pub_date = pub_el.text if pub_el is not None and pub_el.text else ""
            source = source_el.text if source_el is not None and source_el.text else ""

            # Clean HTML tags from description
            import re
            desc = re.sub(r"<[^>]+>", "", desc)

            findings.append(RawFinding(
                source_channel="google_news",
                ticker=ticker,
                headline=title,
                summary=desc[:500],
                url=link,
                published_at=pub_date,
                source_type="secondary",
                key_quotes=[],
            ))
    except Exception as e:
        log.warning(f"Google News RSS failed for '{query}': {e}")
    return findings


def search_stock_news(ticker: str, company_name: str,
                      max_results: int = SEARCH_RESULTS_PER_STOCK) -> list[RawFinding]:
    """Search news for a single stock using multiple sources."""
    seen_urls: set[str] = set()
    findings: list[RawFinding] = []

    def _add(items: list[RawFinding]):
        for f in items:
            if f.url and f.url not in seen_urls:
                seen_urls.add(f.url)
                findings.append(f)

    # Source 1: Yahoo Finance
    _add(_search_yfinance_news(ticker))

    # Source 2: Google News RSS
    _add(_search_google_news_rss(f"{ticker} stock", ticker))
    _add(_search_google_news_rss(f"{company_name} earnings", ticker))

    log.info(f"  [{ticker}] found {len(findings)} news items")
    return findings


def search_all_stocks(stocks: list[dict],
                      max_workers: int = 5) -> dict[str, list[RawFinding]]:
    """Search news for all stocks in parallel. Returns {ticker: [findings]}."""
    results: dict[str, list[RawFinding]] = {}
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {
            pool.submit(search_stock_news, s["ticker"], s["name"]): s["ticker"]
            for s in stocks
        }
        for fut in as_completed(futures):
            ticker = futures[fut]
            try:
                results[ticker] = fut.result()
            except Exception as e:
                log.error(f"Search failed for {ticker}: {e}")
                results[ticker] = []
    return results
