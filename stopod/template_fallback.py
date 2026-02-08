"""Template-based fallback for when no LLM API key is available.

Generates structured output using rules and templates instead of LLM calls.
Quality is lower than LLM mode, but the pipeline still runs end-to-end.
"""

import hashlib
import logging
from datetime import datetime

from stopod.models import (
    PodcastState, HotspotCard, Evidence, CandidateSegment,
    ExplainerPack, Script, ScriptSegment, ShowNotes, ShowNoteEntry,
)

log = logging.getLogger(__name__)


def _make_id(prefix: str, text: str) -> str:
    return f"{prefix}_{hashlib.md5(text.encode()).hexdigest()[:6]}"


def synthesize_hotspots_template(state: PodcastState) -> None:
    """Rule-based hotspot synthesis from raw findings."""
    log.info("=== [Template] Synthesizing Hotspots ===")

    # Group findings by ticker
    by_ticker: dict[str, list] = {}
    for f in state.raw_findings:
        by_ticker.setdefault(f.ticker, []).append(f)

    hs_count = 0
    for cov in state.universe:
        ticker = cov.ticker
        findings = by_ticker.get(ticker, [])
        if not findings:
            continue

        # Create one hotspot per stock (simplified)
        top_findings = findings[:5]
        hs_id = _make_id("hs", f"{ticker}_{state.date}")

        evidence = []
        for i, f in enumerate(top_findings[:3]):
            ev_id = _make_id("ev", f.url or f.headline)
            evidence.append(Evidence(
                id=ev_id,
                hotspot_id=hs_id,
                source_url=f.url,
                published_at=f.published_at,
                source_type=f.source_type,
                key_excerpt=f.summary[:200],
                supports_aspect="headline",
            ))

        # Score based on coverage level
        imp = {"main_dish": 5, "side_dish": 4, "light_update": 2}.get(cov.coverage_level, 2)
        treatment = {
            "main_dish": "main_segment",
            "side_dish": "quick_mention",
        }.get(cov.coverage_level, "show_notes_only")

        state.hotspot_ledger.append(HotspotCard(
            id=hs_id,
            title=f"{cov.name}({ticker}) 今日动态",
            one_liner=top_findings[0].headline if top_findings else f"{ticker} 市场跟踪",
            related_tickers=[ticker],
            category="trading_anomaly" if abs(cov.market_data.change_pct) > 3 else "other",
            credibility_score=3,
            credibility_reason="基于多个新闻来源综合",
            importance_score=imp,
            novelty_score=3,
            deep_dive_flag=(cov.coverage_level == "main_dish" and hs_count == 0),
            deep_dive_questions=[f"{ticker} 近期走势的核心驱动因素是什么？"],
            evidence=evidence,
            unconfirmed_points=["具体影响幅度待确认"],
            suggested_treatment=treatment,
        ))
        hs_count += 1

    log.info(f"  Generated {len(state.hotspot_ledger)} hotspot cards (template mode)")


def build_theses_template(state: PodcastState) -> None:
    """Rule-based thesis generation."""
    log.info("=== [Template] Building Theses ===")

    active = [hs for hs in state.hotspot_ledger
              if hs.suggested_treatment in ("main_segment", "quick_mention")]

    for hs in active:
        ticker = hs.related_tickers[0] if hs.related_tickers else "?"
        cov = next((c for c in state.universe if c.ticker == ticker), None)
        md = cov.market_data if cov else None

        price_str = f"${md.price:.2f}" if md and md.price else "N/A"
        chg_str = f"{md.change_pct:+.2f}%" if md else "N/A"

        # Build thesis from headlines
        headlines = [ev.key_excerpt for ev in hs.evidence[:3]]
        headline_text = "；".join(h[:80] for h in headlines) if headlines else "无具体新闻"

        state.candidate_segments.append(CandidateSegment(
            hotspot_id=hs.id,
            ticker=ticker,
            main_thesis=(
                f"事实：{ticker} 今日收于 {price_str}，涨跌幅 {chg_str}。"
                f"主要新闻动态：{headline_text}。"
                f"分析：当前走势反映了市场对该公司近期消息的消化。"
            ),
            counter_thesis=(
                f"但需注意：单日价格波动不代表基本面变化；"
                f"新闻标题可能夸大实际影响；历史上类似走势后续表现差异很大。"
            ),
            evidence_refs=[ev.id for ev in hs.evidence],
            risks_uncertainties=[
                "当前市场情绪可能高估/低估实际影响",
                "后续数据可能与预期不符",
            ],
            narrative_approach="fact_first",
            watch_next=f"关注 {ticker} 下一个财报日期和行业事件",
        ))

    log.info(f"  Built {len(state.candidate_segments)} candidate segments (template)")


