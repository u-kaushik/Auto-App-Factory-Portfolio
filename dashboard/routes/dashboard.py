"""Dashboard overview route - active projects, shipped apps, queue, attention items."""

import json
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.templating import Jinja2Templates

from config.settings import settings
from orchestrator.project_manager import list_projects, load_queue, PHASES

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))


def _phase_progress(current_phase: str) -> int:
    """Calculate progress percentage based on current phase."""
    if current_phase == "completed":
        return 100
    total = len(PHASES) - 1
    try:
        idx = PHASES.index(current_phase)
        return int((idx / total) * 100)
    except ValueError:
        return 0


def _phase_label(phase: str) -> str:
    """Human-readable phase label."""
    labels = {
        "research": "Researching",
        "ideation": "Ideating",
        "build": "Building",
        "review": "Reviewing",
        "quality_gates": "Quality check",
        "monetization": "Monetization",
        "app_store_prep": "App Store prep",
        "promo_video": "Promo video",
        "marketing": "Marketing",
        "completed": "Shipped",
        "needs_human_review": "Needs review",
    }
    return labels.get(phase, phase.replace("_", " ").title())


def _last_phase_status(project) -> str:
    """Get a short status string from the last phase history entry."""
    if not project.phase_history:
        return ""
    last = project.phase_history[-1]
    phase_label = last.phase.upper().replace("_", " ")
    if last.completed_at:
        return f"{phase_label} complete"
    return f"{phase_label} in progress"


def _project_color(name: str) -> str:
    """Generate a consistent color for project avatar based on name."""
    colors = [
        "bg-blue-500", "bg-green-500", "bg-orange-500", "bg-purple-500",
        "bg-pink-500", "bg-teal-500", "bg-indigo-500", "bg-red-500",
        "bg-yellow-500", "bg-cyan-500",
    ]
    idx = sum(ord(c) for c in name) % len(colors)
    return colors[idx]


def _project_initials(name: str) -> str:
    """Get 2-letter initials from project name."""
    words = name.split()
    if len(words) >= 2:
        return (words[0][0] + words[1][0]).upper()
    return name[:2].upper()


def _progress_color(progress: int) -> str:
    """Get progress bar color class based on percentage."""
    if progress >= 80:
        return "bg-green-500"
    if progress >= 50:
        return "bg-blue-500"
    if progress >= 25:
        return "bg-orange-400"
    return "bg-gray-400"


@router.get("/")
async def dashboard_overview(request: Request):
    """Main dashboard showing key metrics and project overview."""
    all_projects = list_projects()

    active = [p for p in all_projects if p.status == "active"]
    shipped = [p for p in all_projects if p.status == "completed"]
    needs_attention = [p for p in all_projects if p.status == "needs_human_review"]
    failed = [p for p in all_projects if p.status == "failed"]
    queue = load_queue()

    # Build enriched project data for active projects
    active_data = []
    for p in active:
        progress = _phase_progress(p.current_phase)

        # Try loading one-pager from outputs
        one_pager = None
        op_path = settings.outputs_dir / p.id / "one_pager.json"
        if op_path.exists():
            try:
                with open(op_path) as f:
                    one_pager = json.load(f)
            except (json.JSONDecodeError, IOError):
                pass

        active_data.append({
            "project": p,
            "progress": progress,
            "phase_label": _phase_label(p.current_phase),
            "status_text": _last_phase_status(p),
            "color": _project_color(p.name),
            "initials": _project_initials(p.name),
            "progress_color": _progress_color(progress),
            "one_pager": one_pager,
        })

    # Items needing action (needs_human_review or app_store_prep phase)
    action_items = []
    for p in needs_attention:
        action_items.append({
            "project": p,
            "action": "Needs Review",
            "initials": _project_initials(p.name),
            "color": _project_color(p.name),
        })
    for p in active:
        if p.current_phase == "app_store_prep":
            action_items.append({
                "project": p,
                "action": "Ready to Submit",
                "initials": _project_initials(p.name),
                "color": _project_color(p.name),
            })

    # Shipped projects data
    shipped_data = []
    for p in shipped:
        shipped_data.append({
            "project": p,
            "initials": _project_initials(p.name),
            "color": _project_color(p.name),
        })

    # Building count = projects in build/review/quality_gates phases
    building_phases = {"research", "ideation", "build", "review", "quality_gates",
                       "monetization", "app_store_prep", "promo_video", "marketing"}
    building_count = len([p for p in active if p.current_phase in building_phases])

    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "building_count": building_count,
        "shipped_count": len(shipped),
        "queue_length": len(queue),
        "attention_count": len(needs_attention) + len(failed),
        "active_projects": active_data,
        "shipped_projects": shipped_data,
        "action_items": action_items,
        "queue_items": queue,
        "phases": PHASES,
        "total_phases": len(PHASES) - 1,
    })


@router.get("/api/stats")
async def api_stats():
    """JSON endpoint for dashboard stats."""
    all_projects = list_projects()
    queue = load_queue()

    active = [p for p in all_projects if p.status == "active"]
    building_phases = {"research", "ideation", "build", "review", "quality_gates",
                       "monetization", "app_store_prep", "promo_video", "marketing"}

    return {
        "building": len([p for p in active if p.current_phase in building_phases]),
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
