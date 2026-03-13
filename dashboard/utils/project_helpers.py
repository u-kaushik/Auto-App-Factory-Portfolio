"""Shared helpers for project display across dashboard routes."""

from config.settings import AGENT_PERSONAS
from orchestrator.project_manager import PHASES

# --- Constants ---

BUILDING_PHASES = frozenset({
    "research", "ideation", "build", "review", "quality_gates",
    "monetization", "app_store_prep", "promo_video", "marketing",
})

COLOR_PALETTE = [
    "bg-blue-500", "bg-green-500", "bg-orange-500", "bg-purple-500",
    "bg-pink-500", "bg-teal-500", "bg-indigo-500", "bg-red-500",
    "bg-yellow-500", "bg-cyan-500",
]

PHASE_LABELS = {
    "research": "Sola researching",
    "ideation": "Archie validating",
    "build": "Kai building",
    "review": "Iris reviewing",
    "quality_gates": "Iris checking quality",
    "monetization": "Archie pricing",
    "app_store_prep": "Echo writing listing",
    "promo_video": "Luna creating video",
    "marketing": "Echo marketing",
    "completed": "Shipped",
    "needs_human_review": "Needs review",
}


# --- Helper functions ---

def phase_progress(current_phase: str, status: str = "active") -> int:
    """Calculate progress percentage based on current phase and status."""
    if current_phase == "completed" or status == "completed":
        return 100
    if status == "needs_human_review":
        # Show progress up to quality_gates (where review happens)
        total = len(PHASES) - 1
        try:
            idx = PHASES.index("quality_gates")
            return int((idx / total) * 100)
        except ValueError:
            return 50
    total = len(PHASES) - 1  # exclude "completed"
    try:
        idx = PHASES.index(current_phase)
        return int((idx / total) * 100)
    except ValueError:
        return 0


def phase_label(phase: str) -> str:
    """Human-readable phase label."""
    return PHASE_LABELS.get(phase, phase.replace("_", " ").title())


def phase_agent(phase: str) -> dict:
    """Get the agent persona for a given phase."""
    return AGENT_PERSONAS.get(phase, AGENT_PERSONAS.get("orchestrator"))


def last_phase_status(project) -> str:
    """Get a short status string from the last phase history entry."""
    if not project.phase_history:
        return ""
    last = project.phase_history[-1]
    agent = phase_agent(last.phase)
    agent_name = agent["name"] if agent else "Agent"
    if last.completed_at:
        return f"{agent_name} finished {last.phase.replace('_', ' ')}"
    return f"{agent_name} working on {last.phase.replace('_', ' ')}"


def project_color(name: str) -> str:
    """Generate a consistent Tailwind bg color class for a project avatar."""
    idx = sum(ord(c) for c in name) % len(COLOR_PALETTE)
    return COLOR_PALETTE[idx]


def project_initials(name: str) -> str:
    """Get 2-letter initials from project name."""
    words = name.split()
    if len(words) >= 2:
        return (words[0][0] + words[1][0]).upper()
    return name[:2].upper()


def progress_color(progress: int) -> str:
    """Get Tailwind bg class for a progress bar fill."""
    if progress >= 80:
        return "bg-green-500"
    if progress >= 50:
        return "bg-blue-500"
    if progress >= 25:
        return "bg-orange-400"
    return "bg-gray-400"
