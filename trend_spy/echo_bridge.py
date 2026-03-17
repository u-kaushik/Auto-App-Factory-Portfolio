"""Bridge between trend intelligence and agent prompts.

Generates {trend_context} markdown for Echo (marketing) and Grace (promo video).
"""

from __future__ import annotations

import logging

from trend_spy.backends import CATEGORIES
from trend_spy.storage import load_latest_snapshot, load_video_analysis, load_weekly_patterns

logger = logging.getLogger(__name__)


def get_trend_context_for_echo(target_categories: list[str] | None = None) -> str:
    """Generate a markdown summary of recent trends for Echo's prompt.

    Args:
        target_categories: Which categories to include. Defaults to all.

    Returns:
        Formatted markdown string suitable for template injection.
        Returns empty string if no trend data available.
    """
    categories = target_categories or CATEGORIES
    sections: list[str] = []

    for category in categories:
        snapshot = load_latest_snapshot(category)
        patterns = load_weekly_patterns(category)

        if not snapshot and not patterns:
            continue

        name = category.replace("_", " ").title()
        lines: list[str] = [f"### {name}"]

        # Pattern insights (most valuable for Echo)
        if patterns:
            if patterns.top_hook_styles:
                hooks = ", ".join(
                    f"{h['style']} ({h['pct']}%)" for h in patterns.top_hook_styles[:3]
                )
                lines.append(f"- **Winning hooks**: {hooks}")
            if patterns.top_visual_formats:
                formats = ", ".join(
                    f"{f['format']} ({f['pct']}%)" for f in patterns.top_visual_formats[:3]
                )
                lines.append(f"- **Top formats**: {formats}")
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

        # Trending sounds and hashtags from latest snapshot
        if snapshot:
            if snapshot.top_sounds:
                sounds = ", ".join(s["name"] for s in snapshot.top_sounds[:5])
                lines.append(f"- **Trending sounds**: {sounds}")
            if snapshot.top_hashtags:
                tags = ", ".join(f"#{h['tag']}" for h in snapshot.top_hashtags[:8])
                lines.append(f"- **Hot hashtags**: {tags}")

        if len(lines) > 1:  # has more than just the header
            sections.append("\n".join(lines))

    if not sections:
        return ""

    header = "## Current TikTok Trend Intelligence (last 7 days)\n"
    header += "Use this real data to inform your content strategy. "
    header += "Match winning hook patterns, formats, and aesthetics.\n"

    return header + "\n\n".join(sections)


