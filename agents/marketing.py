"""Phase 9: Marketing agent (Echo) - autonomous content strategy with Larry integration.

Creates a 7-day launch content plan across TikTok/Instagram accounts.
Configures the Larry OpenClaw skill for autonomous posting and self-learning.
"""

import json
import logging

from agents.base import AgentResult, BaseAgent
from config.settings import settings
from orchestrator.dispatcher import register_agent
from orchestrator.session import load_prompt_template, run_api_session

logger = logging.getLogger(__name__)


class MarketingAgent(BaseAgent):
    phase_name = "marketing"
    model = settings.routing_model  # Sonnet for content strategy

    async def execute(self) -> AgentResult:
        self.log("Echo creating marketing launch plan")

        # Load one-pager
        op_path = settings.outputs_dir / self.project.id / "one_pager.json"
        if not op_path.exists():
            return AgentResult(success=False, error="No one-pager found")

        with open(op_path) as f:
            one_pager = json.load(f)

        # Load promo video config
        promo_path = settings.outputs_dir / self.project.id / "promo_video.json"
        promo_data = {}
        if promo_path.exists():
            try:
                with open(promo_path) as f:
                    promo_data = json.load(f)
            except (json.JSONDecodeError, IOError):
                pass

        # Load prompt template
        template = load_prompt_template("marketing")
        if not template:
            return AgentResult(success=False, error="Marketing prompt not found")

        prompt = (
            template
            .replace("{one_pager_json}", json.dumps(one_pager, indent=2))
            .replace("{promo_json}", json.dumps(promo_data, indent=2))
        )

        self.log("Generating 7-day launch plan and Larry skill config")

        try:
            response = await run_api_session(
                prompt=prompt,
                model=self.model,
                max_tokens=4096,
                timeout=settings.agent_routing_timeout_seconds,
            )
        except Exception as e:
            return AgentResult(success=False, error=f"Marketing API call failed: {e}")

        # Parse response
        try:
            json_str = response
            if "```json" in response:
                json_str = response.split("```json")[1].split("```")[0].strip()
            elif "```" in response:
                json_str = response.split("```")[1].split("```")[0].strip()

            marketing_data = json.loads(json_str)
        except (json.JSONDecodeError, IndexError):
            self.log("Failed to parse marketing response", "warning")
            marketing_data = {"raw_response": response}

        # Save output
        output_path = settings.outputs_dir / self.project.id / "marketing.json"
        with open(output_path, "w") as f:
            json.dump(marketing_data, f, indent=2)

        accounts = marketing_data.get("content_accounts", [])
        posts = marketing_data.get("launch_plan", [])
        self.log(
            f"Marketing plan ready: {len(posts)} posts across "
            f"{len(accounts)} content accounts | Larry config generated"
        )

        # Mark project as completed - full pipeline done!
        self.project.status = "completed"
        self.save_state()

        return AgentResult(
            success=True,
            next_phase="completed",
            artifacts=[str(output_path)],
        )


register_agent("marketing", MarketingAgent)
