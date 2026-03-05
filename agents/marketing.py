"""Phase 9: Marketing - TikTok/Instagram content. (STUB)"""

import logging

from agents.base import AgentResult, BaseAgent
from orchestrator.dispatcher import register_agent

logger = logging.getLogger(__name__)


class MarketingAgent(BaseAgent):
    phase_name = "marketing"

    async def execute(self) -> AgentResult:
        self.log("Marketing agent not yet implemented", "warning")
        return AgentResult(success=False, error="Marketing agent not yet implemented")


register_agent("marketing", MarketingAgent)
