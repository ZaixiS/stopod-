"""Stage B: Deduplication, Clustering, and Credibility/Relevance Judging.

Merges duplicate hotspots, clusters related events, and makes
final selection of which hotspots make it into the episode.
"""

import logging
from stopod.models import PodcastState, HotspotCard
from stopod.llm import LLMClient

log = logging.getLogger(__name__)

JUDGE_SYSTEM = """\
你是播客节目的内容审核官。你要对一组已整理好的热点卡片做最终筛选，决定哪些进入今天的节目。

规则：
1. 合并重复：如果两张卡片讲的是同一件事（只是来源不同），合并为一张，保留所有证据。
2. 聚类：把同一家公司的多个相关热点归为一个"事件簇"。
3. 最终筛选标准：
   - 够新（不是上周的旧闻）
   - 够重要（importance_score >= 3）
   - 够有证据（credibility_score >= 2）
   - 对听众有增量（novelty_score >= 2）
4. 对于"热但证据薄"的热点（credibility < 3），可以保留但标注 suggested_treatment = "quick_mention"，节目里用"市场传闻/社交讨论"的口吻讲。
5. 选出 3-4 个 main_segment，1-2 个 quick_mention，其余放 show_notes_only。
6. 优先选有 deep_dive_flag 的作为 main_segment 之一。

输出原始的 hotspot 列表（更新后），不要改变已有字段，只更新 suggested_treatment 和去重后的证据。
"""

JUDGE_USER_TEMPLATE = """\
今天的热点卡片如下（JSON 数组）：

{hotspots_json}

请做去重、聚类、筛选，然后返回更新后的热点卡片列表：

{{
  "hotspots": [ ... ]
}}
"""


def filter_and_rank(state: PodcastState, llm: LLMClient) -> None:
    """Deduplicate, cluster, and judge hotspot cards."""
    log.info("=== Stage B: Dedup & Credibility Judging ===")

    if not state.hotspot_ledger:
        log.warning("  No hotspots to filter!")
        return

    import json
    hotspots_data = [hs.model_dump() for hs in state.hotspot_ledger]
    user_prompt = JUDGE_USER_TEMPLATE.format(
        hotspots_json=json.dumps(hotspots_data, ensure_ascii=False, indent=2)
    )

    result = llm.complete_json(JUDGE_SYSTEM, user_prompt, max_tokens=8000)

    # Replace hotspot ledger with filtered version
    from stopod.models import Evidence
    new_ledger: list[HotspotCard] = []
    for hs in result.get("hotspots", []):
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
        new_ledger.append(HotspotCard(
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

    state.hotspot_ledger = new_ledger

    treatments = {}
    for hs in new_ledger:
        treatments.setdefault(hs.suggested_treatment, []).append(hs.id)
    log.info(f"  After filtering: {len(new_ledger)} hotspots — {treatments}")
