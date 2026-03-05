"""APScheduler setup for the 5-minute orchestrator tick."""

import asyncio
import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

from config.settings import settings
from orchestrator.dispatcher import dispatch_all

logger = logging.getLogger(__name__)

_scheduler: AsyncIOScheduler | None = None


async def tick() -> None:
    """Single orchestrator tick: dispatch all active projects."""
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
