"""Phase 8: Promo video generation. (STUB)"""

import logging

from agents.base import AgentResult, BaseAgent
from orchestrator.dispatcher import register_agent

logger = logging.getLogger(__name__)


class PromoVideoAgent(BaseAgent):
    phase_name = "promo_video"

    async def execute(self) -> AgentResult:
        self.log("Promo video agent not yet implemented", "warning")
        return AgentResult(success=False, error="Promo video agent not yet implemented")


register_agent("promo_video", PromoVideoAgent)
