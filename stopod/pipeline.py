"""Main pipeline orchestrator – runs all stages sequentially.

Supports two modes:
  - LLM mode (default): Uses Anthropic/OpenAI for intelligent processing
  - Template mode: Falls back to rule-based processing when no API key available
"""

import json
import logging
import time
from datetime import datetime
from pathlib import Path

from stopod.config import OUTPUT_DIR
from stopod.models import PodcastState
from stopod.llm import has_api_key
from stopod.story_cards import load_story_cards, save_story_cards
from stopod.models import StoryCard

from stopod.stage_a import build_universe

log = logging.getLogger(__name__)


def run_pipeline(dry_run: bool = False) -> PodcastState:
    """Execute the full podcast production pipeline.

    Args:
        dry_run: If True, only run data collection (no LLM/template processing).

    Returns final state.
    """
    t0 = time.time()
    state = PodcastState()

    use_llm = has_api_key() and not dry_run
    mode = "LLM" if use_llm else ("DRY-RUN" if dry_run else "TEMPLATE")

    log.info(f"{'='*60}")
    log.info(f"  Stock Podcast Pipeline — {state.date}")
    log.info(f"  Mode: {mode}")
    log.info(f"{'='*60}")

    # ── Stage A1: Universe + Search (always runs) ──────────────
    _step(t0, "A1", "Building Universe & Searching News")
    build_universe(state)

    if dry_run:
        _step(t0, "OUT", "Saving Outputs (dry-run)")
        _save_outputs(state)
        elapsed = time.time() - t0
        log.info(f"\n{'='*60}")
        log.info(f"  Dry run complete in {elapsed:.0f}s ({elapsed/60:.1f} min)")
        log.info(f"  Collected {len(state.raw_findings)} raw findings for "
                 f"{len(state.universe)} stocks")
        log.info(f"{'='*60}")
        return state

    if use_llm:
        return _run_llm_pipeline(state, t0)
    else:
        return _run_template_pipeline(state, t0)


def _run_llm_pipeline(state: PodcastState, t0: float) -> PodcastState:
    """Full LLM-powered pipeline."""
    from stopod.llm import LLMClient
    from stopod.stage_a import synthesize_hotspots
    from stopod.stage_b import filter_and_rank
    from stopod.stage_c import build_theses
    from stopod.stage_d import build_explainers
    from stopod.stage_e import write_script, edit_and_show_notes

    llm = LLMClient()

    _step(t0, "A2", "Synthesizing Hotspot Cards (LLM)")
    synthesize_hotspots(state, llm)

    _step(t0, "B", "Filtering & Ranking (LLM)")
    filter_and_rank(state, llm)

    _step(t0, "C", "Building Theses & Counter-arguments (LLM)")
    build_theses(state, llm)

    _step(t0, "D", "Deep-Dive Explainer (LLM)")
    build_explainers(state, llm)

    _step(t0, "E1", "Writing Script (LLM)")
    write_script(state, llm)

    _step(t0, "E2", "Editing & Show Notes (LLM)")
    edit_and_show_notes(state, llm)

    _step(t0, "OUT", "Saving Outputs")
    _save_outputs(state)
    _update_story_cards(state)

    elapsed = time.time() - t0
    log.info(f"\n{'='*60}")
    log.info(f"  Pipeline complete (LLM mode) in {elapsed:.0f}s ({elapsed/60:.1f} min)")
    log.info(f"{'='*60}")
    return state


