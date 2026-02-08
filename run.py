#!/usr/bin/env python3
"""Stock Podcast Pipeline – CLI entry point.

Usage:
    # Full LLM-powered mode (best quality):
    ANTHROPIC_API_KEY=sk-ant-xxx python run.py

    # OpenAI alternative:
    OPENAI_API_KEY=sk-xxx python run.py

    # Template mode (no API key, lower quality):
    python run.py

    # Dry-run (data collection only, no processing):
    python run.py --dry-run

    # Custom model:
    ANTHROPIC_MODEL=claude-sonnet-4-20250514 python run.py

Environment variables:
    ANTHROPIC_API_KEY  - Enables Anthropic Claude mode (recommended)
    OPENAI_API_KEY     - Enables OpenAI mode (alternative)
    ANTHROPIC_MODEL    - Model name (default: claude-sonnet-4-20250514)
    OPENAI_MODEL       - Model name (default: gpt-4o)
    SCRIPT_LANGUAGE    - "zh" (default) or "en"
"""

import argparse
import logging
import sys

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)

# Suppress noisy loggers
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logging.getLogger("urllib3").setLevel(logging.WARNING)
logging.getLogger("yfinance").setLevel(logging.WARNING)
logging.getLogger("peewee").setLevel(logging.WARNING)

log = logging.getLogger("stopod")


def main():
    parser = argparse.ArgumentParser(description="Stock Podcast Pipeline")
    parser.add_argument("--dry-run", action="store_true",
                        help="Only collect data, skip LLM/template processing")
    args = parser.parse_args()

    log.info("Starting Stock Podcast Pipeline...")
    try:
        from stopod.pipeline import run_pipeline
        state = run_pipeline(dry_run=args.dry_run)

        # Print summary
        print("\n" + "=" * 60)
        print("  PIPELINE COMPLETE")
        print("=" * 60)
        if state.script:
            print(f"  Script: {state.script.word_count} chars, "
                  f"~{state.script.estimated_duration_minutes} min")
        if state.show_notes:
            print(f"  Episode: {state.show_notes.episode_title}")
            print(f"  Segments: {len(state.show_notes.segments)}")
        print(f"  Raw findings: {len(state.raw_findings)}")
        print(f"  Hotspots: {len(state.hotspot_ledger)}")
        print(f"  Output dir: output/{state.date}/")
        print("=" * 60)

        # Print the script
        if state.script:
            print("\n\n" + "=" * 60)
            print("  FULL SCRIPT")
            print("=" * 60 + "\n")
            print(state.script.full_text)

    except KeyboardInterrupt:
        log.info("Interrupted by user.")
        sys.exit(1)
    except Exception as e:
        log.exception(f"Pipeline failed: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
