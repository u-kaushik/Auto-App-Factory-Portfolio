"""Project list, detail, and one-pager views."""

import json
from pathlib import Path

from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from config.settings import settings
from orchestrator.project_manager import list_projects, load_project, save_project, append_log, PHASES
from dashboard.utils import phase_progress

router = APIRouter(prefix="/projects")
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))


@router.get("/")
async def projects_list(request: Request):
    """List all projects with progress bars and scores."""
    all_projects = list_projects()

    # JSON-serializable data for Alpine.js client-side search/sort/filter
    projects_json = []
    for p in all_projects:
        projects_json.append({
            "id": p.id,
            "name": p.name,
            "status": p.status,
            "current_phase": p.current_phase,
            "progress": phase_progress(p.current_phase, p.status),
            "quality_score": p.quality_score,
            "created_at": p.created_at or "",
        })

    return templates.TemplateResponse("projects.html", {
        "request": request,
        "projects_json": json.dumps(projects_json),
    })


@router.get("/{project_id}")
async def project_detail(request: Request, project_id: str):
    """Single project view with one-pager, phase history, artifacts, and logs."""
    project = load_project(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    output_dir = settings.outputs_dir / project_id

    # Try to load the one-pager JSON from outputs
    one_pager_data = None
    one_pager_path = output_dir / "one_pager.json"
    if one_pager_path.exists():
        with open(one_pager_path) as f:
            one_pager_data = json.load(f)

    # Try to load research data
    research_data = None
    research_path = output_dir / "research.json"
    if research_path.exists():
        with open(research_path) as f:
            research_data = json.load(f)

    # Load all phase artifacts for the artifact panel
    artifacts = {}
    artifact_files = [
        ("build_meta", "build_meta.json"),
        ("review", "review.json"),
        ("monetization", "monetization.json"),
        ("app_store_prep", "app_store_prep.json"),
        ("promo_video", "promo_video.json"),
        ("marketing", "marketing.json"),
    ]
    for key, filename in artifact_files:
        path = output_dir / filename
        if path.exists():
            try:
                with open(path) as f:
                    artifacts[key] = json.load(f)
            except (json.JSONDecodeError, IOError):
                artifacts[key] = {"_error": "Failed to parse JSON"}

    # Count Swift files in app directory
    app_dir = output_dir / "app"
    swift_files = list(app_dir.rglob("*.swift")) if app_dir.exists() else []

    # Check for generated assets (icons, screenshots)
    assets_dir = output_dir / "assets"
    asset_files = list(assets_dir.glob("*.png")) if assets_dir.exists() else []

    # Separate icon and screenshots for display
    icon_file = None
    screenshot_files = []
    for af in asset_files:
        if "icon" in af.name.lower():
            icon_file = af.name
        elif "screenshot" in af.name.lower():
            screenshot_files.append(af.name)
    screenshot_files.sort()

    return templates.TemplateResponse("project_detail.html", {
        "request": request,
        "project": project,
        "progress": phase_progress(project.current_phase, project.status),
        "one_pager": one_pager_data,
        "research": research_data,
        "artifacts": artifacts,
        "swift_file_count": len(swift_files),
        "asset_files": [f.name for f in asset_files],
        "icon_file": icon_file,
        "screenshot_files": screenshot_files,
        "phases": PHASES,
    })


@router.post("/{project_id}/reset-to-build")
async def reset_to_build(project_id: str):
    """Reset a stuck/failed project back to build phase for Kai to retry."""
    project = load_project(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    if project.status not in ("needs_human_review", "failed"):
        raise HTTPException(status_code=400, detail="Can only reset projects in needs_human_review or failed status")

    project.current_phase = "build"
    project.status = "active"
    project.quality_attempts = 0
    project.flagged_for_human = False
    save_project(project)
    append_log(project_id, "build", "Human reset project back to build phase", level="info")

    return RedirectResponse(url=f"/projects/{project_id}", status_code=303)


@router.get("/api/{project_id}")
async def api_project_detail(project_id: str):
    """JSON endpoint for project details."""
    project = load_project(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return project.model_dump()


# Serve asset images (icons, screenshots) — mounted outside /projects prefix
from fastapi import APIRouter as _AR
assets_router = _AR()

@assets_router.get("/assets/{project_id}/{filename}")
async def serve_asset(project_id: str, filename: str):
    """Serve generated asset files (icons, screenshots) for display."""
    # Sanitize to prevent path traversal
    if ".." in project_id or ".." in filename or "/" in filename:
        raise HTTPException(status_code=400, detail="Invalid path")
    path = settings.outputs_dir / project_id / "assets" / filename
    if not path.exists() or not path.is_file():
        raise HTTPException(status_code=404, detail="Asset not found")
    return FileResponse(path, media_type="image/png")