def build_explainers_template(state: PodcastState) -> None:
    """Rule-based explainer generation."""
    log.info("=== [Template] Building Explainers ===")

    deep = [hs for hs in state.hotspot_ledger if hs.deep_dive_flag]
    if not deep:
        mains = [hs for hs in state.hotspot_ledger if hs.suggested_treatment == "main_segment"]
        deep = mains[:1]

    for hs in deep[:1]:
        ticker = hs.related_tickers[0] if hs.related_tickers else "?"
        cov = next((c for c in state.universe if c.ticker == ticker), None)

        state.explainer_packs.append(ExplainerPack(
            hotspot_id=hs.id,
            title=f"深挖：{hs.title}",
            causal_chain=[
                f"第一步：{ticker} 近期新闻引发市场关注",
                f"第二步：投资者根据消息调整预期和仓位",
                f"第三步：成交量和价格反映预期变化",
                f"第四步：后续事件（财报/政策/产品）将验证或否定当前预期",
            ],
            common_misconception=f"很多人认为股价短期波动等于基本面变化",
            why_misconception_wrong="短期价格由情绪和资金流驱动，基本面变化需要更长时间验证",
            connection_to_stock=f"对于 {ticker}，当前最核心的变量是...(需LLM模式深入分析)",
            evidence_boundary="基于公开新闻报道，具体数据需查阅原始来源",
            script_draft="",
        ))

    log.info(f"  Built {len(state.explainer_packs)} explainer packs (template)")


