"""Project state CRUD with atomic writes, queue management, and max-project enforcement."""

import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from filelock import FileLock
from pydantic import BaseModel, Field

from config.settings import settings


class PhaseHistoryEntry(BaseModel):
    phase: str
    started_at: str
    completed_at: Optional[str] = None
    agent_model: Optional[str] = None
    output_ref: Optional[str] = None


class OnePager(BaseModel):
    research_findings: str = ""
    pain_points: list[str] = Field(default_factory=list)
    target_user: str = ""
    features: list[str] = Field(default_factory=list)
    monetization_strategy: str = ""
    technical_feasibility: str = ""
    app_name_suggestions: list[str] = Field(default_factory=list)
    competitive_landscape: str = ""


class LogEntry(BaseModel):
    timestamp: str
    phase: str
    level: str = "info"
    message: str


class ProjectState(BaseModel):
    id: str
    name: str
    created_at: str
    updated_at: str
    current_phase: str = "research"
    status: str = "active"  # active, completed, failed, needs_human_review
    phase_history: list[PhaseHistoryEntry] = Field(default_factory=list)
    quality_score: Optional[float] = None
    quality_attempts: int = 0
    flagged_for_human: bool = False
    one_pager: Optional[OnePager] = None
    errors: list[str] = Field(default_factory=list)
    logs: list[LogEntry] = Field(default_factory=list)
    assets: dict[str, str] = Field(default_factory=dict)  # name -> relative path


# Phase ordering
PHASES = [
    "research",
    "ideation",
    "visual_identity",
    "validation",
    "build",
    "review",
    "monetization",
    "app_store_prep",
    "promo_video",
    "marketing",
    "content_production",
    "completed",
]

