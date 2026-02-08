"""Shared state data models – the 'public whiteboard' for all agents."""

from __future__ import annotations
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


# ── A. Universe ────────────────────────────────────────────────────

class MarketSnapshot(BaseModel):
    price: float = 0.0
    change_pct: float = 0.0
    volume: int = 0
    avg_volume: int = 0
    market_cap: float = 0.0
    day_high: float = 0.0
    day_low: float = 0.0
    prev_close: float = 0.0


class StockCoverage(BaseModel):
    ticker: str
    name: str
    sector: str
    coverage_level: str = "light_update"  # main_dish | side_dish | rotation | light_update
    market_data: MarketSnapshot = Field(default_factory=MarketSnapshot)
    news_density: int = 0  # number of news items found


# ── B. Raw Findings ────────────────────────────────────────────────

class RawFinding(BaseModel):
    source_channel: str          # "news_media", "official_filing", "social", "industry"
    ticker: str
    headline: str
    summary: str
    url: str
    published_at: str = ""
    source_type: str = "secondary"  # official | primary | secondary | social
    key_quotes: list[str] = Field(default_factory=list)


# ── C. Evidence ────────────────────────────────────────────────────

class Evidence(BaseModel):
    id: str
    hotspot_id: str
    source_url: str
    published_at: str = ""
    source_type: str = "secondary"
    key_excerpt: str
    supports_aspect: str


# ── D. Hotspot Card ────────────────────────────────────────────────

class HotspotCard(BaseModel):
    id: str
    title: str
    one_liner: str
    related_tickers: list[str]
    category: str  # earnings, regulatory, product, m_and_a, trading_anomaly, macro
    credibility_score: int = 3          # 1-5
    credibility_reason: str = ""
    importance_score: int = 3           # 1-5
    novelty_score: int = 3              # 1-5 ("有没有用")
    deep_dive_flag: bool = False
    deep_dive_questions: list[str] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)
    unconfirmed_points: list[str] = Field(default_factory=list)
    suggested_treatment: str = "main_segment"  # main_segment | quick_mention | show_notes_only


# ── E. Candidate Segment ──────────────────────────────────────────

class CandidateSegment(BaseModel):
    hotspot_id: str
    ticker: str
    main_thesis: str
    counter_thesis: str
    evidence_refs: list[str] = Field(default_factory=list)
    risks_uncertainties: list[str] = Field(default_factory=list)
    narrative_approach: str = ""  # fact_first | conflict_first
    watch_next: str = ""  # what to watch in next 1-2 weeks


# ── F. Explainer Pack ─────────────────────────────────────────────

class ExplainerPack(BaseModel):
    hotspot_id: str
    title: str
    causal_chain: list[str]         # 3-5 sequential steps
    common_misconception: str
    why_misconception_wrong: str
    connection_to_stock: str
    evidence_boundary: str          # what's proven vs. inferred
    script_draft: str = ""          # oral-ready explanation


# ── G. Script & Show Notes ─────────────────────────────────────────

class ScriptSegment(BaseModel):
    hotspot_id: str
    tickers: list[str]
    text: str


class Script(BaseModel):
    opening: str = ""
    segments: list[ScriptSegment] = Field(default_factory=list)
    deep_dive: str = ""
    closing: str = ""
    full_text: str = ""
    word_count: int = 0
    estimated_duration_minutes: float = 0.0


class ShowNoteEntry(BaseModel):
    title: str
    tickers: list[str]
    key_points: list[str]
    sources: list[dict] = Field(default_factory=list)


class ShowNotes(BaseModel):
    date: str
    episode_title: str
    summary: str
    segments: list[ShowNoteEntry] = Field(default_factory=list)
    disclaimer: str = ""


# ── H. Story Card (persistent per-stock tracking) ─────────────────

class StoryCard(BaseModel):
    ticker: str
    current_narrative: str = ""
    market_debate: str = ""
    next_key_date: str = ""
    last_covered: str = ""
    last_said: str = ""
    next_verification: str = ""


# ── Master State ───────────────────────────────────────────────────

class PodcastState(BaseModel):
    date: str = Field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d"))
    universe: list[StockCoverage] = Field(default_factory=list)
    raw_findings: list[RawFinding] = Field(default_factory=list)
    hotspot_ledger: list[HotspotCard] = Field(default_factory=list)
    candidate_segments: list[CandidateSegment] = Field(default_factory=list)
    explainer_packs: list[ExplainerPack] = Field(default_factory=list)
    script: Optional[Script] = None
    show_notes: Optional[ShowNotes] = None