def get_trend_context_for_grace(target_categories: list[str] | None = None) -> str:
    """Generate AI UGC video prompt directives from real TikTok trend data.

    Translates trend patterns into specific directives for AI video generation
    tools (Higgsfield, Veo, etc). Covers: avatar style, script structure,
    visual aesthetic, pacing, hook format, CTA placement.
    """
    categories = target_categories or CATEGORIES
    sections: list[str] = []

    # Aggregate cross-category stats for overall directives
    all_hooks: dict[str, int] = {}
    all_formats: dict[str, int] = {}
    all_aesthetics: dict[str, int] = {}
    all_paces: dict[str, int] = {}
    all_ctas: dict[str, int] = {}
    all_audio_types: dict[str, int] = {}
    top_scripts: list[str] = []
    top_hook_texts: list[str] = []

    for category in categories:
        snapshot = load_latest_snapshot(category)
        patterns = load_weekly_patterns(category)

        if patterns:
            for h in patterns.top_hook_styles:
                all_hooks[h["style"]] = all_hooks.get(h["style"], 0) + h.get("pct", 0)
            for f in patterns.top_visual_formats:
                all_formats[f["format"]] = all_formats.get(f["format"], 0) + f.get("pct", 0)
            for a in patterns.trending_aesthetics:
                all_aesthetics[a] = all_aesthetics.get(a, 0) + 1
            for c in patterns.top_cta_styles:
                all_ctas[c["style"]] = all_ctas.get(c["style"], 0) + c.get("pct", 0)

        if snapshot:
            for v in snapshot.videos[:5]:
                analysis = load_video_analysis(v.video_id)
                if not analysis:
                    continue
                if analysis.editing_pace:
                    all_paces[analysis.editing_pace] = all_paces.get(analysis.editing_pace, 0) + 1
                if analysis.audio_type:
                    all_audio_types[analysis.audio_type] = all_audio_types.get(analysis.audio_type, 0) + 1
                if analysis.hook_text:
                    top_hook_texts.append(analysis.hook_text)
                if analysis.transcript and len(analysis.transcript) > 50:
                    top_scripts.append(analysis.transcript[:200])

    if not all_hooks and not all_formats:
        return ""

    # Sort by frequency
    top_hook = max(all_hooks, key=all_hooks.get) if all_hooks else "problem-agitate"
    top_format = max(all_formats, key=all_formats.get) if all_formats else "talking_head"
    top_aesthetic = max(all_aesthetics, key=all_aesthetics.get) if all_aesthetics else "clean_minimal"
    top_pace = max(all_paces, key=all_paces.get) if all_paces else "medium"
    top_cta = max(all_ctas, key=all_ctas.get) if all_ctas else "follow_for_more"
    top_audio = max(all_audio_types, key=all_audio_types.get) if all_audio_types else "mix"

    # Build audio type breakdown for directive
    audio_breakdown = ""
    if all_audio_types:
        total_audio = sum(all_audio_types.values())
        audio_parts = [
            f"{k.replace('_', ' ')} ({round(v / total_audio * 100)}%)"
            for k, v in sorted(all_audio_types.items(), key=lambda x: -x[1])
        ]
        audio_breakdown = f" (breakdown: {', '.join(audio_parts)})"

    lines = [
        "## AI UGC Video Directives (from real TikTok trend data)\n",
        "These directives are derived from analysis of top-performing TikTok videos.",
        "Use them to shape your AI-generated UGC video prompts.\n",
        "### Video Structure",
        f"- **Hook style**: {top_hook.replace('_', ' ')} — open with this pattern in the first 2 seconds",
        f"- **Visual format**: {top_format.replace('_', ' ')} — this is what's performing best right now",
        f"- **Editing pace**: {top_pace} — match this rhythm for cuts and transitions",
        f"- **Audio type**: {top_audio.replace('_', ' ')} — dominant audio style{audio_breakdown}",
        f"- **CTA style**: {top_cta.replace('_', ' ')} — place at the end or as text overlay",
        "",
        "### Visual Style for AI Avatar",
        f"- **Aesthetic**: {top_aesthetic.replace('_', ' ')}",
        "- **Setting**: well-lit, clean background (home office, kitchen, or lifestyle setting depending on app category)",
        "- **Avatar**: friendly, relatable person in their 20s-30s, casual but put-together",
        "- **Framing**: upper body/face visible, slightly off-center, phone-camera angle (not studio)",
    ]

    # Add real hook text examples
    if top_hook_texts:
        lines.append("")
        lines.append("### Hook Text Examples (from viral videos)")
        lines.append("Use these as inspiration for the opening text overlay:")
        for ht in top_hook_texts[:5]:
            lines.append(f'- "{ht}"')

    # Add real script/voiceover examples
    if top_scripts:
        lines.append("")
        lines.append("### Voiceover Script Examples (from viral videos)")
        lines.append("Model your script structure on these proven voiceovers:")
        for i, script in enumerate(top_scripts[:3], 1):
            lines.append(f"**Example {i}:** \"{script}...\"")
            lines.append("")

    # Per-category specifics (brief)
    lines.append("### Category-Specific Formats")
    for category in categories:
        patterns = load_weekly_patterns(category)
        if not patterns or not patterns.top_visual_formats:
            continue
        name = category.replace("_", " ").title()
        fmt = patterns.top_visual_formats[0]["format"].replace("_", " ")
        hook = patterns.top_hook_styles[0]["style"].replace("_", " ") if patterns.top_hook_styles else "n/a"
        lines.append(f"- **{name}**: {fmt} format, {hook} hook")

    return "\n".join(lines)