VALID_TRANSITIONS: dict[str, list[str]] = {
    "research": ["ideation"],
    "ideation": ["visual_identity"],
    "visual_identity": ["validation"],
    "validation": ["build", "needs_human_review", "failed"],
    "build": ["review"],
    "review": ["monetization", "build", "needs_human_review"],
    "monetization": ["app_store_prep"],
    "app_store_prep": ["promo_video"],
    "promo_video": ["marketing"],
    "marketing": ["content_production"],
    "content_production": ["completed"],
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _project_path(project_id: str) -> Path:
    return settings.projects_dir / f"{project_id}.json"


def _lock_path(project_id: str) -> Path:
    return settings.locks_dir / f"{project_id}.lock"


def _ensure_dirs() -> None:
    settings.projects_dir.mkdir(parents=True, exist_ok=True)
    settings.locks_dir.mkdir(parents=True, exist_ok=True)
    settings.outputs_dir.mkdir(parents=True, exist_ok=True)


def create_project(name: str, idea_summary: str = "") -> ProjectState:
    """Create a new project and write its initial state file."""
    _ensure_dirs()
    now = _now_iso()
    project_id = f"prj_{datetime.now(timezone.utc).strftime('%Y%m%d')}_{uuid.uuid4().hex[:6]}"

    project = ProjectState(
        id=project_id,
        name=name,
        created_at=now,
        updated_at=now,
        current_phase="research",
        status="active",
        phase_history=[
            PhaseHistoryEntry(phase="research", started_at=now)
        ],
    )

    if idea_summary:
        project.one_pager = OnePager(research_findings=idea_summary)

    save_project(project)

    # Create output directory for this project
    (settings.outputs_dir / project_id).mkdir(parents=True, exist_ok=True)
    (settings.outputs_dir / project_id / "app").mkdir(exist_ok=True)

    return project


def load_project(project_id: str) -> Optional[ProjectState]:
    """Load a project state from its JSON file."""
    path = _project_path(project_id)
    if not path.exists():
        return None
    with open(path) as f:
        data = json.load(f)
    return ProjectState(**data)


def save_project(project: ProjectState) -> None:
    """Atomically write project state (write to tmp, then rename)."""
    _ensure_dirs()
    project.updated_at = _now_iso()
    path = _project_path(project.id)
    tmp_path = path.with_suffix(".tmp")

    with open(tmp_path, "w") as f:
        json.dump(project.model_dump(), f, indent=2)

    os.replace(str(tmp_path), str(path))


def list_projects(status: Optional[str] = None) -> list[ProjectState]:
    """List all projects, optionally filtered by status."""
    _ensure_dirs()
    projects = []
    for path in settings.projects_dir.glob("*.json"):
        try:
            with open(path) as f:
                data = json.load(f)
            p = ProjectState(**data)
            if status is None or p.status == status:
                projects.append(p)
        except (json.JSONDecodeError, ValueError):
            continue
    return sorted(projects, key=lambda p: p.created_at)


def list_active_projects() -> list[ProjectState]:
    """List all active projects."""
    return list_projects(status="active")


def transition_phase(project_id: str, next_phase: str) -> ProjectState:
    """Transition a project to the next phase with validation."""
    with FileLock(_lock_path(project_id)):
        project = load_project(project_id)
        if project is None:
            raise ValueError(f"Project {project_id} not found")

        current = project.current_phase
        valid = VALID_TRANSITIONS.get(current, [])
        if next_phase not in valid:
            raise ValueError(
                f"Invalid transition: {current} -> {next_phase}. Valid: {valid}"
            )

        # Complete current phase in history
        for entry in reversed(project.phase_history):
            if entry.phase == current and entry.completed_at is None:
                entry.completed_at = _now_iso()
                break

        # Start new phase
        project.current_phase = next_phase
        if next_phase != "completed":
            project.phase_history.append(
                PhaseHistoryEntry(phase=next_phase, started_at=_now_iso())
            )

        if next_phase == "completed":
            project.status = "completed"
        elif next_phase == "needs_human_review":
            project.status = "needs_human_review"
            project.flagged_for_human = True
        elif next_phase == "failed":
            project.status = "failed"

        save_project(project)
        return project


def fail_quality_gate(
    project_id: str, score: float, reasons: list[str]
) -> str:
    """Handle a quality gate failure with RALP logic.

    Records the attempt and errors, but does NOT change current_phase.
    Returns the desired next phase so the dispatcher can call transition_phase().
    """
    with FileLock(_lock_path(project_id)):
        project = load_project(project_id)
        if project is None:
            raise ValueError(f"Project {project_id} not found")

        project.quality_score = score
        project.quality_attempts += 1
        project.errors.extend(reasons)

        if project.quality_attempts >= settings.quality_gate_max_attempts:
            next_phase = "needs_human_review"
        else:
            next_phase = "build"

        save_project(project)
        return next_phase


def append_log(
    project_id: str, phase: str, message: str, level: str = "info",
    cost_usd: float = 0.0, tokens_in: int = 0, tokens_out: int = 0,
) -> None:
    """Add a log entry to the project state and the global activity feed."""
    with FileLock(_lock_path(project_id)):
        project = load_project(project_id)
        if project is None:
            return

        entry = LogEntry(
            timestamp=_now_iso(),
            phase=phase,
            level=level,
            message=message,
        )
        project.logs.append(entry)
        # Keep last 100 entries
        if len(project.logs) > 100:
            project.logs = project.logs[-100:]

        project_name = project.name
        save_project(project)

    # Also write to global activity.jsonl so the WebSocket feed picks it up
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    activity_entry = {
        "ts": _now_iso(),
        "project_id": project_id,
        "project_name": project_name,
        "phase": phase,
        "event": level,
        "message": message,
    }
    if cost_usd > 0:
        activity_entry["cost_usd"] = round(cost_usd, 6)
        activity_entry["tokens_in"] = tokens_in
        activity_entry["tokens_out"] = tokens_out
    with open(settings.activity_log, "a") as f:
        f.write(json.dumps(activity_entry) + "\n")


def active_count() -> int:
    """Count active projects."""
    return len(list_active_projects())


# --- Queue management ---

def load_queue() -> list[dict]:
    """Load the idea queue."""
    _ensure_dirs()
    if not settings.queue_file.exists():
        return []
    with open(settings.queue_file) as f:
        return json.load(f)


def save_queue(queue: list[dict]) -> None:
    """Save the idea queue atomically."""
    _ensure_dirs()
    tmp = settings.queue_file.with_suffix(".tmp")
    with open(tmp, "w") as f:
        json.dump(queue, f, indent=2)
    os.replace(str(tmp), str(settings.queue_file))


def add_to_queue(name: str, idea_summary: str) -> None:
    """Add an idea to the queue."""
    queue = load_queue()
    queue.append({
        "name": name,
        "idea_summary": idea_summary,
        "added_at": _now_iso(),
    })
    save_queue(queue)


def promote_from_queue() -> Optional[ProjectState]:
    """Promote the next idea from queue to an active project if capacity allows."""
    if active_count() >= settings.max_active_projects:
        return None

    queue = load_queue()
    if not queue:
        return None

    idea = queue.pop(0)
    save_queue(queue)

    return create_project(
        name=idea["name"],
        idea_summary=idea.get("idea_summary", ""),
    )
