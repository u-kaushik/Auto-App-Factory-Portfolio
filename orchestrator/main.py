"""Entry point for the Autonomous App Factory orchestrator ("Sheldon")."""

import asyncio
import logging
import signal

from config.settings import settings
from orchestrator.scheduler import start_scheduler, stop_scheduler, tick


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


async def run() -> None:
    """Run the orchestrator loop."""
    setup_logging()
    logger = logging.getLogger("orchestrator")

    logger.info("=" * 60)
    logger.info("Autonomous App Factory - Starting")
    logger.info(f"  Interval: {settings.orchestrator_interval_seconds}s")
    logger.info(f"  Max active projects: {settings.max_active_projects}")
    logger.info(f"  Build model: {settings.build_model}")
    logger.info(f"  Routing model: {settings.routing_model}")
    logger.info("=" * 60)

    # Ensure runtime directories exist
    settings.projects_dir.mkdir(parents=True, exist_ok=True)
    settings.locks_dir.mkdir(parents=True, exist_ok=True)
    settings.outputs_dir.mkdir(parents=True, exist_ok=True)

    # Run an immediate tick, then start the scheduler
    logger.info("Running initial tick...")
    await tick()

    start_scheduler()

    # Wait for shutdown signal
    stop_event = asyncio.Event()

    def _signal_handler(*_):
        logger.info("Shutdown signal received")
        stop_event.set()

    try:
        # Unix: use asyncio signal handlers (non-blocking)
        loop = asyncio.get_event_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, _signal_handler)
    except NotImplementedError:
        # Windows: asyncio signal handlers not supported, use signal.signal()
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, _signal_handler)

    await stop_event.wait()

    stop_scheduler()
    logger.info("Orchestrator stopped")


def main() -> None:
    """CLI entry point."""
    asyncio.run(run())


if __name__ == "__main__":
    main()
