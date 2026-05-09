"""Dashboard overview route - active projects, shipped apps, queue, attention items."""

import json
import os
import subprocess
import sys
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
    prettify,
    slugify,
    BUILDING_PHASES,
    STATUS_LABELS,
    weekend_validation_benchmark,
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


def _get_icon_url(project_id: str) -> str:
    """Return the URL for a project's icon, or empty string."""
    assets_dir = settings.outputs_dir / project_id / "assets"
    if assets_dir.exists():
        for af in assets_dir.glob("icon_*.png"):
            return f"/assets/{project_id}/{af.name}"
    return ""


def _enrich_project(project) -> dict:
    """Build enriched display data for a single active project."""
    progress = phase_progress(project.current_phase, project.status)
    agent = phase_agent(project.current_phase)
    return {
        "project": project,
        "slug": slugify(project.name),
        "progress": progress,
        "phase_label": phase_label(project.current_phase),
        "status_text": last_phase_status(project),
        "color": project_color(project.name),
        "initials": project_initials(project.name),
        "progress_color": progress_color(progress),
        "one_pager": _load_one_pager(project.id),
        "agent": agent,
        "icon_url": _get_icon_url(project.id),
    }



@router.get("/")
async def dashboard_overview(request: Request):
    """Main dashboard showing key metrics and project overview."""
    all_projects = list_projects()

    active = [p for p in all_projects if p.status == "active"]
    paused = [p for p in all_projects if p.status == "paused"]
    shipped = [p for p in all_projects if p.status == "completed"]
    queue = load_queue()

    shipped_data = [
        {"project": p, "initials": project_initials(p.name), "color": project_color(p.name), "icon_url": _get_icon_url(p.id)}
        for p in shipped
    ]
    paused_data = [
        {
            "project": p,
            "initials": project_initials(p.name),
            "color": project_color(p.name),
            "phase_label": phase_label(p.current_phase),
            "icon_url": _get_icon_url(p.id),
        }
        for p in paused
    ]

    attention = [p for p in all_projects if p.status in ("needs_human_review", "failed")]

    return templates.TemplateResponse(request, name="dashboard.html", context={
        "building_count": len([p for p in active if p.current_phase in BUILDING_PHASES]),
        "shipped_count": len(shipped),
        "queue_length": len(queue) + len(paused),
        "attention_count": len(attention),
        "active_projects": [_enrich_project(p) for p in active],
        "shipped_projects": shipped_data,
        "paused_projects": paused_data,
        "queue_items": queue,
        "agent_personas": AGENT_PERSONAS,
        "weekend_validation": weekend_validation_benchmark(),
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


# --- Orchestrator process management ---

_PID_FILE = Path("state/orchestrator.pid")


def _orchestrator_pid() -> int | None:
    """Return running orchestrator PID, or None if not running."""
    if not _PID_FILE.exists():
        return None
    try:
        pid = int(_PID_FILE.read_text().strip())
        os.kill(pid, 0)  # signal 0 = existence check, raises if dead
        return pid
    except (ValueError, OSError):
        _PID_FILE.unlink(missing_ok=True)
        return None


@router.get("/api/orchestrator/status")
async def orchestrator_status():
    pid = _orchestrator_pid()
    return {"running": pid is not None, "pid": pid}


@router.post("/api/orchestrator/start")
async def orchestrator_start():
    if _orchestrator_pid():
        return {"ok": True, "already_running": True}

    _PID_FILE.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen(
        [sys.executable, "-m", "orchestrator.main"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0,
    )
    _PID_FILE.write_text(str(proc.pid))
    return {"ok": True, "pid": proc.pid}


@router.post("/api/orchestrator/stop")
async def orchestrator_stop():
    pid = _orchestrator_pid()
    if not pid:
        return {"ok": True, "already_stopped": True}
    try:
        os.kill(pid, 15 if sys.platform != "win32" else 0)  # SIGTERM / fallback
        import signal, ctypes
        if sys.platform == "win32":
            ctypes.windll.kernel32.TerminateProcess(
                ctypes.windll.kernel32.OpenProcess(1, False, pid), 0
            )
    except OSError:
        pass
    _PID_FILE.unlink(missing_ok=True)
    return {"ok": True}


@router.get("/api/orchestrator/paused")
async def orchestrator_paused():
    from orchestrator.dispatcher import is_paused
    return {"paused": is_paused()}


@router.post("/api/orchestrator/pause")
async def orchestrator_pause():
    from orchestrator.dispatcher import set_paused
    set_paused(True)
    return {"ok": True, "paused": True}


@router.post("/api/orchestrator/resume")
async def orchestrator_resume():
    from orchestrator.dispatcher import set_paused
    set_paused(False)
    return {"ok": True, "paused": False}


@router.get("/api/notifications")
async def api_notifications():
    """Return human-review, failed projects, and trend spy health alerts."""
    all_projects = list_projects()
    notifications = []
    for p in all_projects:
        if p.status == "needs_human_review":
            notifications.append({
                "id": p.id,
                "slug": slugify(p.name),
                "name": p.name,
                "action": "Needs Review",
                "type": "review",
                "initials": project_initials(p.name),
                "color": project_color(p.name),
                "phase": prettify(p.current_phase),
                "time": p.updated_at or p.created_at,
            })
        elif p.status == "failed":
            notifications.append({
                "id": p.id,
                "slug": slugify(p.name),
                "name": p.name,
                "action": "Failed",
                "type": "error",
                "initials": project_initials(p.name),
                "color": project_color(p.name),
                "phase": prettify(p.current_phase),
                "time": p.updated_at or p.created_at,
            })

    # Trend Spy health alerts
    try:
        from trend_spy.storage import load_index
        idx = load_index()
        if idx.consecutive_empty_runs >= 2:
            failing_backends = [
                b for b, h in idx.backend_health.items() if h in ("failing", "dead")
            ]
            detail = f" ({', '.join(failing_backends)} failing)" if failing_backends else ""
            notifications.append({
                "id": "trend_spy_health",
                "slug": "trends",
                "name": "Trend Spy",
                "action": f"{idx.consecutive_empty_runs} empty runs{detail}",
                "type": "error",
                "initials": "TS",
                "color": "red",
                "phase": "Research",
                "time": idx.last_run,
            })
        elif idx.last_run_status == "partial":
            notifications.append({
                "id": "trend_spy_health",
                "slug": "trends",
                "name": "Trend Spy",
                "action": "Partial failure",
                "type": "warning",
                "initials": "TS",
                "color": "amber",
                "phase": "Research",
                "time": idx.last_run,
            })
    except Exception:
        pass  # trend_spy not installed or index missing

    return notifications
