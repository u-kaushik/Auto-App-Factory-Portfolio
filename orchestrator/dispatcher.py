"""Reads project states, determines which agent to spawn, and dispatches them."""

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Optional

from filelock import FileLock

from agents.base import AgentResult, BaseAgent
from config.settings import settings
from orchestrator.project_manager import (
    ProjectState,
    active_count,
    list_active_projects,
    load_project,
    promote_from_queue,
    save_project,
    transition_phase,
    _lock_path,
)

logger = logging.getLogger(__name__)

# Registry: phase name -> agent class (populated by register_agent)
PHASE_AGENT_MAP: dict[str, type[BaseAgent]] = {}


def register_agent(phase: str, agent_cls: type[BaseAgent]) -> None:
    """Register an agent class for a given phase."""
    PHASE_AGENT_MAP[phase] = agent_cls


def _load_all_agents() -> None:
    """Import all agent modules to trigger registration."""
    from agents import research, ideation, builder, reviewer, quality_gates
    from agents import monetization, app_store_prep, promo_video, marketing


async def dispatch_project(project: ProjectState) -> Optional[AgentResult]:
    """Dispatch the appropriate agent for a project's current phase."""
    phase = project.current_phase

    if phase in ("completed", "needs_human_review", "failed"):
        return None

    agent_cls = PHASE_AGENT_MAP.get(phase)
    if agent_cls is None:
        logger.error(f"No agent registered for phase: {phase}")
        return None

    agent = agent_cls(project)
    agent.log(f"Starting {phase} phase")

    try:
        result = await agent.execute()

        if result.success and result.next_phase:
            transition_phase(project.id, result.next_phase)
            agent.log(f"Phase complete. Transitioning to {result.next_phase}")
        elif not result.success:
            agent.log(f"Phase failed: {result.error}", level="error")

        return result

    except Exception as e:
        logger.exception(f"Agent error for {project.id} in phase {phase}")
        agent.log(f"Agent crashed: {e}", level="error")
        return AgentResult(success=False, error=str(e))


async def dispatch_all() -> list[tuple[str, Optional[AgentResult]]]:
    """Main dispatch loop: process all active projects and promote from queue.

    Returns list of (project_id, result) tuples.
    """
    _load_all_agents()

    # Promote ideas from queue if there's capacity
    while active_count() < settings.max_active_projects:
        promoted = promote_from_queue()
        if promoted is None:
            break
        logger.info(f"Promoted '{promoted.name}' from queue as {promoted.id}")

    # Get all active projects
    projects = list_active_projects()
    if not projects:
        logger.info("No active projects to process")
        return []

    logger.info(f"Dispatching {len(projects)} active projects")

    # Run all agents concurrently (up to max_active_projects)
    semaphore = asyncio.Semaphore(settings.max_active_projects)

    async def _dispatch_with_semaphore(p: ProjectState):
        async with semaphore:
            return (p.id, await dispatch_project(p))

    tasks = [_dispatch_with_semaphore(p) for p in projects]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    # Process results
    processed = []
    for r in results:
        if isinstance(r, Exception):
            logger.error(f"Dispatch error: {r}")
            processed.append(("unknown", AgentResult(success=False, error=str(r))))
        else:
            processed.append(r)

    return processed


def log_activity(project_id: str, phase: str, event: str, message: str) -> None:
    """Append a structured log line to the global activity log."""
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    entry = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "project_id": project_id,
        "phase": phase,
        "event": event,
        "message": message,
    }
    with open(settings.activity_log, "a") as f:
        f.write(json.dumps(entry) + "\n")
