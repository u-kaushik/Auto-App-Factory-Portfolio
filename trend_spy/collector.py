"""Main collection orchestrator: scrape → dedupe → oEmbed → store → analyze."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import date

import httpx

from config.settings import settings
from orchestrator.dispatcher import log_activity
from trend_spy.backends import CATEGORIES, get_all_healthy_backends, get_working_backend
from trend_spy.models import CategorySnapshot, TrendVideo
from trend_spy.storage import (
    list_analyzed_video_ids,
    load_index,
    now_iso,
    save_category_snapshot,
    save_index,
)

logger = logging.getLogger(__name__)

# Map App Store categories → TrendSpy scraping categories
APP_STORE_TO_TREND = {
    "Productivity": ["productivity", "tech_apps"],
    "Business": ["productivity", "personal_finance"],
    "Finance": ["personal_finance"],
    "Health & Fitness": ["health_fitness"],
    "Education": ["productivity", "tech_apps"],
    "Lifestyle": ["home_lifestyle"],
    "Utilities": ["tech_apps"],
    "Entertainment": ["home_lifestyle"],
    "Social Networking": ["home_lifestyle", "tech_apps"],
    "Food & Drink": ["food_cooking"],
    "Shopping": ["home_lifestyle", "personal_finance"],
    "Travel": ["home_lifestyle"],
    "Medical": ["health_fitness"],
    "Weather": ["tech_apps"],
    "Navigation": ["tech_apps"],
    "Reference": ["productivity", "tech_apps"],
    "Sports": ["health_fitness"],
    "Gardening": ["gardening"],
}


def _get_relevant_categories() -> list[str]:
    """Get TrendSpy categories based on active projects' app_store_category.

    Falls back to CATEGORIES (all) if no active projects have one_pagers,
    or to ["productivity", "tech_apps"] as a default.
    """
    try:
        from orchestrator.project_manager import load_all_projects
        cats: set[str] = set()
        for p in load_all_projects():
            if p.status != "active":
                continue
            one_pager_path = settings.outputs_dir / p.id / "one_pager.json"
            if one_pager_path.exists():
                try:
                    with open(one_pager_path) as f:
                        data = json.load(f)
                    app_cat = data.get("app_store_category", "")
                    if app_cat:
                        cats.update(APP_STORE_TO_TREND.get(app_cat, ["productivity", "tech_apps"]))
                except (json.JSONDecodeError, IOError):
                    continue
        if cats:
            return list(cats)
    except Exception as e:
        logger.warning("Failed to load project categories: %s", e)

    return ["productivity", "tech_apps"]

# --- Engagement quality filters ---
# Relaxed thresholds: we're training AI agents and need breadth.
# Still filter out obviously paid/boosted content, but capture the full
# range of organic viral content (not just the top performers).
MIN_VIEWS = 5_000           # lower floor — catch emerging viral content
MIN_LIKES = 200             # moderate traction (not just noise)
MIN_COMMENTS = 5            # light engagement signal
MIN_ENGAGEMENT_RATE = 0.02  # 2% floor (wider net for agent training data)
MAX_ENGAGEMENT_RATE = 0.65  # slightly more permissive ceiling
# Views:likes ratio — organic TikTok is roughly 5:1 to 30:1.
# Boosted content has 50:1+ (tons of views, barely any likes).
MAX_VIEWS_PER_LIKE = 60     # more permissive — some niches have lower like rates
MIN_VIEWS_PER_LIKE = 1.5    # slightly looser — catches some authentic high-engagement


def _passes_quality_filter(v: TrendVideo) -> bool:
    """Return True if the video looks like genuinely organic viral content."""
    if v.views < MIN_VIEWS or v.likes < MIN_LIKES:
        return False
    # Only check comments if the data source provided them
    if v.comments > 0 and v.comments < MIN_COMMENTS:
        return False

    # Engagement rate: use likes alone if comments/shares not available
    eng = (v.likes + v.comments + v.shares) / max(v.views, 1)
    if eng < MIN_ENGAGEMENT_RATE or eng > MAX_ENGAGEMENT_RATE:
        return False

    # Views-to-likes ratio check (catches paid/boosted content)
    vl_ratio = v.views / max(v.likes, 1)
    if vl_ratio > MAX_VIEWS_PER_LIKE or vl_ratio < MIN_VIEWS_PER_LIKE:
        return False

    return True


async def _fetch_oembed(url: str, client: httpx.AsyncClient) -> str:
    """Fetch TikTok oEmbed HTML for legal embedding in dashboard."""
    if not url:
        return ""
    try:
        resp = await client.get(
            "https://www.tiktok.com/oembed",
            params={"url": url},
            timeout=10,
        )
        if resp.status_code == 200:
            return resp.json().get("html", "")
    except Exception:
        pass
    return ""


async def _enrich_with_oembed(videos: list[TrendVideo]) -> list[TrendVideo]:
    """Batch-fetch oEmbed HTML for all videos."""
    async with httpx.AsyncClient() as client:
        for video in videos:
            video.oembed_html = await _fetch_oembed(video.url, client)
            await asyncio.sleep(0.5)  # gentle rate limit
    return videos


async def collect_trends() -> dict:
    """Main entry point: scrape all categories and store results.

    Called by the scheduler every N hours. Returns summary for logging.
    """
    if not settings.trend_spy_enabled:
        return {"status": "disabled"}

    backends = await get_all_healthy_backends()
    if not backends:
        logger.error("No healthy backends available")
        return {"status": "no_backends"}
    backend = backends[0]
    today = date.today().isoformat()
    limit = settings.trend_spy_videos_per_category

    # Narrow to categories relevant to active projects
    categories = _get_relevant_categories()
    logger.info("TrendSpy targeting categories: %s", categories)

    log_activity("system", "research", "info",
                 f"Sola starting TikTok trend scan across {len(categories)} categories via {backend.name}")

    summary = {
        "backend": backend.name,
        "categories_scraped": 0,
        "new_videos": 0,
        "filtered_out": 0,
        "errors": 0,
        "backend_health": {},  # track per-backend success/fail counts
    }
    # Track per-backend results for health monitoring
    backend_successes: dict[str, int] = {b.name: 0 for b in backends}
    backend_failures: dict[str, int] = {b.name: 0 for b in backends}

    new_videos_for_analysis: list[TrendVideo] = []

    for category in categories:
        try:
            # Try backends in priority order until one returns results
            raw_videos: list[TrendVideo] = []
            used_backend = backend
            for b in backends:
                logger.info(f"Scraping {category} via {b.name}...")
                try:
                    raw_videos = await b.fetch_trending(category, limit=limit * 4)
                except Exception as be:
                    logger.warning(f"  {b.name} raised {type(be).__name__}: {be}")
                    backend_failures[b.name] = backend_failures.get(b.name, 0) + 1
                    continue
                used_backend = b
                if raw_videos:
                    backend_successes[b.name] = backend_successes.get(b.name, 0) + 1
                    break
                backend_failures[b.name] = backend_failures.get(b.name, 0) + 1
                logger.info(f"  {b.name} returned 0 results, trying next backend...")

            # Quality filter: organic engagement only (no paid/boosted)
            before_filter = len(raw_videos)
            quality_videos = [v for v in raw_videos if _passes_quality_filter(v)]
            filtered_out = before_filter - len(quality_videos)
            if filtered_out:
                logger.info(f"  {category}: filtered {filtered_out}/{before_filter} (low engagement or boosted)")

            # Populate engagement_rate for downstream use
            for v in quality_videos:
                if v.views > 0:
                    v.engagement_rate = (v.likes + v.comments + v.shares) / v.views

            # Take top N by views (already quality-filtered)
            quality_videos.sort(key=lambda v: v.views, reverse=True)
            top_videos = quality_videos[:limit]

            if top_videos:
                # Fetch oEmbed for dashboard display
                top_videos = await _enrich_with_oembed(top_videos)

                # Aggregate hashtags and sounds
                hashtag_counts: dict[str, int] = {}
                sound_counts: dict[str, str] = {}
                for v in top_videos:
                    for h in v.hashtags:
                        hashtag_counts[h] = hashtag_counts.get(h, 0) + 1
                    if v.sound_name:
                        sound_counts[v.sound_name] = v.sound_author

                top_hashtags = [
                    {"tag": t, "count": c}
                    for t, c in sorted(hashtag_counts.items(), key=lambda x: -x[1])[:20]
                ]
                top_sounds = [
                    {"name": n, "author": a}
                    for n, a in list(sound_counts.items())[:10]
                ]

                snapshot = CategorySnapshot(
                    category=category,
                    date=today,
                    scraped_at=now_iso(),
                    videos=top_videos,
                    top_hashtags=top_hashtags,
                    top_sounds=top_sounds,
                )
                save_category_snapshot(snapshot)

                # Only queue genuinely new videos for analysis (dedup against
                # already-analyzed video IDs, NOT against snapshots).
                analyzed_ids = list_analyzed_video_ids()
                for v in top_videos:
                    if v.video_id not in analyzed_ids:
                        new_videos_for_analysis.append(v)

            summary["categories_scraped"] += 1
            summary["new_videos"] += len(top_videos)
            summary["filtered_out"] += filtered_out
            logger.info(f"  {category}: {len(top_videos)} videos stored")

            if top_videos:
                cat_name = category.replace("_", " ").title()
                log_activity("system", "research", "info",
                             f"Sola found {len(top_videos)} trending {cat_name} videos")

        except Exception as e:
            logger.error(f"Failed to scrape {category}: {e}")
            summary["errors"] += 1

    # Trigger video analysis for new videos (import here to avoid circular)
    if new_videos_for_analysis:
        try:
            from trend_spy.analyzer import analyze_batch

            # Analyze top videos (sorted by views across all categories)
            new_videos_for_analysis.sort(key=lambda v: v.views, reverse=True)
            to_analyze = new_videos_for_analysis[:50]  # bumped for faster backlog clearance
            analyzed = await analyze_batch(to_analyze)
            summary["analyzed"] = analyzed
        except Exception as e:
            logger.error(f"Video analysis failed: {e}")
            summary["analysis_error"] = str(e)

    # Clean up dummy/seed data on first real run
    analysis_dir = settings.tiktok_trends_dir / "analysis"
    if analysis_dir.exists():
        for f in analysis_dir.glob("dummy_*.json"):
            f.unlink(missing_ok=True)
            logger.info(f"Cleaned up seed data: {f.name}")

    # Compute backend health summary
    for b in backends:
        s = backend_successes.get(b.name, 0)
        f = backend_failures.get(b.name, 0)
        if s > 0 and f == 0:
            summary["backend_health"][b.name] = "ok"
        elif s > 0:
            summary["backend_health"][b.name] = "degraded"
        elif f > 0:
            summary["backend_health"][b.name] = "failing"
        else:
            summary["backend_health"][b.name] = "unused"

    # Log backend health issues to activity feed
    for bname, health in summary["backend_health"].items():
        if health == "failing":
            log_activity("system", "research", "warning",
                         f"Backend '{bname}' returned 0 results across all categories")

    # --- Guardrails: track run health + escalate failures ---
    index = load_index()
    index.last_run = now_iso()
    index.categories = categories
    index.runs_today += 1

    # Store backend health from this run
    index.backend_health = summary.get("backend_health", {})

    if summary["new_videos"] == 0:
        # Total failure: no data at all
        index.last_run_status = "empty"
        index.consecutive_empty_runs += 1
        index.consecutive_errors += 1
        if summary["filtered_out"] > 0:
            index.last_error = f"Backends returned data but all {summary['filtered_out']} videos filtered out"
        else:
            index.last_error = f"All {len(categories)} categories returned 0 videos"

        if index.consecutive_empty_runs >= 3:
            log_activity("system", "research", "error",
                         f"ALERT: Sola trend scan has failed {index.consecutive_empty_runs} "
                         f"consecutive runs — all backends returning empty. "
                         f"Check API keys and backend health.")
        else:
            log_activity("system", "research", "warning",
                         f"Sola trend scan returned 0 videos — "
                         f"empty run #{index.consecutive_empty_runs}")

    elif summary["errors"] > 0 and summary["categories_scraped"] == 0:
        # All categories errored
        index.last_run_status = "failed"
        index.consecutive_errors += 1
        index.last_error = f"All categories errored"
        log_activity("system", "research", "error",
                     f"Sola trend scan failed — all {summary['errors']} categories errored")

    elif summary["errors"] > 0:
        # Partial success
        index.last_run_status = "partial"
        index.consecutive_empty_runs = 0  # reset — we got some data
        index.total_videos_tracked += summary["new_videos"]
        index.last_successful_run = now_iso()

        log_activity("system", "research", "warning",
                     f"Sola trend scan partial — {summary['new_videos']} videos "
                     f"but {summary['errors']}/{len(CATEGORIES)} categories failed")
    else:
        # Full success
        index.last_run_status = "success"
        index.consecutive_empty_runs = 0
        index.consecutive_errors = 0
        index.last_error = ""
        index.total_videos_tracked += summary["new_videos"]
        index.last_successful_run = now_iso()

        parts = [f"{summary['new_videos']} videos across {summary['categories_scraped']} categories"]
        if summary.get("analyzed"):
            parts.append(f"{summary['analyzed']} analyzed")
        if summary["filtered_out"]:
            parts.append(f"{summary['filtered_out']} filtered")
        log_activity("system", "research", "info",
                     f"Sola completed trend scan — {', '.join(parts)}")

    save_index(index)
    logger.info(f"Trend collection complete: {summary}")
    return summary
