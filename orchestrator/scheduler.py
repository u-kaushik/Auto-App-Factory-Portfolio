"""APScheduler setup for the 5-minute orchestrator tick."""

import asyncio
import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

from config.settings import settings
from orchestrator.dispatcher import dispatch_all

logger = logging.getLogger(__name__)


async def postiz_tick_wrapper() -> None:
    """Postiz auto-post tick: pick up approved posts and schedule via Postiz."""
    if not settings.postiz_enabled:
        return
    logger.info("=== Postiz tick ===")
    try:
        from tools.postiz_client import postiz_tick

        await postiz_tick()
    except Exception:
        logger.exception("Postiz tick failed")


async def trend_tick() -> None:
    """Trend collection tick: scrape TikTok trends across all categories."""
    if not settings.trend_spy_enabled:
        return
    logger.info("=== Trend Spy tick ===")
    try:
        from trend_spy.collector import collect_trends

        summary = await collect_trends()
        logger.info(f"Trend tick complete: {summary}")
    except Exception:
        logger.exception("Trend tick failed")

async def yt_watcher_tick() -> None:
    """Daily check for new videos on watched YouTube channels."""
    logger.info("=== YouTube Watcher tick ===")
    try:
        from tools.yt_channel_watcher import check_and_ingest

        # Run sync ingestion in thread pool to avoid blocking the event loop
        loop = asyncio.get_event_loop()
        results = await loop.run_in_executor(None, check_and_ingest)
        total_new = sum(r["new"] for r in results.values())
        total_ingested = sum(r["ingested"] for r in results.values())
        logger.info(f"YT watcher: {total_new} new, {total_ingested} ingested")
    except Exception:
        logger.exception("YouTube watcher tick failed")


_scheduler: AsyncIOScheduler | None = None


async def tick() -> None:
    """Single orchestrator tick: dispatch all active projects."""
    if not settings.dispatcher_enabled:
        return
    logger.info("=== Orchestrator tick ===")
    try:
        results = await dispatch_all()
        succeeded = sum(1 for _, r in results if r and r.success)
        failed = sum(1 for _, r in results if r and not r.success)
        logger.info(f"Tick complete: {succeeded} succeeded, {failed} failed")
    except Exception:
        logger.exception("Tick failed")


def start_scheduler() -> AsyncIOScheduler:
    """Start the APScheduler with the orchestrator tick on interval."""
    global _scheduler
    _scheduler = AsyncIOScheduler()
    _scheduler.add_job(
        tick,
        trigger=IntervalTrigger(seconds=settings.orchestrator_interval_seconds),
        id="orchestrator_tick",
        name="Orchestrator Tick",
        max_instances=1,  # Don't overlap ticks
    )
    if settings.trend_spy_enabled:
        _scheduler.add_job(
            trend_tick,
            trigger=IntervalTrigger(hours=settings.trend_spy_interval_hours),
            id="trend_spy_tick",
            name="TikTok Trend Spy",
            max_instances=1,
        )

    if settings.postiz_enabled:
        _scheduler.add_job(
            postiz_tick_wrapper,
            trigger=IntervalTrigger(minutes=30),
            id="postiz_tick",
            name="Postiz Auto-Post",
            max_instances=1,
        )

    # YouTube channel watcher — daily check for new videos
    _scheduler.add_job(
        yt_watcher_tick,
        trigger=IntervalTrigger(hours=24),
        id="yt_watcher_tick",
        name="YouTube Channel Watcher",
        max_instances=1,
    )

    _scheduler.start()
    logger.info(
        f"Scheduler started. Interval: {settings.orchestrator_interval_seconds}s"
    )
    return _scheduler


def stop_scheduler() -> None:
    """Stop the scheduler gracefully."""
    global _scheduler
    if _scheduler:
        _scheduler.shutdown(wait=True)
        _scheduler = None
        logger.info("Scheduler stopped")
