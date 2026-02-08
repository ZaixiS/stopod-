"""Stage C: Thesis Builder + Skeptic/Red Team.

For each main/side hotspot, generate:
  - A testable thesis (what happened, why it matters, possible impact)
  - A counter-thesis / skeptic challenge
  - Risk & uncertainty notes
  - "What to watch next" hook for listeners
"""

import json
import logging
from stopod.models import PodcastState, CandidateSegment
from stopod.llm import LLMClient

log = logging.getLogger(__name__)

THESIS_SYSTEM = """\
你同时扮演两个角色：

【观点工程师】负责为播客热点生成可检验的观点草案：
- 先把事实说清楚
- 再解释"为什么重要"
- 给出两种可能的解释路径（避免单线叙事）
- 给听众一个"接下来 1-2 周最该盯什么指标/事件"的追剧点

【反方质疑员】专门挑毛病：
- 这是不是在复读市场共识？如果是，你必须说出来。
- 证据是否薄弱？有没有"看起来有道理但其实经不起推敲"的地方？
- 有没有历史上类似事件但结果不同的反例？
- 哪些句子太确定了、必须改成更谨慎的表达？

硬约束：
- 用概率/条件句（"如果...则可能..."、"目前证据指向...但也不排除..."）
- 不给买卖建议
- 每个判断都要能追溯到证据
"""

THESIS_USER_TEMPLATE = """\
以下是需要生成观点+反驳的热点卡片：

{hotspots_json}

对每个热点生成一个 CandidateSegment：

{{
  "segments": [
    {{
      "hotspot_id": "hs_001",
      "ticker": "NVDA",
      "main_thesis": "核心观点：事实是什么 + 为什么重要 + 可能的影响路径",
      "counter_thesis": "反方质疑：共识陷阱/证据漏洞/历史反例",
      "evidence_refs": ["ev_001", "ev_002"],
      "risks_uncertainties": ["不确定性1", "不确定性2"],
      "narrative_approach": "fact_first 或 conflict_first",
      "watch_next": "接下来1-2周盯什么"
    }}
  ]
}}
"""


def build_theses(state: PodcastState, llm: LLMClient) -> None:
    """Generate thesis + counter-thesis for main and side hotspots."""
    log.info("=== Stage C: Thesis Builder + Skeptic ===")

    # Only process main_segment and quick_mention hotspots
    active = [hs for hs in state.hotspot_ledger
              if hs.suggested_treatment in ("main_segment", "quick_mention")]

    if not active:
        log.warning("  No active hotspots for thesis building!")
        return

    hotspots_data = [hs.model_dump() for hs in active]
    user_prompt = THESIS_USER_TEMPLATE.format(
        hotspots_json=json.dumps(hotspots_data, ensure_ascii=False, indent=2)
    )

    result = llm.complete_json(THESIS_SYSTEM, user_prompt, max_tokens=6000)

    for seg in result.get("segments", []):
        state.candidate_segments.append(CandidateSegment(
            hotspot_id=seg.get("hotspot_id", ""),
            ticker=seg.get("ticker", ""),
            main_thesis=seg.get("main_thesis", ""),
            counter_thesis=seg.get("counter_thesis", ""),
            evidence_refs=seg.get("evidence_refs", []),
            risks_uncertainties=seg.get("risks_uncertainties", []),
            narrative_approach=seg.get("narrative_approach", "fact_first"),
            watch_next=seg.get("watch_next", ""),
        ))

    log.info(f"  Built {len(state.candidate_segments)} candidate segments")
