"""Project list, detail, and one-pager views."""

import json
from pathlib import Path

from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from config.settings import settings, AGENT_PERSONAS
from orchestrator.project_manager import list_projects, load_project, save_project, append_log, PHASES
from dashboard.utils import phase_progress, slugify

router = APIRouter(prefix="/projects")
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))


def _find_project_by_slug(slug: str):
    """Find a project by URL slug (derived from name). Returns ProjectState or None."""
    for p in list_projects():
        if slugify(p.name) == slug:
            return p
    return None


@router.get("/")
async def projects_list(request: Request):
    """List all projects with progress bars and scores."""
    all_projects = list_projects()

    # JSON-serializable data for Alpine.js client-side search/sort/filter
    projects_json = []
    for p in all_projects:
        # Check for icon
        icon_url = ""
        p_assets = settings.outputs_dir / p.id / "assets"
        if p_assets.exists():
            for af in p_assets.glob("icon_*.png"):
                icon_url = f"/assets/{p.id}/{af.name}"
                break
        projects_json.append({
            "id": p.id,
            "name": p.name,
            "slug": slugify(p.name),
            "status": p.status,
            "current_phase": p.current_phase,
            "progress": phase_progress(p.current_phase, p.status),
            "quality_score": p.quality_score,
            "created_at": p.created_at or "",
            "icon_url": icon_url,
        })

    return templates.TemplateResponse("projects.html", {
        "request": request,
        "projects_json": json.dumps(projects_json),
    })


