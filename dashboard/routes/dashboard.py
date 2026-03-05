"""Dashboard overview route - active projects, shipped apps, queue, attention items."""

from fastapi import APIRouter, Request
from fastapi.templating import Jinja2Templates
from pathlib import Path

from orchestrator.project_manager import list_projects, load_queue, PHASES

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))


@router.get("/")
async def dashboard_overview(request: Request):
    """Main dashboard showing key metrics and project overview."""
    all_projects = list_projects()

    active = [p for p in all_projects if p.status == "active"]
    shipped = [p for p in all_projects if p.status == "completed"]
    needs_attention = [p for p in all_projects if p.status == "needs_human_review"]
    failed = [p for p in all_projects if p.status == "failed"]
    queue = load_queue()

    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "active_count": len(active),
        "shipped_count": len(shipped),
        "queue_length": len(queue),
        "attention_count": len(needs_attention),
        "active_projects": active,
        "phases": PHASES,
        "total_phases": len(PHASES) - 1,  # exclude "completed"
    })


@router.get("/api/stats")
async def api_stats():
    """JSON endpoint for dashboard stats."""
    all_projects = list_projects()
    queue = load_queue()

    return {
        "active": len([p for p in all_projects if p.status == "active"]),
        "shipped": len([p for p in all_projects if p.status == "completed"]),
        "queue": len(queue),
        "attention": len([p for p in all_projects if p.status == "needs_human_review"]),
        "failed": len([p for p in all_projects if p.status == "failed"]),
    }