def write_script_template(state: PodcastState) -> None:
    """Template-based script generation."""
    log.info("=== [Template] Writing Script ===")

    date_cn = state.date
    main_segs = [s for s in state.candidate_segments
                 if any(hs.suggested_treatment == "main_segment"
                        for hs in state.hotspot_ledger if hs.id == s.hotspot_id)]
    quick_segs = [s for s in state.candidate_segments if s not in main_segs]

    # Opening
    top = main_segs[0] if main_segs else (state.candidate_segments[0] if state.candidate_segments else None)
    if top:
        opening = (
            f"今天是 {date_cn}，美股市场又经历了不平静的一天。"
            f"今天我们重点关注 {top.ticker} 的最新动态 —— "
            f"{top.main_thesis[:100]}..."
            f"同时还会带你看另外几只散户热门股的表现。"
            f"废话不多说，我们直接进入今天的内容。"
        )
    else:
        opening = f"今天是 {date_cn}，欢迎收听今天的美股热点追踪。"

    # Main segments
    segments = []
    for seg in main_segs[:3]:
        cov = next((c for c in state.universe if c.ticker == seg.ticker), None)
        md = cov.market_data if cov else None
        price_str = f"${md.price:.2f}" if md and md.price else "N/A"
        chg_str = f"{md.change_pct:+.2f}%" if md else "N/A"

        # Find related hotspot for evidence
        hs = next((h for h in state.hotspot_ledger if h.id == seg.hotspot_id), None)

        text = f"先来看 {seg.ticker}。"
        text += f"今天收盘价 {price_str}，涨跌幅 {chg_str}。\n\n"
        text += f"{seg.main_thesis}\n\n"
        text += f"不过，也有另一种声音：{seg.counter_thesis}\n\n"
        if seg.risks_uncertainties:
            text += f"需要提醒的不确定性：{'；'.join(seg.risks_uncertainties)}。\n\n"
        text += f"接下来值得关注的是：{seg.watch_next}"

        segments.append(ScriptSegment(
            hotspot_id=seg.hotspot_id,
            tickers=[seg.ticker],
            text=text,
        ))

    # Deep dive
    deep_text = ""
    if state.explainer_packs:
        ep = state.explainer_packs[0]
        deep_text = f"好，我们来深入聊聊 {ep.title}。\n\n"
        for i, step in enumerate(ep.causal_chain, 1):
            deep_text += f"{step}\n"
        deep_text += f"\n这里有一个常见误解：{ep.common_misconception}。"
        deep_text += f"但实际上，{ep.why_misconception_wrong}。\n\n"
        deep_text += f"回到个股：{ep.connection_to_stock}\n"
        deep_text += f"边界声明：{ep.evidence_boundary}"

    # Quick mentions
    if quick_segs:
        quick_text = "\n\n快速扫描其他热门股：\n"
        for seg in quick_segs[:2]:
            cov = next((c for c in state.universe if c.ticker == seg.ticker), None)
            md = cov.market_data if cov else None
            chg = f"{md.change_pct:+.2f}%" if md else "N/A"
            quick_text += f"- {seg.ticker}：{chg}。{seg.main_thesis[:80]}\n"
        deep_text += quick_text

    # Closing
    closing = (
        f"好，以上就是今天的内容。"
        f"明天我们会继续跟踪这些股票的最新发展。"
        f"如果你觉得有帮助，欢迎订阅和分享。\n\n"
        f"【免责声明】本节目仅为信息与观点分享，不构成任何投资建议。"
        f"投资有风险，决策需谨慎。节目中涉及的个股分析基于公开信息，"
        f"不代表对任何股票的推荐或看空。所有观点均使用条件式表述，"
        f"实际情况可能与分析预期不同。"
    )

    # Assemble
    full_parts = [opening]
    for seg in segments:
        full_parts.append(seg.text)
    if deep_text:
        full_parts.append(deep_text)
    full_parts.append(closing)
    full_text = "\n\n".join(full_parts)

    word_count = len(full_text)
    est_minutes = round(word_count / 250, 1)

    state.script = Script(
        opening=opening,
        segments=segments,
        deep_dive=deep_text,
        closing=closing,
        full_text=full_text,
        word_count=word_count,
        estimated_duration_minutes=est_minutes,
    )
    state._episode_title = f"每日股讯 {state.date}"  # type: ignore[attr-defined]

    log.info(f"  Script: {word_count} chars, ~{est_minutes} min (template mode)")


def generate_show_notes_template(state: PodcastState) -> None:
    """Template-based show notes."""
    log.info("=== [Template] Generating Show Notes ===")

    if not state.script:
        return

    title = getattr(state, "_episode_title", f"每日股讯 {state.date}")
    segments = []

    for seg in state.candidate_segments:
        hs = next((h for h in state.hotspot_ledger if h.id == seg.hotspot_id), None)
        sources = []
        if hs:
            for ev in hs.evidence:
                if ev.source_url:
                    sources.append({"label": ev.key_excerpt[:60], "url": ev.source_url})

        segments.append(ShowNoteEntry(
            title=hs.title if hs else seg.ticker,
            tickers=[seg.ticker],
            key_points=[
                seg.main_thesis[:150],
                f"反方观点：{seg.counter_thesis[:100]}",
                f"关注点：{seg.watch_next[:100]}",
            ],
            sources=sources,
        ))

    state.show_notes = ShowNotes(
        date=state.date,
        episode_title=title,
        summary=f"{state.date} 美股散户热门股追踪，覆盖 {', '.join(s.ticker for s in state.candidate_segments[:4])} 等个股动态。",
        segments=segments,
        disclaimer=(
            "本节目仅为信息与观点分享，不构成任何投资建议。投资有风险，决策需谨慎。"
            "节目中涉及的个股分析基于公开信息，不代表对任何股票的推荐或看空。"
        ),
    )

    log.info(f"  Show notes: {len(segments)} segments (template mode)")
