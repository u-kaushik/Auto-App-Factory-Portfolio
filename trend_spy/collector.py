"""Main collection orchestrator: scrape → dedupe → oEmbed → store → analyze."""

from __future__ import annotations

import asyncio
import logging
from datetime import date

import httpx

from config.settings import settings
from trend_spy.backends import CATEGORIES, get_working_backend
from trend_spy.models import CategorySnapshot, TrendVideo
from trend_spy.storage import (
    get_known_video_ids,
    load_index,
    now_iso,
    save_category_snapshot,
    save_index,
)

logger = logging.getLogger(__name__)

# --- Engagement quality filters ---
# These filter out paid/boosted and low-quality viral content.
MIN_VIEWS = 10_000          # ignore micro-viral noise
MIN_LIKES = 500             # must have real traction
MIN_COMMENTS = 10           # real engagement signal (bots rarely comment)
MIN_ENGAGEMENT_RATE = 0.03  # 3% floor (likes+comments+shares / views)
MAX_ENGAGEMENT_RATE = 0.60  # >60% is suspicious (engagement pods, fake)
# Views:likes ratio — organic TikTok is roughly 5:1 to 30:1.
# Boosted content has 50:1+ (tons of views, barely any likes).
MAX_VIEWS_PER_LIKE = 50     # reject if views/likes > 50 (likely boosted)
MIN_VIEWS_PER_LIKE = 2      # reject if views/likes < 2  (likely engagement pod)


def _passes_quality_filter(v: TrendVideo) -> bool:
    """Return True if the video looks like genuinely organic viral content."""
    if v.views < MIN_VIEWS or v.likes < MIN_LIKES:
        return False
    if v.comments < MIN_COMMENTS:
        return False

    # Compute engagement rate if not already set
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

    backend = await get_working_backend()
    today = date.today().isoformat()
    limit = settings.trend_spy_videos_per_category

    summary = {
        "backend": backend.name,
        "categories_scraped": 0,
        "new_videos": 0,
        "filtered_out": 0,
        "errors": 0,
    }

    new_videos_for_analysis: list[TrendVideo] = []

    for category in CATEGORIES:
        try:
            logger.info(f"Scraping {category} via {backend.name}...")
            raw_videos = await backend.fetch_trending(category, limit=limit * 4)

            # Deduplicate against already-tracked videos
            known_ids = get_known_video_ids(category, days_back=7)
            new_videos = [v for v in raw_videos if v.video_id not in known_ids]

            # Quality filter: organic engagement only (no paid/boosted)
            before_filter = len(new_videos)
            new_videos = [v for v in new_videos if _passes_quality_filter(v)]
            filtered_out = before_filter - len(new_videos)
            if filtered_out:
                logger.info(f"  {category}: filtered {filtered_out}/{before_filter} (low engagement or boosted)")

            # Populate engagement_rate for downstream use
            for v in new_videos:
                if v.views > 0:
                    v.engagement_rate = (v.likes + v.comments + v.shares) / v.views

            # Take top N by views (already quality-filtered)
            new_videos.sort(key=lambda v: v.views, reverse=True)
            top_videos = new_videos[:limit]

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
                new_videos_for_analysis.extend(top_videos)

            summary["categories_scraped"] += 1
            summary["new_videos"] += len(top_videos)
            summary["filtered_out"] += filtered_out
            logger.info(f"  {category}: {len(top_videos)} new videos")

        except Exception as e:
            logger.error(f"Failed to scrape {category}: {e}")
            summary["errors"] += 1

    # Trigger video analysis for new videos (import here to avoid circular)
    if new_videos_for_analysis:
        try:
            from trend_spy.analyzer import analyze_batch

            # Analyze top videos (sorted by views across all categories)
            new_videos_for_analysis.sort(key=lambda v: v.views, reverse=True)
            to_analyze = new_videos_for_analysis[:15]  # cap at 15 per run
            analyzed = await analyze_batch(to_analyze)
            summary["analyzed"] = analyzed
        except Exception as e:
            logger.error(f"Video analysis failed: {e}")
            summary["analysis_error"] = str(e)

    # Update index
    index = load_index()
    index.last_run = now_iso()
    index.last_run_status = "success" if summary["errors"] == 0 else "partial"
    index.categories = CATEGORIES
    index.total_videos_tracked += summary["new_videos"]
    index.runs_today += 1
    save_index(index)

    logger.info(f"Trend collection complete: {summary}")
    return summary
