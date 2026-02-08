"""Stage E: Showrunner + Scriptwriter + Editor/Fact-check.

Combines all prepared materials into the final podcast script and show notes.
"""

import json
import logging
from stopod.models import (
    PodcastState, Script, ScriptSegment, ShowNotes, ShowNoteEntry,
)
from stopod.llm import LLMClient

log = logging.getLogger(__name__)

# ── Showrunner + Scriptwriter ──────────────────────────────────────

SCRIPT_SYSTEM = """\
你是一位顶级中文财经播客的编导兼写手。你要把准备好的素材写成一期完整的播客脚本。

节目结构（约 15 分钟，~2200 字中文口播稿）：
1. 开场（~150字，30秒）：用一个抓人的 hook 点出今天最重要的一件事，然后预告本期内容。
2. 主菜段落 × 2-3（每段 ~450字，3-4分钟）：
   - 先说"发生了什么"（事实）
   - 再说"为什么重要"（分析）
   - 然后说"但是..."（反方/质疑/不确定性）
   - 最后给一个"接下来盯什么"（追剧点）
3. 深挖解释段（~500字，3-4分钟）：穿插在主菜之间或之后，用通俗语言讲清复杂概念。
4. 快讯扫描（~200字，1分钟）：快速带过 1-2 个次要热点。
5. 收尾（~150字，1分钟）："明天要看什么" + 引导关注/订阅 + 免责声明。

风格要求：
- 中文口语化，短句为主，有节奏感（交替用陈述句、反问句、条件句）
- 有转场（"好，接下来看..."、"说到这里你可能会问..."、"但等一下..."）
- 不用"大家好"开头，直接进内容
- 每个关键判断旁边用括号标注证据来源编号，方便后续映射到 show notes
- 概率/条件句式，绝不给买卖建议
- 合规免责声明放在结尾

重要：
- 脚本中引用的每个数据点/事实都要标注 [来源编号]，编号对应 show notes 的 sources
- 不确定的事情要明说"目前还不确定"、"证据尚不充分"
"""

SCRIPT_USER_TEMPLATE = """\
今天日期：{date}

## 今日覆盖股票行情概览
{market_overview}

## 候选段落（已含正反观点）
{segments_json}

## 深挖解释包
{explainer_json}

## 热点快讯（quick_mention）
{quick_mentions}

请写出完整的播客脚本。

输出 JSON 格式：
{{
  "opening": "开场白文字...",
  "segments": [
    {{
      "hotspot_id": "hs_xxx",
      "tickers": ["NVDA"],
      "text": "这一段的口播文字..."
    }}
  ],
  "deep_dive": "深挖段口播文字...",
  "closing": "收尾文字（含明天看什么+免责声明）...",
  "episode_title": "本期标题（15字以内）"
}}
"""


def write_script(state: PodcastState, llm: LLMClient) -> None:
    """Generate the final podcast script."""
    log.info("=== Stage E1: Scriptwriting ===")

    # Build market overview
    overview_lines = []
    for cov in state.universe:
        md = cov.market_data
        overview_lines.append(
            f"- {cov.ticker}({cov.name}): ${md.price:.2f} ({md.change_pct:+.2f}%) "
            f"Vol:{md.volume:,} [{cov.coverage_level}]"
        )

    # Candidate segments
    main_segments = [s.model_dump() for s in state.candidate_segments]

    # Explainer packs
    explainer_data = [e.model_dump() for e in state.explainer_packs]

    # Quick mentions
    quick_hs = [hs for hs in state.hotspot_ledger
                if hs.suggested_treatment == "quick_mention"]
    quick_lines = []
    for hs in quick_hs:
        quick_lines.append(f"- [{hs.id}] {hs.title}: {hs.one_liner}")

    user_prompt = SCRIPT_USER_TEMPLATE.format(
        date=state.date,
        market_overview="\n".join(overview_lines),
        segments_json=json.dumps(main_segments, ensure_ascii=False, indent=2),
        explainer_json=json.dumps(explainer_data, ensure_ascii=False, indent=2),
        quick_mentions="\n".join(quick_lines) or "（今天没有快讯级别的热点）",
    )

    result = llm.complete_json(SCRIPT_SYSTEM, user_prompt, max_tokens=8000)

    # Build script
    segments = []
    for seg in result.get("segments", []):
        segments.append(ScriptSegment(
            hotspot_id=seg.get("hotspot_id", ""),
            tickers=seg.get("tickers", []),
            text=seg.get("text", ""),
        ))

    full_parts = [result.get("opening", "")]
    for seg in segments:
        full_parts.append(seg.text)
    full_parts.append(result.get("deep_dive", ""))
    full_parts.append(result.get("closing", ""))
    full_text = "\n\n".join(p for p in full_parts if p)

    word_count = len(full_text)
    # Chinese: ~250 chars/min for oral delivery
    est_minutes = round(word_count / 250, 1)

    state.script = Script(
        opening=result.get("opening", ""),
        segments=segments,
        deep_dive=result.get("deep_dive", ""),
        closing=result.get("closing", ""),
        full_text=full_text,
        word_count=word_count,
        estimated_duration_minutes=est_minutes,
    )

    # Store episode title for show notes
    state._episode_title = result.get("episode_title", f"每日股讯 {state.date}")  # type: ignore[attr-defined]

    log.info(f"  Script: {word_count} chars, ~{est_minutes} min")