@router.get("/{project_id}")
async def project_detail(request: Request, project_id: str):
    """Single project view with one-pager, phase history, artifacts, and logs."""
    project = load_project(project_id)
    # If not a raw ID, try slug lookup
    if project is None:
        project = _find_project_by_slug(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    project_id = project.id  # normalize to actual ID for file paths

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
        ("content_production", "content_production.json"),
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

    # Separate icon and screenshots for display (with cache-bust mtime)
    icon_file = None
    screenshot_files = []
    for af in asset_files:
        mtime = int(af.stat().st_mtime)
        if "icon" in af.name.lower():
            icon_file = f"{af.name}?v={mtime}"
        elif "screenshot" in af.name.lower():
            screenshot_files.append(f"{af.name}?v={mtime}")
    screenshot_files.sort()

    # Load content production assets (images + videos from Grace)
    content_assets = []
    content_dir = output_dir / "content"
    if content_dir.exists():
        for post_dir in sorted(content_dir.iterdir()):
            if not post_dir.is_dir():
                continue
            for asset_file in sorted(post_dir.iterdir()):
                if asset_file.is_file() and asset_file.suffix.lower() in (".png", ".jpg", ".mp4", ".webm"):
                    size_bytes = asset_file.stat().st_size
                    is_video = asset_file.suffix.lower() in (".mp4", ".webm")
                    # Estimated cost: Veo ~$0.05/video, Nano Banana Pro ~$0.02/image
                    est_cost = 0.05 if is_video else 0.02
                    content_assets.append({
                        "name": asset_file.name,
                        "folder": post_dir.name,
                        "path": f"{project.id}/{post_dir.name}/{asset_file.name}",
                        "type": "video" if is_video else "image",
                        "size_mb": round(size_bytes / 1_048_576, 1),
                        "est_cost": est_cost,
                    })

    # Load visual identity and build pre-processed palette panels for the template
    vi_data = None
    vi_palettes = []
    vi_rationale = ""
    vi_path = output_dir / "visual_identity.json"
    if vi_path.exists():
        try:
            with open(vi_path) as f:
                vi_data = json.load(f)
        except (json.JSONDecodeError, IOError):
            pass

    if vi_data:
        vi_rationale = vi_data.get("rationale", "")

        def _extract_hex(value: str) -> str:
            """Extract hex color from values like '#0C0E1A — description'."""
            if not isinstance(value, str):
                return str(value)
            import re
            match = re.match(r"(#[0-9A-Fa-f]{3,8})", value.strip())
            return match.group(1) if match else value

        def _build_palette_panel(palette: dict, mode: str) -> dict:
            """Convert a raw palette dict into a flat structure for Jinja2."""
            swatch_keys = [
                ("Bg", "background_primary"), ("Surface", "background_secondary"),
                ("Accent", "accent_primary"), ("Alt", "accent_secondary"),
                ("Text", "text_primary"),
            ]
            swatches = [
                {"label": label, "color": _extract_hex(palette[key])}
                for label, key in swatch_keys if key in palette
            ]
            gradient = palette.get("gradient", {})
            gradient_css = ""
            if gradient.get("from") and gradient.get("to"):
                gradient_css = f"linear-gradient(135deg, {_extract_hex(gradient['from'])}, {_extract_hex(gradient['to'])})"
            risk_keys = [("Safe", "risk_positive"), ("Warn", "risk_warning"), ("Risk", "risk_negative")]
            risk_colors = [
                {"label": label, "color": _extract_hex(palette[key])}
                for label, key in risk_keys if key in palette
            ]
            ss = palette.get("screenshot_style", {})
            return {
                "mode": mode,
                "swatches": swatches,
                "gradient_css": gradient_css,
                "risk_colors": risk_colors,
                "device_frame": ss.get("device_frame", ""),
            }

        # New dual-mode format: {"dark": {...}, "light": {...}}
        if isinstance(vi_data.get("dark"), dict):
            vi_palettes.append(_build_palette_panel(vi_data["dark"], "dark"))
        if isinstance(vi_data.get("light"), dict):
            vi_palettes.append(_build_palette_panel(vi_data["light"], "light"))
        # Legacy single-mode format: {"mode": "dark", "background_primary": ...}
        if not vi_palettes and vi_data.get("background_primary"):
            vi_palettes.append(_build_palette_panel(vi_data, vi_data.get("mode", "dark")))

    # Build screen previews: pair screenshots with app_store_prep descriptions
    screen_previews = []
    if screenshot_files and artifacts.get("app_store_prep", {}).get("screenshots"):
        ss_specs = artifacts["app_store_prep"]["screenshots"]
        for i, ss_file in enumerate(screenshot_files):
            spec = ss_specs[i] if i < len(ss_specs) else {}
            screen_previews.append({
                "file": ss_file,
                "headline": spec.get("headline", f"Screen {i+1}"),
                "feature": spec.get("feature_highlighted", ""),
                "description": spec.get("description", ""),
            })

    # Errors are "resolved" once the project has moved past review
    errors_resolved = project.errors and project.current_phase not in ("build", "review")

    # Build phase-agent data for progress bar avatars
    completed_phases = {e.phase for e in project.phase_history if e.completed_at}
    phase_agents = []
    for phase in PHASES:
        if phase == "completed":
            continue
        agent = AGENT_PERSONAS.get(phase)
        if agent:
            phase_agents.append({
                "phase": phase,
                "name": agent["name"],
                "image": agent["image"],
                "done": phase in completed_phases,
                "current": phase == project.current_phase,
            })

    # Extract tagline for display under title
    tagline = ""
    if one_pager_data:
        tagline = one_pager_data.get("tagline", "") or one_pager_data.get("description", "")

    return templates.TemplateResponse("project_detail.html", {
        "request": request,
        "project": project,
        "project_slug": slugify(project.name),
        "progress": phase_progress(project.current_phase, project.status),
        "one_pager": one_pager_data,
        "tagline": tagline,
        "research": research_data,
        "artifacts": artifacts,
        "swift_file_count": len(swift_files),
        "asset_files": [f.name for f in asset_files],
        "icon_file": icon_file,
        "screenshot_files": screenshot_files,
        "phases": PHASES,
        "phase_agents": phase_agents,
        "errors_resolved": bool(errors_resolved),
        "content_assets": content_assets,
        "screen_previews": screen_previews,
        "visual_identity": vi_data,
        "vi_palettes": vi_palettes,
        "vi_rationale": vi_rationale,
    })


@router.post("/{project_id}/reset-to-build")
async def reset_to_build(project_id: str):
    """Reset a stuck/failed project back to build phase for Kai to retry."""
    project = load_project(project_id)
    if project is None:
        project = _find_project_by_slug(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    if project.status not in ("needs_human_review", "failed", "completed"):
        raise HTTPException(status_code=400, detail="Can only reset completed, needs_human_review, or failed projects")

    project.current_phase = "build"
    project.status = "active"
    project.quality_attempts = 0
    project.flagged_for_human = False
    save_project(project)
    append_log(project.id, "build", "Human reset project back to build phase", level="info")

    return RedirectResponse(url=f"/projects/{slugify(project.name)}", status_code=303)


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
