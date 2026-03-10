"""Abstract base class for all sub-agents and the AgentResult dataclass."""

import asyncio
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Awaitable, Optional, TypeVar

T = TypeVar("T")

from orchestrator.project_manager import ProjectState, append_log, load_project, save_project

logger = logging.getLogger(__name__)


@dataclass
class AgentResult:
    success: bool
    next_phase: Optional[str] = None
    error: Optional[str] = None
    artifacts: list[str] = field(default_factory=list)


class BaseAgent(ABC):
    """Base class all phase agents inherit from.

    Each agent reads the project state, does its work (usually via an AI session),
    updates the state, and returns an AgentResult.
    """

    phase_name: str = "unknown"
    model: str = "claude-sonnet-4-6"

    def __init__(self, project: ProjectState):
        self.project = project
        self.project_id = project.id

    def refresh_state(self) -> ProjectState:
        """Reload project state from disk."""
        updated = load_project(self.project_id)
        if updated:
            self.project = updated
        return self.project

    def save_state(self) -> None:
        """Write current project state to disk."""
        save_project(self.project)

    def log(self, message: str, level: str = "info") -> None:
        """Append a log entry to the project."""
        append_log(self.project_id, self.phase_name, message, level)
        getattr(logger, level, logger.info)(
            f"[{self.project_id}] [{self.phase_name}] {message}"
        )

    async def run_with_heartbeat(
        self,
        coro: Awaitable[T],
        message: str = "Still working...",
        interval: int = 10,
    ) -> T:
        """Run a coroutine while logging a heartbeat every `interval` seconds."""
        async def _heartbeat():
            elapsed = 0
            while True:
                await asyncio.sleep(interval)
                elapsed += interval
                self.log(f"{message} ({elapsed}s elapsed...)")

        heartbeat = asyncio.create_task(_heartbeat())
        try:
            return await coro
        finally:
            heartbeat.cancel()
            try:
                await heartbeat
            except asyncio.CancelledError:
                pass

    @abstractmethod
    async def execute(self) -> AgentResult:
        """Do the work for this phase. Returns success/failure + next phase.

        Implementations should:
        1. Read any needed context from self.project and output files
        2. Call the AI session (API or CLI) to do the work
        3. Write artifacts to outputs/{project_id}/
        4. Update self.project state as needed
        5. Return AgentResult with success and next_phase
        """
        ...
