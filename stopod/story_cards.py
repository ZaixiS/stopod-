"""Persistent per-stock story cards for continuity across episodes."""

import json
import logging
from pathlib import Path

from stopod.config import DATA_DIR
from stopod.models import StoryCard

log = logging.getLogger(__name__)

STORY_CARDS_FILE = DATA_DIR / "story_cards.json"


def load_story_cards() -> dict[str, StoryCard]:
    """Load story cards from disk. Returns {ticker: StoryCard}."""
    if not STORY_CARDS_FILE.exists():
        return {}
    try:
        data = json.loads(STORY_CARDS_FILE.read_text(encoding="utf-8"))
        return {k: StoryCard(**v) for k, v in data.items()}
    except Exception as e:
        log.warning(f"Failed to load story cards: {e}")
        return {}


def save_story_cards(cards: dict[str, StoryCard]) -> None:
    """Persist story cards to disk."""
    data = {k: v.model_dump() for k, v in cards.items()}
    STORY_CARDS_FILE.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    log.info(f"Saved {len(cards)} story cards to {STORY_CARDS_FILE}")
