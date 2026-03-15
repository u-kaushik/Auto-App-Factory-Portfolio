"""Phase 6: Finance/Monetization agent (Penny) - Apple StoreKit strategy configuration.

Uses Apple StoreKit 2 ONLY (not Stripe). Picks between:
- free_trial_7day (6x better conversion)
- premium_limit (usage-gated)
- one_time_purchase (simple tools)
"""

import json
import logging

from agents.base import AgentResult, BaseAgent
from config.settings import settings
from orchestrator.dispatcher import register_agent
from orchestrator.session import load_prompt_template, run_api_session

logger = logging.getLogger(__name__)


class FinanceAgent(BaseAgent):
    phase_name = "monetization"
    model = settings.routing_model  # Sonnet for fast decision-making

    async def execute(self) -> AgentResult:
        self.log("Penny configuring monetization strategy")

        # Load one-pager
        op_path = settings.outputs_dir / self.project.id / "one_pager.json"
        if not op_path.exists():
            return AgentResult(success=False, error="No one-pager found")

        with open(op_path) as f:
            one_pager = json.load(f)

        # Load prompt template
        template = load_prompt_template("monetization")
        if not template:
            return AgentResult(success=False, error="Monetization prompt not found")

        prompt = template.replace("{one_pager_json}", json.dumps(one_pager, indent=2))

        self.log("Analyzing app for optimal StoreKit pricing strategy")

        try:
            response = await run_api_session(
                prompt=prompt,
                model=self.model,
                max_tokens=4096,
                timeout=settings.agent_routing_timeout_seconds,
            )
        except Exception as e:
            return AgentResult(success=False, error=f"Monetization API call failed: {e}")

        self.log_cost("Penny monetization")

        # Parse response
        monetization_data = self.parse_ai_json(response, expected_key="strategy")
        if monetization_data.get("_parse_failed"):
            monetization_data["strategy"] = "free_trial_7day"  # safe default

        # Save monetization output
        output_path = settings.outputs_dir / self.project.id / "monetization.json"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w") as f:
            json.dump(monetization_data, f, indent=2)

        strategy = monetization_data.get("strategy", "unknown")
        self.log(f"Monetization configured: {strategy}")

        return AgentResult(
            success=True,
            next_phase="visual_identity",
            artifacts=[str(output_path)],
        )


register_agent("monetization", FinanceAgent)
