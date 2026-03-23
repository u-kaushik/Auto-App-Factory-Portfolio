"""Bridge between trend intelligence and agent prompts.

Generates {trend_context} markdown for Echo's slideshow marketing strategy.
Translates real TikTok trend data into actionable hook, CTA, aesthetic, and
text overlay guidance for 6-slide TikTok carousels.
"""

from __future__ import annotations

import logging

from trend_spy.backends import CATEGORIES
from trend_spy.storage import load_latest_snapshot, load_video_analysis, load_weekly_patterns

logger = logging.getLogger(__name__)


def get_trend_context_for_echo(target_categories: list[str] | None = None) -> str:
    """Generate slideshow-focused trend context for Echo's marketing prompt.

    Covers: hook patterns (slide 1), CTA patterns (slide 6), aesthetic guidance
    (background image style), trending sounds, hashtags, and text overlay examples.

    Args:
        target_categories: Which categories to include. Defaults to all.

    Returns:
        Formatted markdown string suitable for template injection.
        Returns empty string if no trend data available.
    """
    categories = target_categories or CATEGORIES

    # Aggregate cross-category for overall directives
    all_hooks: dict[str, int] = {}
    all_ctas: dict[str, int] = {}
    all_aesthetics: dict[str, int] = {}
    all_hook_texts: list[str] = []
    all_text_overlays: list[str] = []
    cat_sections: list[str] = []

    for category in categories:
        snapshot = load_latest_snapshot(category)
        patterns = load_weekly_patterns(category)

        if not snapshot and not patterns:
            continue

        # Aggregate pattern stats
        if patterns:
            for h in patterns.top_hook_styles:
                all_hooks[h["style"]] = all_hooks.get(h["style"], 0) + h.get("pct", 0)
            for c in patterns.top_cta_styles:
                all_ctas[c["style"]] = all_ctas.get(c["style"], 0) + c.get("pct", 0)
            for a in patterns.trending_aesthetics:
                all_aesthetics[a] = all_aesthetics.get(a, 0) + 1

        # Collect real hook texts and overlay examples from analyzed videos
        if snapshot:
            for v in snapshot.videos[:5]:
                analysis = load_video_analysis(v.video_id)
                if not analysis:
                    continue
                if analysis.hook_text:
                    all_hook_texts.append(analysis.hook_text)
                if analysis.text_overlays:
                    all_text_overlays.extend(analysis.text_overlays[:3])

        # Per-category section
        name = category.replace("_", " ").title()
        lines: list[str] = [f"### {name}"]

        if patterns:
            if patterns.top_hook_styles:
                hooks = ", ".join(
                    f"{h['style']} ({h['pct']}%)" for h in patterns.top_hook_styles[:3]
                )
                lines.append(f"- **Text/caption hooks**: {hooks}")
            if patterns.top_cta_styles:
                ctas = ", ".join(
                    f"{c['style']} ({c['pct']}%)" for c in patterns.top_cta_styles[:3]
                )
                lines.append(f"- **Best CTAs**: {ctas}")
            if patterns.trending_aesthetics:
                lines.append(f"- **Trending aesthetic**: {', '.join(patterns.trending_aesthetics)}")
            if patterns.summary:
                lines.append(f"- **Insight**: {patterns.summary}")
            if patterns.actionable_insights:
                for insight in patterns.actionable_insights[:2]:
                    lines.append(f"  - {insight}")

        if snapshot:
            if snapshot.top_sounds:
                sounds = ", ".join(s["name"] for s in snapshot.top_sounds[:5])
                lines.append(f"- **Trending sounds**: {sounds}")
            if snapshot.top_hashtags:
                tags = ", ".join(f"#{h['tag']}" for h in snapshot.top_hashtags[:8])
                lines.append(f"- **Hot hashtags**: {tags}")

        if len(lines) > 1:
            cat_sections.append("\n".join(lines))

    if not cat_sections and not all_hooks:
        return ""

    # Build the unified slideshow-focused context
    output: list[str] = [
        "## TikTok Slideshow Trend Intelligence (last 7 days)\n",
        "Use this real data to write slideshow hooks, CTAs, and text overlays.",
        "Every post is a 6-slide TikTok carousel (1024x1536 portrait).\n",
    ]

    # Top-level slideshow directives from aggregated data
    if all_hooks:
        top_hook = max(all_hooks, key=all_hooks.get)
        output.append(f"**Slide 1 (Hook)**: Use **{top_hook.replace('_', ' ')}** pattern — "
                       "this is the top-performing scroll-stop style right now.")
    if all_ctas:
        top_cta = max(all_ctas, key=all_ctas.get)
        output.append(f"**Slide 6 (CTA)**: Use **{top_cta.replace('_', ' ')}** — "
                       "the most effective call-to-action pattern.")
    if all_aesthetics:
        top_aesthetic = max(all_aesthetics, key=all_aesthetics.get)
        output.append(f"**Background style**: **{top_aesthetic.replace('_', ' ')}** — "
                       "match this aesthetic for AI-generated slide backgrounds.")
    output.append("")

    # Real hook text examples for slide 1 inspiration
    if all_hook_texts:
        output.append("### Hook Examples (from viral posts)")
        output.append("Use these as inspiration for slide 1 headline text:")
        for ht in all_hook_texts[:6]:
            output.append(f'- "{ht}"')
        output.append("")

    # Real text overlay phrases for value slides 2-5
    if all_text_overlays:
        unique_overlays = list(dict.fromkeys(all_text_overlays))[:8]
        output.append("### Text Overlay Phrases (from viral posts)")
        output.append("Use these as inspiration for slides 2-5 text overlays:")
        for to in unique_overlays:
            output.append(f'- "{to}"')
        output.append("")

    # Per-category breakdowns
    output.extend(cat_sections)

    return "\n".join(output)
