"""Phase 3: Builder agent - Opus builds the Swift/SwiftUI app. (STUB)"""

import logging

from agents.base import AgentResult, BaseAgent
from orchestrator.dispatcher import register_agent

logger = logging.getLogger(__name__)


class BuilderAgent(BaseAgent):
    phase_name = "build"

    async def execute(self) -> AgentResult:
        self.log("Builder agent not yet implemented", "warning")
        return AgentResult(success=False, error="Builder agent not yet implemented")


register_agent("build", BuilderAgent)
