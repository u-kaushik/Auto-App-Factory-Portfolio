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
    add_to_queue,
    list_active_projects,
    load_project,
    load_queue,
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
    from agents import research, validation, ideation, builder, reviewer
    from agents import monetization, visual_identity, app_store_prep, marketing
    from agents import promo_video, content_production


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


async def auto_discover_ideas() -> None:
    """Sola autonomously scans the market and fills the queue with app opportunities."""
    from orchestrator.session import load_prompt_template, run_research_session

    log_activity("system", "research", "info", "Sola scanning market for revenue-proven app opportunities...")
    log_activity("system", "research", "info", "Revenue-first scan — Acquire.com, Sensor Tower data, App Store rankings, indie dev revenue posts...")

    template = load_prompt_template("discovery")
    if not template:
        logger.warning("Discovery prompt not found — skipping auto-discovery")
        log_activity("system", "research", "error", "Discovery prompt not found — skipping")
        return

    log_activity("system", "research", "info", "Sola hunting revenue signals — 3-tier validation (hard data → proxy calc → indirect signals)")

    try:
        response = await run_research_session(
            prompt=template,
            model=settings.routing_model,
            max_tokens=4096,
            timeout=settings.agent_routing_timeout_seconds,
            max_searches=10,
        )
    except Exception as e:
        logger.error(f"Discovery failed: {e}")
        log_activity("system", "research", "error", f"Discovery failed: {e}")
        return

    log_activity("system", "research", "info", "Sola processing opportunities...")

    # Parse opportunities from response
    try:
        json_str = response
        if "```json" in response:
            json_str = response.split("```json")[1].split("```")[0].strip()
        elif "```" in response:
            json_str = response.split("```")[1].split("```")[0].strip()
        else:
            # Fallback: find the outermost { ... } block
            start = response.find("{")
            end = response.rfind("}")
            if start != -1 and end != -1 and end > start:
                json_str = response[start:end + 1]

        data = json.loads(json_str)
        opportunities = data.get("opportunities", [])
    except (json.JSONDecodeError, IndexError, KeyError) as e:
        preview = response[:300].replace("\n", " ") if response else "(empty)"
        logger.error(f"Failed to parse discovery response: {e} | Response preview: {preview}")
        log_activity("system", "research", "error", f"Parse failed ({e}) — response preview: {preview[:150]}")
        return

    added = 0
    for opp in opportunities:
        topic = opp.get("topic", "").strip()
        rationale = opp.get("rationale", "")
        ai_angle = opp.get("ai_angle", "")
        if topic:
            add_to_queue(name=topic, idea_summary=rationale)
            log_activity("system", "research", "info", f"✓ Queued: {topic} — {rationale}")
            if ai_angle:
                log_activity("system", "research", "info", f"  AI angle: {ai_angle}")
            added += 1

    log_activity("system", "research", "info", f"Sola found {added} opportunities — promoting to pipeline")


def is_paused() -> bool:
    """Check if the orchestrator is paused via flag file."""
    return (settings.data_dir / "paused").exists()


def set_paused(paused: bool) -> None:
    """Set or clear the orchestrator pause flag."""
    flag = settings.data_dir / "paused"
    if paused:
        flag.write_text("paused")
        logger.info("Orchestrator PAUSED — no agents will dispatch until resumed")
    else:
        flag.unlink(missing_ok=True)
        logger.info("Orchestrator RESUMED")


async def dispatch_all() -> list[tuple[str, Optional[AgentResult]]]:
    """Main dispatch loop: process all active projects and promote from queue.

    Returns list of (project_id, result) tuples.
    """
    if is_paused():
        logger.info("Orchestrator is PAUSED — skipping dispatch")
        return []

    _load_all_agents()

    # Get all active projects FIRST — they take priority over discovery
    projects = list_active_projects()
    work_phases = {"research", "validation", "ideation", "build", "review", "monetization",
                   "visual_identity", "app_store_prep", "marketing",
                   "promo_video", "content_production"}
    has_work = any(p.current_phase in work_phases for p in projects)

    # Only discover new ideas if no active projects need work
    if not has_work and active_count() < settings.max_active_projects and not load_queue():
        await auto_discover_ideas()

    # Promote ideas from queue if there's capacity
    while active_count() < settings.max_active_projects:
        promoted = promote_from_queue()
        if promoted is None:
            break
        logger.info(f"Promoted '{promoted.name}' from queue as {promoted.id}")
        projects.append(promoted)  # Include in this tick's dispatch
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

    # Resolve project name for display
    project_name = project_id
    if project_id not in ("system", ""):
        try:
            p = load_project(project_id)
            if p:
                project_name = p.name
        except Exception:
            pass

    entry = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "project_id": project_id,
        "project_name": project_name,
        "phase": phase,
        "event": event,
        "message": message,
    }
    with open(settings.activity_log, "a") as f:
        f.write(json.dumps(entry) + "\n")
