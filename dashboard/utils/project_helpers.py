"""Shared helpers for project display across dashboard routes."""

from config.settings import AGENT_PERSONAS
from orchestrator.project_manager import PHASES

# --- Constants ---

BUILDING_PHASES = frozenset(
    ["research", "validation", "ideation", "build", "review",
     "monetization", "visual_identity", "app_store_prep", "marketing",
     "promo_video", "content_production"]
)

COLOR_PALETTE = [
    "bg-blue-500", "bg-green-500", "bg-orange-500", "bg-purple-500",
    "bg-pink-500", "bg-teal-500", "bg-indigo-500", "bg-red-500",
    "bg-yellow-500", "bg-cyan-500",
]

PHASE_LABELS = {
    "research": "Sola researching",
    "validation": "Val validating",
    "ideation": "Archie validating",
    "build": "Kai building",
    "review": "Iris reviewing",
    "monetization": "Penny pricing",
    "visual_identity": "Luna designing identity",
    "app_store_prep": "Echo writing listing + assets",
    "promo_video": "Grace producing video",
    "marketing": "Echo marketing",
    "content_production": "Luna producing content",
    "completed": "Shipped",
    "needs_human_review": "Needs review",
}


# --- Helper functions ---

def phase_progress(current_phase: str, status: str = "active") -> int:
    """Calculate progress percentage based on current phase and status."""
    if current_phase == "completed" or status == "completed":
        return 100
    if status == "needs_human_review":
        # Show progress up to review (where RALP decision happens)
        total = len(PHASES) - 1
        try:
            idx = PHASES.index("review")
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
    phase_text = prettify(last.phase).lower()
    if last.completed_at:
        return f"{agent_name} finished {phase_text}"
    return f"{agent_name} working on {phase_text}"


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


def prettify(text: str) -> str:
    """Convert snake_case or dash-separated text to Title Case.

    Only applies title-case to short code-style labels (containing _ or -).
    Leaves longer natural-language text unchanged aside from replacing
    underscores and dashes with spaces.

    E.g. 'freemium_with_premium' -> 'Freemium With Premium'
         'free_trial_7day' -> 'Free Trial 7 Day'
         'premium-limit' -> 'Premium Limit'
         'A full sentence stays as-is.' -> 'A full sentence stays as-is.'
    """
    import re

    if not text:
        return text
    has_separators = "_" in text or (
        "-" in text and " " not in text  # dash in a code label, not prose
    )
    if has_separators:
        result = text.replace("_", " ").replace("-", " ").title()
        # Insert space between digits and letters: "7Day" -> "7 Day"
        result = re.sub(r"(\d)([A-Za-z])", r"\1 \2", result)
        return result
    # Always capitalize first letter for single-word labels like "research"
    return text[0].upper() + text[1:] if len(text) > 1 else text.upper()


STATUS_LABELS = {
    "active": "Active",
    "completed": "Shipped",
    "needs_human_review": "Needs Review",
    "failed": "Failed",
}


def slugify(name: str) -> str:
    """Convert a project name to a URL-safe slug. E.g. 'ClauseGuard' -> 'clauseguard'."""
    import re

    slug = name.lower().strip()
    slug = re.sub(r"[^a-z0-9]+", "-", slug)
    return slug.strip("-")
