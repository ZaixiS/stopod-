"""Stage A: Universe Builder + News Hunters + Hotspot Synthesizer.

Responsibilities:
  1. Build today's coverage universe with coverage levels
  2. Search news in parallel across all stocks
  3. Synthesize raw findings into structured Hotspot Cards
"""

import logging
from datetime import datetime

from stopod.config import WATCHLIST, MAIN_DISH_COUNT, SIDE_DISH_COUNT
from stopod.models import (
    PodcastState, StockCoverage, RawFinding, HotspotCard, Evidence,
)
from stopod.search import search_all_stocks
from stopod.market_data import get_snapshots
from stopod.story_cards import load_story_cards
from stopod.llm import LLMClient

log = logging.getLogger(__name__)

# ── Universe Builder ───────────────────────────────────────────────

def build_universe(state: PodcastState) -> None:
    """Populate state.universe with today's stock coverage plan."""
    log.info("=== Stage A1: Building Universe ===")
    tickers = [s["ticker"] for s in WATCHLIST]

    # Fetch market data in parallel
    snapshots = get_snapshots(tickers)

    # Search news in parallel
    news_by_ticker = search_all_stocks(WATCHLIST)

    # Build coverage entries
    coverage_list: list[StockCoverage] = []
    for stock_def in WATCHLIST:
        t = stock_def["ticker"]
        snap = snapshots.get(t)
        findings = news_by_ticker.get(t, [])
        coverage_list.append(StockCoverage(
            ticker=t,
            name=stock_def["name"],
            sector=stock_def["sector"],
            market_data=snap,
            news_density=len(findings),
        ))
        # Collect raw findings
        state.raw_findings.extend(findings)

    # Rank: score = abs(change%) * 2 + news_density + volume_ratio
    for c in coverage_list:
        md = c.market_data
        vol_ratio = (md.volume / md.avg_volume) if md.avg_volume else 1.0
        c._score = abs(md.change_pct) * 2 + c.news_density * 0.5 + vol_ratio  # type: ignore[attr-defined]

    coverage_list.sort(key=lambda c: getattr(c, "_score", 0), reverse=True)

    # Assign coverage levels
    for i, c in enumerate(coverage_list):
        if i < MAIN_DISH_COUNT:
            c.coverage_level = "main_dish"
        elif i < MAIN_DISH_COUNT + SIDE_DISH_COUNT:
            c.coverage_level = "side_dish"
        else:
            c.coverage_level = "light_update"

    state.universe = coverage_list

    levels = {c.ticker: c.coverage_level for c in coverage_list}
    log.info(f"  Universe decided: {levels}")


# ── Hotspot Synthesizer ────────────────────────────────────────────

HOTSPOT_SYSTEM = """\
你是一位资深财经播客的选题编辑。你的任务是把一批原始新闻搜索结果，综合提炼为结构化的"热点卡片"（Hotspot Cards）。

规则：
1. 同一事件的多条报道合并为一张卡片。
2. 每张卡片必须有至少 2 条证据（带来源链接和关键句摘录）。
3. 可信度评分(1-5)：官方披露/一手采访=5, 主流媒体=4, 行业分析=3, 社交传闻=1-2。
4. 重要程度评分(1-5)：对公司基本面（收入/成本/增长/风险）可能影响程度。
5. 新颖度评分(1-5)：对听众的信息增量，1=人人皆知 5=很少人注意到。
6. 如果某个热点背后涉及复杂机制需要解释，标记 deep_dive_flag=true 并写出需要回答的问题。
7. suggested_treatment: main_segment(值得花3-4分钟讲) | quick_mention(30秒带过) | show_notes_only(只放文字)。
"""

