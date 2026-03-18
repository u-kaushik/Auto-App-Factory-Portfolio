"""Weekly pattern aggregation: count hook styles, CTAs, aesthetics → AI summary.

Focused on slideshow marketing: which hooks stop the scroll, which CTAs drive
action, which aesthetics work for backgrounds. No video format tracking.
"""

from __future__ import annotations

import logging
from collections import Counter
from datetime import date, timedelta

from config.settings import settings
from orchestrator.dispatcher import log_activity
from orchestrator.session import run_api_session
from trend_spy.models import VideoAnalysis, WeeklyPatterns
from trend_spy.storage import (
    load_category_snapshot,
    load_video_analysis,
    now_iso,
    save_weekly_patterns,
)

logger = logging.getLogger(__name__)


def _current_week() -> str:
    return date.today().strftime("%G-W%V")


async def generate_weekly_patterns(category: str) -> WeeklyPatterns | None:
    """Aggregate a week of caption analyses into actionable slideshow patterns."""
    today = date.today()
    analyses: list[VideoAnalysis] = []

    # Collect analyses from the past 7 days
    for days_ago in range(7):
        dt = (today - timedelta(days=days_ago)).isoformat()
        snapshot = load_category_snapshot(category, dt)
        if not snapshot:
            continue
        for video in snapshot.videos:
            analysis = load_video_analysis(video.video_id)
            if analysis:
                analyses.append(analysis)

    if len(analyses) < 3:
        logger.info(f"Not enough analyses for {category} ({len(analyses)}), skipping patterns")
        return None

    # Aggregate stats (slideshow-relevant only: hooks, CTAs, aesthetics)
    hook_counter = Counter(a.hook_style for a in analyses if a.hook_style)
    cta_counter = Counter(a.cta_style for a in analyses if a.cta_style)
    aesthetic_counter = Counter(a.aesthetic for a in analyses if a.aesthetic)

    total = len(analyses)

    def _to_pct_list(counter: Counter) -> list[dict]:
        return [
            {"style": k, "count": v, "pct": round(v / total * 100)}
            for k, v in counter.most_common(5)
        ]

    top_hooks = _to_pct_list(hook_counter)
    top_ctas = _to_pct_list(cta_counter)
    top_aesthetics = [k for k, _ in aesthetic_counter.most_common(3)]

    # Collect text overlay examples for slideshow inspiration
    overlay_examples = []
    for a in analyses:
        if a.text_overlays:
            overlay_examples.extend(a.text_overlays[:2])

    # Generate AI prose summary (slideshow-focused)
    stats_text = f"""Category: {category.replace('_', ' ').title()}
Posts analyzed: {total}
Top hook styles: {', '.join(f"{h['style']} ({h['pct']}%)" for h in top_hooks)}
Top CTA styles: {', '.join(f"{c['style']} ({c['pct']}%)" for c in top_ctas)}
Trending aesthetics: {', '.join(top_aesthetics)}
Text overlay examples: {', '.join(f'"{t}"' for t in overlay_examples[:6])}

Example winning strategies:
{chr(10).join(f"- {a.overall_strategy}" for a in analyses[:5] if a.overall_strategy)}"""

    try:
        summary = await run_api_session(
            prompt=f"""Based on this TikTok trend analysis data, write a concise 2-3 sentence summary of what's working in this category. Focus on insights useful for creating TikTok slideshow/carousel posts (6 portrait slides with text overlays). Then list 3 actionable insights for slideshow content.

{stats_text}

Return JSON:
{{"summary": "2-3 sentences", "actionable_insights": ["insight 1", "insight 2", "insight 3"]}}""",
            model=settings.trend_spy_vision_model,
            max_tokens=512,
        )

        import json
        text = summary.strip()
        start = text.find("{")
        end = text.rfind("}") + 1
        if start >= 0 and end > 0:
            parsed = json.loads(text[start:end])
        else:
            parsed = {"summary": "", "actionable_insights": []}
    except Exception as e:
        logger.warning(f"AI summary generation failed: {e}")
        parsed = {"summary": "", "actionable_insights": []}

    patterns = WeeklyPatterns(
        week=_current_week(),
        category=category,
        generated_at=now_iso(),
        top_hook_styles=top_hooks,
        top_visual_formats=[],  # no longer tracked — slideshow-only pipeline
        top_cta_styles=top_ctas,
        trending_aesthetics=top_aesthetics,
        summary=parsed.get("summary", ""),
        actionable_insights=parsed.get("actionable_insights", []),
    )
    save_weekly_patterns(patterns)
    logger.info(f"Generated weekly patterns for {category}: {patterns.week}")

    cat_name = category.replace("_", " ").title()
    top_hook = top_hooks[0]["style"].replace("_", " ") if top_hooks else "unknown"
    log_activity("system", "research", "info",
                 f"Sola identified {cat_name} patterns — top hook: {top_hook}, "
                 f"{total} captions analyzed")

    return patterns