# ── Editor & Show Notes ────────────────────────────────────────────

EDITOR_SYSTEM = """\
你是播客的编辑和事实核对员。你的任务是：
1. 检查脚本中的数字、时间、因果关系是否准确（对照提供的证据）。
2. 把脚本中的 [来源编号] 标注对应到具体的来源链接。
3. 生成 show notes：每个段落的要点摘要 + 来源链接。
4. 添加统一的免责声明。

如果发现脚本中有明显事实错误或过于确定的措辞，在 corrections 字段中指出。
"""

EDITOR_USER_TEMPLATE = """\
## 脚本全文
{script_text}

## 所有热点卡片及其证据
{hotspots_json}

请生成 show notes 和修正建议：

{{
  "show_notes": {{
    "date": "{date}",
    "episode_title": "{title}",
    "summary": "本期摘要（2-3句话）",
    "segments": [
      {{
        "title": "段落标题",
        "tickers": ["NVDA"],
        "key_points": ["要点1", "要点2"],
        "sources": [
          {{"label": "来源说明", "url": "https://..."}}
        ]
      }}
    ],
    "disclaimer": "免责声明文字"
  }},
  "corrections": ["修正建议1（如有）"],
  "revised_script": "修正后的完整脚本（如果有修正的话；如果没有就返回原文）"
}}
"""


def edit_and_show_notes(state: PodcastState, llm: LLMClient) -> None:
    """Editor pass: fact-check, generate show notes, apply corrections."""
    log.info("=== Stage E2: Editing & Show Notes ===")

    if not state.script:
        log.warning("  No script to edit!")
        return

    hotspots_data = [hs.model_dump() for hs in state.hotspot_ledger]
    title = getattr(state, "_episode_title", f"每日股讯 {state.date}")

    user_prompt = EDITOR_USER_TEMPLATE.format(
        script_text=state.script.full_text,
        hotspots_json=json.dumps(hotspots_data, ensure_ascii=False, indent=2),
        date=state.date,
        title=title,
    )

    result = llm.complete_json(EDITOR_SYSTEM, user_prompt, max_tokens=8000)

    # Apply corrections to script if any
    revised = result.get("revised_script", "")
    if revised and revised != state.script.full_text:
        state.script.full_text = revised
        state.script.word_count = len(revised)
        state.script.estimated_duration_minutes = round(len(revised) / 250, 1)
        log.info("  Applied script corrections")

    corrections = result.get("corrections", [])
    if corrections:
        log.info(f"  Editor notes: {corrections}")

    # Build show notes
    sn_data = result.get("show_notes", {})
    segments = []
    for seg in sn_data.get("segments", []):
        segments.append(ShowNoteEntry(
            title=seg.get("title", ""),
            tickers=seg.get("tickers", []),
            key_points=seg.get("key_points", []),
            sources=seg.get("sources", []),
        ))

    state.show_notes = ShowNotes(
        date=sn_data.get("date", state.date),
        episode_title=sn_data.get("episode_title", title),
        summary=sn_data.get("summary", ""),
        segments=segments,
        disclaimer=sn_data.get("disclaimer",
            "本节目仅为信息与观点分享，不构成任何投资建议。投资有风险，决策需谨慎。"
            "节目中涉及的个股分析基于公开信息，不代表对任何股票的推荐或看空。"
        ),
    )

    log.info(f"  Show notes: {len(segments)} segments, title: '{state.show_notes.episode_title}'")