HOTSPOT_USER_TEMPLATE = """\
今天日期：{date}

以下是今天覆盖的股票及其市场数据和搜索结果：

{stock_sections}

请根据以上所有原始发现，生成热点卡片列表。

输出 JSON 格式：
{{
  "hotspots": [
    {{
      "id": "hs_001",
      "title": "热点标题",
      "one_liner": "一句话概括",
      "related_tickers": ["NVDA"],
      "category": "earnings|regulatory|product|m_and_a|trading_anomaly|macro|other",
      "credibility_score": 4,
      "credibility_reason": "基于官方财报数据",
      "importance_score": 4,
      "novelty_score": 3,
      "deep_dive_flag": false,
      "deep_dive_questions": [],
      "evidence": [
        {{
          "id": "ev_001",
          "source_url": "https://...",
          "published_at": "2025-...",
          "source_type": "secondary",
          "key_excerpt": "关键句摘录...",
          "supports_aspect": "说明热点的哪个方面"
        }}
      ],
      "unconfirmed_points": ["待确认的点..."],
      "suggested_treatment": "main_segment"
    }}
  ]
}}
"""


def synthesize_hotspots(state: PodcastState, llm: LLMClient) -> None:
    """Use LLM to synthesize raw findings into structured Hotspot Cards."""
    log.info("=== Stage A2: Synthesizing Hotspots ===")

    # Build input sections
    sections = []
    for cov in state.universe:
        ticker_findings = [f for f in state.raw_findings if f.ticker == cov.ticker]
        md = cov.market_data
        section = f"## {cov.ticker} ({cov.name}) — {cov.sector}\n"
        section += f"价格: ${md.price:.2f} | 涨跌: {md.change_pct:+.2f}% | "
        section += f"成交量: {md.volume:,} (均量: {md.avg_volume:,}) | "
        section += f"市值: ${md.market_cap/1e9:.1f}B\n"
        section += f"覆盖级别: {cov.coverage_level}\n"
        section += f"新闻条数: {len(ticker_findings)}\n\n"
        for i, f in enumerate(ticker_findings[:10], 1):
            section += f"  [{i}] {f.headline}\n"
            section += f"      来源: {f.url}\n"
            section += f"      摘要: {f.summary[:300]}\n"
            if f.published_at:
                section += f"      时间: {f.published_at}\n"
            section += "\n"
        sections.append(section)

    user_prompt = HOTSPOT_USER_TEMPLATE.format(
        date=state.date,
        stock_sections="\n".join(sections),
    )

    result = llm.complete_json(HOTSPOT_SYSTEM, user_prompt, max_tokens=8000)

    # Parse hotspots
    hotspots_raw = result.get("hotspots", [])
    for hs in hotspots_raw:
        evidence_list = []
        for ev in hs.get("evidence", []):
            evidence_list.append(Evidence(
                id=ev.get("id", ""),
                hotspot_id=hs.get("id", ""),
                source_url=ev.get("source_url", ""),
                published_at=ev.get("published_at", ""),
                source_type=ev.get("source_type", "secondary"),
                key_excerpt=ev.get("key_excerpt", ""),
                supports_aspect=ev.get("supports_aspect", ""),
            ))
        state.hotspot_ledger.append(HotspotCard(
            id=hs.get("id", ""),
            title=hs.get("title", ""),
            one_liner=hs.get("one_liner", ""),
            related_tickers=hs.get("related_tickers", []),
            category=hs.get("category", "other"),
            credibility_score=hs.get("credibility_score", 3),
            credibility_reason=hs.get("credibility_reason", ""),
            importance_score=hs.get("importance_score", 3),
            novelty_score=hs.get("novelty_score", 3),
            deep_dive_flag=hs.get("deep_dive_flag", False),
            deep_dive_questions=hs.get("deep_dive_questions", []),
            evidence=evidence_list,
            unconfirmed_points=hs.get("unconfirmed_points", []),
            suggested_treatment=hs.get("suggested_treatment", "main_segment"),
        ))

    log.info(f"  Synthesized {len(state.hotspot_ledger)} hotspot cards")
