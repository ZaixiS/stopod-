"""Configuration: stock universe, LLM settings, output paths."""

import os
from pathlib import Path

# ── Paths ──────────────────────────────────────────────────────────
ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
OUTPUT_DIR = ROOT_DIR / "output"
DATA_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)

# ── LLM ────────────────────────────────────────────────────────────
LLM_PROVIDER = os.environ.get("LLM_PROVIDER", "anthropic")  # "anthropic" | "openai"
ANTHROPIC_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-4-20250514")
OPENAI_MODEL = os.environ.get("OPENAI_MODEL", "gpt-4o")

# ── Script language ────────────────────────────────────────────────
SCRIPT_LANGUAGE = os.environ.get("SCRIPT_LANGUAGE", "zh")  # "zh" | "en"

# ── Podcast parameters ─────────────────────────────────────────────
TARGET_DURATION_MINUTES = 15
MAIN_DISH_COUNT = 3        # topics to deep-cover
SIDE_DISH_COUNT = 2        # quick-mention topics
SEARCH_RESULTS_PER_STOCK = 8

# ── 10 retail-hot stocks watchlist ──────────────────────────────────
WATCHLIST = [
    {"ticker": "NVDA",  "name": "NVIDIA",              "sector": "Semiconductors/AI"},
    {"ticker": "TSLA",  "name": "Tesla",               "sector": "EV/Energy"},
    {"ticker": "AAPL",  "name": "Apple",               "sector": "Consumer Tech"},
    {"ticker": "AMZN",  "name": "Amazon",              "sector": "E-commerce/Cloud"},
    {"ticker": "META",  "name": "Meta Platforms",      "sector": "Social Media/AI"},
    {"ticker": "MSFT",  "name": "Microsoft",           "sector": "Enterprise/Cloud/AI"},
    {"ticker": "AMD",   "name": "AMD",                 "sector": "Semiconductors"},
    {"ticker": "PLTR",  "name": "Palantir",            "sector": "Data Analytics/AI"},
    {"ticker": "GOOGL", "name": "Alphabet",            "sector": "Search/Cloud/AI"},
    {"ticker": "SMCI",  "name": "Super Micro Computer","sector": "Server Hardware/AI"},
]
