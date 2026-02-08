"""Stage D: Deep-Dive Explainer.

Picks 1-2 hotspots flagged for deep dive and produces an Explainer Pack:
  - Causal chain (3-5 steps)
  - Common misconception + why it's wrong
  - Connection back to the stock
  - Evidence boundaries
"""

import json
import logging
from stopod.models import PodcastState, ExplainerPack
from stopod.llm import LLMClient

log = logging.getLogger(__name__)

EXPLAINER_SYSTEM = """\
你是播客的"深度解释员"。你的任务是把一个复杂的财经/技术话题拆解成听众能跟上的口播解释段。

要求：
1. 核心概念链：把复杂问题拆成 3-5 个连续的因果步骤，每步一句话，听众能连贯理解。
2. 一条最常见的误解 + 为什么错：这让节目更有趣，也显得不是复读。
3. 这段解释怎么服务到个股：明确连接点，防止深挖变成泛科普。
4. 引用与边界：哪些结论是证据支持的，哪些只是合理推断；不确定性是什么。
5. 口播草稿：用中文写，风格亲切但专业，能直接念出来。控制在 400-600 字。

风格：
- 短句为主，长句拆开
- 用类比和比喻帮助理解
- 不怕说"我不确定"或"目前还没有定论"
"""

EXPLAINER_USER_TEMPLATE = """\
以下热点被标记为需要深挖解释：

{hotspot_json}

它的深挖问题清单：
{questions}

请生成一个解释包：

{{
  "hotspot_id": "hs_xxx",
  "title": "解释段标题",
  "causal_chain": ["步骤1", "步骤2", "步骤3", "步骤4"],
  "common_misconception": "最常见的误解是什么",
  "why_misconception_wrong": "为什么这个误解是错的",
  "connection_to_stock": "这个解释如何关联到个股",
  "evidence_boundary": "哪些有证据支持，哪些只是推断",
  "script_draft": "可口播的中文解释段（400-600字）"
}}
"""


def build_explainers(state: PodcastState, llm: LLMClient) -> None:
    """Generate deep-dive explainer packs for flagged hotspots."""
    log.info("=== Stage D: Deep-Dive Explainer ===")

    deep_dive_hotspots = [hs for hs in state.hotspot_ledger if hs.deep_dive_flag]

    if not deep_dive_hotspots:
        # Pick the highest-importance main_segment as fallback
        mains = [hs for hs in state.hotspot_ledger
                 if hs.suggested_treatment == "main_segment"]
        if mains:
            deep_dive_hotspots = [max(mains, key=lambda h: h.importance_score)]
            log.info("  No explicit deep-dive flag; using highest-importance main topic")
        else:
            log.warning("  No hotspots available for deep dive!")
            return

    # Process up to 2 deep-dive topics
    for hs in deep_dive_hotspots[:2]:
        user_prompt = EXPLAINER_USER_TEMPLATE.format(
            hotspot_json=json.dumps(hs.model_dump(), ensure_ascii=False, indent=2),
            questions="\n".join(f"- {q}" for q in hs.deep_dive_questions) or "（无具体问题，请自行判断最值得解释的角度）",
        )

        result = llm.complete_json(EXPLAINER_SYSTEM, user_prompt, max_tokens=4000)

        state.explainer_packs.append(ExplainerPack(
            hotspot_id=result.get("hotspot_id", hs.id),
            title=result.get("title", hs.title),
            causal_chain=result.get("causal_chain", []),
            common_misconception=result.get("common_misconception", ""),
            why_misconception_wrong=result.get("why_misconception_wrong", ""),
            connection_to_stock=result.get("connection_to_stock", ""),
            evidence_boundary=result.get("evidence_boundary", ""),
            script_draft=result.get("script_draft", ""),
        ))

    log.info(f"  Built {len(state.explainer_packs)} explainer packs")
