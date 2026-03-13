"""Abstract base class for all sub-agents and the AgentResult dataclass."""

import asyncio
import json
import logging
import re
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

    def log_cost(self, label: str = "API call") -> None:
        """Log token usage and cost from the most recent API call."""
        from orchestrator.session import get_last_usage
        usage = get_last_usage()
        if usage.input_tokens > 0 or usage.output_tokens > 0:
            msg = (
                f"{label} [{usage.model}]: "
                f"{usage.input_tokens:,}in + {usage.output_tokens:,}out = ${usage.cost_usd:.4f}"
            )
            append_log(
                self.project_id, self.phase_name, msg, "info",
                cost_usd=usage.cost_usd,
                tokens_in=usage.input_tokens,
                tokens_out=usage.output_tokens,
            )
            logger.info(f"[{self.project_id}] [{self.phase_name}] {msg}")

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

    def parse_ai_json(self, response: str, expected_key: Optional[str] = None) -> dict:
        """Parse a JSON response from an AI model with robust fallbacks.

        Tries in order:
        1. Code fence extraction (```json ... ```)
        2. Direct JSON parse
        3. Regex extraction for largest JSON object
        Returns a dict. If all parsing fails, returns a dict with
        `_parse_failed: True` and `raw_response` (truncated).
        """
        # Try code fence extraction first
        json_str = response
        try:
            if "```json" in response:
                json_str = response.split("```json")[1].split("```")[0].strip()
            elif "```" in response:
                json_str = response.split("```")[1].split("```")[0].strip()
            return json.loads(json_str)
        except (json.JSONDecodeError, IndexError):
            pass

        # Try regex extraction for JSON object
        if expected_key:
            pattern = r'\{[\s\S]*"' + re.escape(expected_key) + r'"[\s\S]*\}'
            match = re.search(pattern, response)
            if match:
                try:
                    return json.loads(match.group())
                except json.JSONDecodeError:
                    pass

        # Last resort: find outermost braces
        start = response.find("{")
        end = response.rfind("}")
        if start != -1 and end > start:
            try:
                return json.loads(response[start:end + 1])
            except json.JSONDecodeError:
                pass

        # All parsing failed
        self.log(f"Failed to parse AI response as JSON ({len(response)} chars)", "warning")
        return {
            "_parse_failed": True,
            "raw_response": response[:2000],
        }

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
