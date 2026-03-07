"""Project list, detail, and one-pager views."""

import json
from pathlib import Path

from fastapi import APIRouter, Request, HTTPException
from fastapi.templating import Jinja2Templates

from config.settings import settings
from orchestrator.project_manager import list_projects, load_project, PHASES
from dashboard.utils import phase_progress

router = APIRouter(prefix="/projects")
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))


@router.get("/")
async def projects_list(request: Request):
    """List all projects with progress bars and scores."""
    all_projects = list_projects()

    project_data = []
    for p in all_projects:
        project_data.append({
            "project": p,
            "progress": phase_progress(p.current_phase),
            "phase_index": PHASES.index(p.current_phase) if p.current_phase in PHASES else 0,
        })

    return templates.TemplateResponse("projects.html", {
        "request": request,
        "projects": project_data,
        "phases": PHASES,
        "total_phases": len(PHASES) - 1,
    })


@router.get("/{project_id}")
async def project_detail(request: Request, project_id: str):
    """Single project view with one-pager, phase history, and logs."""
    project = load_project(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    # Try to load the one-pager JSON from outputs
    one_pager_data = None
    one_pager_path = settings.outputs_dir / project_id / "one_pager.json"
    if one_pager_path.exists():
        with open(one_pager_path) as f:
            one_pager_data = json.load(f)

    # Try to load research data
    research_data = None
    research_path = settings.outputs_dir / project_id / "research.json"
    if research_path.exists():
        with open(research_path) as f:
            research_data = json.load(f)

    return templates.TemplateResponse("project_detail.html", {
        "request": request,
        "project": project,
        "progress": phase_progress(project.current_phase),
        "one_pager": one_pager_data,
        "research": research_data,
        "phases": PHASES,
    })


@router.get("/api/{project_id}")
async def api_project_detail(project_id: str):
    """JSON endpoint for project details."""
    project = load_project(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return project.model_dump()
