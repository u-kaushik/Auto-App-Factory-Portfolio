"""Dashboard shared utilities."""

from dashboard.utils.project_helpers import (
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
    COLOR_PALETTE,
    PHASE_LABELS,
    STATUS_LABELS,
)
from dashboard.utils.validation import weekend_validation_benchmark

__all__ = [
    "phase_progress",
    "phase_label",
    "phase_agent",
    "last_phase_status",
    "project_color",
    "project_initials",
    "progress_color",
    "prettify",
    "slugify",
    "BUILDING_PHASES",
    "COLOR_PALETTE",
    "PHASE_LABELS",
    "STATUS_LABELS",
    "weekend_validation_benchmark",
]
