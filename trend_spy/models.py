"""Pydantic models for the TikTok Trend Spy Engine.

Analysis is caption-only (no video download/vision). Fields like visual_format,
scene_count, editing_pace, frames_analyzed are kept for backward compatibility
with stored data but are no longer populated by the analyzer.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class TrendVideo(BaseModel):
    """A single trending TikTok video."""

    video_id: str
    url: str = ""
    author: str = ""
    author_followers: int = 0
    description: str = ""
    hashtags: list[str] = Field(default_factory=list)
    sound_name: str = ""
    sound_author: str = ""
    views: int = 0
    likes: int = 0
    shares: int = 0
    comments: int = 0
    created_at: str = ""
    scraped_at: str = ""
    duration_seconds: int = 0
    category: str = ""
    engagement_rate: float = 0.0
    oembed_html: str = ""


class VideoAnalysis(BaseModel):
    """Caption-based analysis of a viral TikTok post's marketing strategy."""

    video_id: str
    analyzed_at: str = ""
    frames_analyzed: int = 0
    hook_style: str = ""  # problem-agitate, did-you-know, pov, question, etc.
    hook_text: str = ""  # text visible in first 2 seconds
    visual_format: str = ""  # talking_head, green_screen, b_roll, slideshow, etc.
    text_overlays: list[str] = Field(default_factory=list)
    text_placement: str = ""  # center, top_third, bottom_third, mixed
    scene_count: int = 0
    editing_pace: str = ""  # fast (<1s/cut), medium, slow
    cta_style: str = ""  # follow_for_more, link_in_bio, comment, none
    cta_placement: str = ""  # end_card, text_overlay, verbal_implied, none
    color_palette: list[str] = Field(default_factory=list)
    aesthetic: str = ""  # clean_minimal, bold_colorful, dark_moody, etc.
    audio_type: str = ""  # voiceover, music_only, asmr_sfx, mix, silent
    overall_strategy: str = ""  # 1-2 sentence summary
    transcript: str = ""  # Whisper-transcribed voiceover/script
    transcript_summary: str = ""  # AI-condensed script takeaway
    confidence: float = 0.0


class CategorySnapshot(BaseModel):
    """All trends for a category on a given date."""

    category: str
    date: str  # YYYY-MM-DD
    scraped_at: str = ""
    videos: list[TrendVideo] = Field(default_factory=list)
    top_hashtags: list[dict] = Field(default_factory=list)
    top_sounds: list[dict] = Field(default_factory=list)


class TrendIndex(BaseModel):
    """Master index for quick dashboard lookups."""

    last_run: str = ""
    last_run_status: str = ""  # success, partial, failed, empty
    categories: list[str] = Field(default_factory=list)
    total_videos_tracked: int = 0
    total_analyzed: int = 0
    runs_today: int = 0
    daily_cost_usd: float = 0.0
    # Guardrails: track consecutive failures to detect broken backends
    consecutive_empty_runs: int = 0
    consecutive_errors: int = 0
    last_successful_run: str = ""
    last_error: str = ""
    backend_health: dict[str, str] = Field(default_factory=dict)  # {backend_name: "ok"|"failing"|"dead"}


class WeeklyPatterns(BaseModel):
    """AI-generated weekly pattern summary per category."""

    week: str  # 2026-W11
    category: str
    generated_at: str = ""
    top_hook_styles: list[dict] = Field(default_factory=list)
    top_visual_formats: list[dict] = Field(default_factory=list)
    top_cta_styles: list[dict] = Field(default_factory=list)
    trending_aesthetics: list[str] = Field(default_factory=list)
    summary: str = ""
    actionable_insights: list[str] = Field(default_factory=list)
