"""Lightweight trend analysis: extract hook patterns, CTAs, and aesthetics from captions.

Replaces the heavy video download → keyframe → vision pipeline with a text-based
analysis using Gemini Flash. For slideshow marketing, we only need:
- Hook style (what opens the scroll-stop)
- CTA style (what drives action)
- Text overlay patterns (what words work)
- Aesthetic signals (from description language)
- Trending audio context

We do NOT need: video download, ffmpeg, keyframes, scene counts, visual format
detection (talking_head vs green_screen is irrelevant for slideshows).
"""

from __future__ import annotations

import asyncio
import json
import logging

from config.settings import settings
from orchestrator.dispatcher import log_activity
from trend_spy.models import TrendVideo, VideoAnalysis
from trend_spy.storage import (
    list_analyzed_video_ids,
    load_video_analysis,
    now_iso,
    save_video_analysis,
)

logger = logging.getLogger(__name__)

CAPTION_ANALYSIS_PROMPT = """Analyze this viral TikTok post's marketing strategy from its caption and metadata.

Caption: "{description}"
Hashtags: {hashtags}
Sound: "{sound_name}" by {sound_author}
Views: {views:,} | Likes: {likes:,} | Comments: {comments:,} | Shares: {shares:,}
Engagement rate: {engagement_rate:.1f}%

This is a viral TikTok post. Analyze its marketing strategy and return a JSON object:
{{
    "hook_style": "problem-agitate | did-you-know | pov | question | shocking-stat | before-after | story-time | tutorial | list | reaction",
    "hook_text": "the hook text/opening line from the caption (first sentence or phrase that stops the scroll)",
    "text_overlays": ["key phrases from the caption that would work as slide text overlays"],
    "cta_style": "follow_for_more | link_in_bio | comment | save_this | none",
    "cta_placement": "end_card | text_overlay | verbal_implied | none",
    "aesthetic": "clean_minimal | bold_colorful | dark_moody | bright_lifestyle | raw_authentic | professional",
    "content_angle": "the specific angle or topic this post targets (1-2 words, e.g. 'pain point', 'how-to', 'social proof')",
    "overall_strategy": "1-2 sentence summary of why this post works and what makes it viral",
    "slideshow_potential": "high | medium | low — could this exact concept work as a 6-slide carousel?"
}}

Return ONLY the JSON object, no other text."""


async def _analyze_caption_gemini(
    prompt_text: str, video_id: str
) -> str | None:
    """Analyze caption with Gemini Flash (free tier)."""
    try:
        from google import genai as gai

        def _sync() -> str:
            client = gai.Client(api_key=settings.google_ai_api_key)
            response = client.models.generate_content(
                model=settings.gemini_model,
                contents=[{"parts": [{"text": prompt_text}]}],
            )
            return response.text or ""

        text = await asyncio.wait_for(asyncio.to_thread(_sync), timeout=30)
        if text:
            logger.info(f"Caption analysis done for {video_id}")
        return text
    except Exception as e:
        logger.warning(f"Gemini caption analysis failed for {video_id}: {e}")
        return None


async def _analyze_caption_anthropic(
    prompt_text: str, video_id: str
) -> str | None:
    """Analyze caption with Claude Haiku (paid fallback)."""
    try:
        import anthropic

        client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
        response = await asyncio.wait_for(
            client.messages.create(
                model=settings.trend_spy_vision_model,
                max_tokens=512,
                messages=[{"role": "user", "content": prompt_text}],
            ),
            timeout=30,
        )
        text = "\n".join(b.text for b in response.content if b.type == "text")
        if text:
            logger.info(f"Anthropic caption analysis done for {video_id}")
        return text
    except Exception as e:
        logger.warning(f"Anthropic caption analysis failed for {video_id}: {e}")
        return None


def _parse_analysis_json(text: str, video_id: str) -> dict | None:
    """Extract JSON from LLM response."""
    try:
        if "```json" in text:
            text = text.split("```json")[1].split("```")[0].strip()
        elif "```" in text:
            text = text.split("```")[1].split("```")[0].strip()

        start = text.find("{")
        end = text.rfind("}") + 1
        if start < 0 or end <= 0:
            logger.warning(f"No JSON in response for {video_id}")
            return None

        return json.loads(text[start:end])
    except json.JSONDecodeError as e:
        logger.warning(f"Failed to parse JSON for {video_id}: {e}")
        return None


async def analyze_video(video: TrendVideo) -> VideoAnalysis | None:
    """Analyze a trending video's marketing strategy from its caption + metadata.

    No video download, no ffmpeg, no vision API. Pure text analysis.
    """
    existing = load_video_analysis(video.video_id)
    if existing:
        return existing

    prompt_text = CAPTION_ANALYSIS_PROMPT.format(
        description=video.description[:1000],
        hashtags=", ".join(f"#{h}" for h in video.hashtags) or "none",
        sound_name=video.sound_name or "unknown",
        sound_author=video.sound_author or "unknown",
        views=video.views,
        likes=video.likes,
        comments=video.comments,
        shares=video.shares,
        engagement_rate=video.engagement_rate,
    )

    # Prefer Gemini Flash (free text API — no vision cost)
    text = None
    if settings.google_ai_api_key:
        text = await _analyze_caption_gemini(prompt_text, video.video_id)
    if not text and settings.anthropic_api_key:
        text = await _analyze_caption_anthropic(prompt_text, video.video_id)
    if not text:
        logger.warning("No API key available for caption analysis")
        return None

    data = _parse_analysis_json(text, video.video_id)
    if not data:
        return None

    analysis = VideoAnalysis(
        video_id=video.video_id,
        analyzed_at=now_iso(),
        frames_analyzed=0,  # no frames — caption-only analysis
        hook_style=data.get("hook_style", ""),
        hook_text=data.get("hook_text", ""),
        visual_format="slideshow_candidate" if data.get("slideshow_potential") == "high" else "",
        text_overlays=data.get("text_overlays", []),
        text_placement="",
        scene_count=0,
        editing_pace="",
        cta_style=data.get("cta_style", ""),
        cta_placement=data.get("cta_placement", ""),
        color_palette=[],
        aesthetic=data.get("aesthetic", ""),
        audio_type="",
        overall_strategy=data.get("overall_strategy", ""),
        transcript="",
        transcript_summary=data.get("content_angle", ""),
        confidence=0.7,
    )

    save_video_analysis(analysis)
    logger.info(
        f"Analyzed {video.video_id}: {analysis.hook_style} hook, "
        f"{analysis.cta_style} CTA, {analysis.aesthetic} aesthetic"
    )
    log_activity(
        "system", "research", "info",
        f"Sola analyzed trending caption — {analysis.hook_style} hook, "
        f"{analysis.aesthetic} aesthetic"
    )
    return analysis


async def analyze_batch(videos: list[TrendVideo]) -> int:
    """Analyze a batch of videos' captions. Returns count of successful analyses."""
    already_analyzed = list_analyzed_video_ids()
    to_analyze = [v for v in videos if v.video_id not in already_analyzed]

    if not to_analyze:
        logger.info("No new videos to analyze")
        return 0

    count = 0
    for video in to_analyze:
        result = await analyze_video(video)
        if result:
            count += 1
        await asyncio.sleep(1)  # pace API calls

    logger.info(f"Analyzed {count}/{len(to_analyze)} captions")
    if count:
        log_activity(
            "system", "research", "info",
            f"Sola finished caption analysis — {count}/{len(to_analyze)} posts analyzed"
        )
    return count
