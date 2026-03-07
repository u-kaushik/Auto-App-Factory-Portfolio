"""Dashboard overview route - active projects, shipped apps, queue, attention items."""

import json
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.templating import Jinja2Templates

from config.settings import settings, AGENT_PERSONAS
from orchestrator.project_manager import list_projects, load_queue
from dashboard.utils import (
    phase_progress,
    phase_label,
    phase_agent,
    last_phase_status,
    project_color,
    project_initials,
    progress_color,
    BUILDING_PHASES,
)

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))


def _load_one_pager(project_id: str) -> dict | None:
    """Try loading one-pager JSON from outputs directory."""
    op_path = settings.outputs_dir / project_id / "one_pager.json"
    if op_path.exists():
        try:
            with open(op_path) as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            pass
    return None


def _enrich_project(project) -> dict:
    """Build enriched display data for a single active project."""
    progress = phase_progress(project.current_phase)
    agent = phase_agent(project.current_phase)
    return {
        "project": project,
        "progress": progress,
        "phase_label": phase_label(project.current_phase),
        "status_text": last_phase_status(project),
        "color": project_color(project.name),
        "initials": project_initials(project.name),
        "progress_color": progress_color(progress),
        "one_pager": _load_one_pager(project.id),
        "agent": agent,
    }


def _build_action_items(needs_attention, active):
    """Build list of items requiring user action."""
    items = []
    for p in needs_attention:
        items.append({
            "project": p,
            "action": "Needs Review",
            "initials": project_initials(p.name),
            "color": project_color(p.name),
        })
    for p in active:
        if p.current_phase == "app_store_prep":
            items.append({
                "project": p,
                "action": "Ready to Submit",
                "initials": project_initials(p.name),
                "color": project_color(p.name),
            })
    return items


@router.get("/")
async def dashboard_overview(request: Request):
    """Main dashboard showing key metrics and project overview."""
    all_projects = list_projects()

    active = [p for p in all_projects if p.status == "active"]
    shipped = [p for p in all_projects if p.status == "completed"]
    needs_attention = [p for p in all_projects if p.status == "needs_human_review"]
    failed = [p for p in all_projects if p.status == "failed"]
    queue = load_queue()

    shipped_data = [
        {"project": p, "initials": project_initials(p.name), "color": project_color(p.name)}
        for p in shipped
    ]

    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "building_count": len([p for p in active if p.current_phase in BUILDING_PHASES]),
        "shipped_count": len(shipped),
        "queue_length": len(queue),
        "attention_count": len(needs_attention) + len(failed),
        "active_projects": [_enrich_project(p) for p in active],
        "shipped_projects": shipped_data,
        "action_items": _build_action_items(needs_attention, active),
        "queue_items": queue,
        "agent_personas": AGENT_PERSONAS,
    })


@router.get("/api/stats")
async def api_stats():
    """JSON endpoint for dashboard stats."""
    all_projects = list_projects()
    queue = load_queue()
    active = [p for p in all_projects if p.status == "active"]

    return {
        "building": len([p for p in active if p.current_phase in BUILDING_PHASES]),
        "shipped": len([p for p in all_projects if p.status == "completed"]),
        "queue": len(queue),
        "attention": len([p for p in all_projects if p.status in ("needs_human_review", "failed")]),
    }


@router.post("/api/queue")
async def add_to_queue_api(request: Request):
    """Add an idea to the queue via API."""
    from orchestrator.project_manager import add_to_queue
    body = await request.json()
    name = body.get("name", "").strip()
    idea = body.get("idea", "").strip()
    if not name:
        return {"error": "Name is required"}, 400
    add_to_queue(name, idea)
    return {"ok": True}


@router.delete("/api/queue/{index}")
async def remove_from_queue_api(index: int):
    """Remove an item from the queue by index."""
    from orchestrator.project_manager import load_queue, save_queue
    queue = load_queue()
    if 0 <= index < len(queue):
        queue.pop(index)
        save_queue(queue)
        return {"ok": True}
    return {"error": "Invalid index"}, 400