def _run_template_pipeline(state: PodcastState, t0: float) -> PodcastState:
    """Template-based pipeline (no LLM API key required)."""
    from stopod.template_fallback import (
        synthesize_hotspots_template,
        build_theses_template,
        build_explainers_template,
        write_script_template,
        generate_show_notes_template,
    )

    log.info("  (No LLM API key detected — using template mode)")

    _step(t0, "A2", "Synthesizing Hotspot Cards (template)")
    synthesize_hotspots_template(state)

    # Stage B: skip complex dedup in template mode (already simple)

    _step(t0, "C", "Building Theses (template)")
    build_theses_template(state)

    _step(t0, "D", "Deep-Dive Explainer (template)")
    build_explainers_template(state)

    _step(t0, "E1", "Writing Script (template)")
    write_script_template(state)

    _step(t0, "E2", "Generating Show Notes (template)")
    generate_show_notes_template(state)

    _step(t0, "OUT", "Saving Outputs")
    _save_outputs(state)
    _update_story_cards(state)

    elapsed = time.time() - t0
    log.info(f"\n{'='*60}")
    log.info(f"  Pipeline complete (template mode) in {elapsed:.0f}s ({elapsed/60:.1f} min)")
    log.info(f"  NOTE: For higher quality, set ANTHROPIC_API_KEY or OPENAI_API_KEY")
    log.info(f"{'='*60}")
    return state


def _step(t0: float, code: str, desc: str) -> None:
    elapsed = time.time() - t0
    log.info(f"\n[{elapsed:6.1f}s] ── {code}: {desc} ──")


def _save_outputs(state: PodcastState) -> None:
    """Write script, show notes, and full state to output/."""
    today = state.date
    day_dir = OUTPUT_DIR / today
    day_dir.mkdir(parents=True, exist_ok=True)

    # Full state (for debugging / audit)
    state_file = day_dir / "state.json"
    state_file.write_text(
        json.dumps(state.model_dump(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    log.info(f"  Full state → {state_file}")

    # Script (plain text)
    if state.script:
        script_file = day_dir / "script.txt"
        script_file.write_text(state.script.full_text, encoding="utf-8")
        log.info(f"  Script ({state.script.word_count} chars, "
                 f"~{state.script.estimated_duration_minutes} min) → {script_file}")

    # Show notes (markdown)
    if state.show_notes:
        sn = state.show_notes
        md_lines = [
            f"# {sn.episode_title}",
            f"**日期**: {sn.date}",
            "",
            f"**摘要**: {sn.summary}",
            "",
            "---",
            "",
        ]
        for seg in sn.segments:
            tickers_str = ", ".join(seg.tickers)
            md_lines.append(f"## {seg.title} ({tickers_str})")
            md_lines.append("")
            for pt in seg.key_points:
                md_lines.append(f"- {pt}")
            md_lines.append("")
            if seg.sources:
                md_lines.append("**来源:**")
                for src in seg.sources:
                    label = src.get("label", "来源")
                    url = src.get("url", "")
                    md_lines.append(f"- [{label}]({url})")
                md_lines.append("")

        md_lines.extend([
            "---",
            "",
            f"**免责声明**: {sn.disclaimer}",
        ])

        notes_file = day_dir / "show_notes.md"
        notes_file.write_text("\n".join(md_lines), encoding="utf-8")
        log.info(f"  Show notes → {notes_file}")

    # Hotspot ledger (for reference)
    if state.hotspot_ledger:
        hl_file = day_dir / "hotspot_ledger.json"
        hl_file.write_text(
            json.dumps([hs.model_dump() for hs in state.hotspot_ledger],
                       ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        log.info(f"  Hotspot ledger ({len(state.hotspot_ledger)} cards) → {hl_file}")


def _update_story_cards(state: PodcastState) -> None:
    """Update persistent story cards based on today's coverage."""
    cards = load_story_cards()

    for seg in state.candidate_segments:
        ticker = seg.ticker
        if ticker not in cards:
            cards[ticker] = StoryCard(ticker=ticker)
        card = cards[ticker]
        card.current_narrative = seg.main_thesis[:200]
        card.market_debate = seg.counter_thesis[:200]
        card.last_covered = state.date
        card.last_said = seg.main_thesis[:100]
        card.next_verification = seg.watch_next[:200]

    save_story_cards(cards)
