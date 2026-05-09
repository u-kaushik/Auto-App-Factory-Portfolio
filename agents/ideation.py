"""Phase 2: Architecture agent (Archie) - produces the app blueprint from validated research.

Archie receives revenue-validated research from Sola and produces the
complete technical blueprint including monetization/paywall strategy.
Sola handles the go/no-go revenue gate; Archie handles HOW to build.
"""

import json
import logging

from agents.base import AgentResult, BaseAgent
from config.settings import settings
from orchestrator.dispatcher import register_agent
from orchestrator.session import load_prompt_template, run_api_session

logger = logging.getLogger(__name__)


class IdeationAgent(BaseAgent):
    phase_name = "ideation"
    model = settings.routing_model

    async def execute(self) -> AgentResult:
        self.log("Archie starting app architecture blueprint")

        # Load research output (already revenue-validated by Sola)
        research_path = settings.outputs_dir / self.project.id / "research.json"
        if not research_path.exists():
            return AgentResult(
                success=False,
                error="No research output found. Run research phase first.",
            )

        with open(research_path) as f:
            research_data = json.load(f)

        teardown_path = settings.outputs_dir / self.project.id / "teardown.json"
        teardown_data = {}
        if teardown_path.exists():
            with open(teardown_path) as f:
                teardown_data = json.load(f)

        research_json = json.dumps(research_data, indent=2)
        teardown_json = json.dumps(teardown_data, indent=2)

        # Load and fill the prompt template
        template = load_prompt_template("ideation")
        if not template:
            return AgentResult(
                success=False,
                error="Ideation prompt template not found",
            )

        prompt = (
            template
            .replace("{research_json}", research_json)
            .replace("{teardown_json}", teardown_json)
        )

        self.log("Designing app architecture, paywall strategy, and technical spec")

        try:
            response = await run_api_session(
                prompt=prompt,
                model=self.model,
                max_tokens=4096,
                timeout=settings.agent_routing_timeout_seconds,
            )
        except Exception as e:
            return AgentResult(success=False, error=f"API call failed: {e}")

        self.log_cost("Archie architecture")

        # Parse the blueprint response
        blueprint = self.parse_ai_json(response, expected_key="app_name")

        # Save the one-pager / blueprint
        output_path = settings.outputs_dir / self.project.id / "one_pager.json"
        with open(output_path, "w") as f:
            json.dump(blueprint, f, indent=2)

        # Also save monetization data separately (downstream agents expect monetization.json)
        monetization = blueprint.get("monetization", {})
        if monetization:
            mon_path = settings.outputs_dir / self.project.id / "monetization.json"
            # Flatten into the format Penny used to produce
            mon_data = {
                "strategy": monetization.get("strategy", "free_trial_7day"),
                "pricing": monetization.get("pricing", {}),
                "product_ids": monetization.get("product_ids", {}),
                "paywall_trigger": monetization.get("paywall_trigger", "after_onboarding"),
                "free_features": monetization.get("free_features", []),
                "premium_features": monetization.get("premium_features", []),
                "onboarding_screens": monetization.get("onboarding_screens", []),
            }
            with open(mon_path, "w") as f:
                json.dump(mon_data, f, indent=2)
            self.log(f"Monetization: {mon_data.get('strategy')} | Paywall: {mon_data.get('paywall_trigger')}")

        # Update project state
        from orchestrator.project_manager import OnePager

        one_pager = self.project.one_pager or OnePager()
        one_pager.research_findings = json.dumps({
            "research": research_data,
            "teardown": teardown_data,
        })

        if isinstance(blueprint, dict):
            app_name = blueprint.get("app_name", self.project.name)
            self.project.name = app_name

            one_pager.pain_points = blueprint.get("pain_points_addressed", one_pager.pain_points)
            one_pager.target_user = blueprint.get("target_user", one_pager.target_user)
            one_pager.monetization_strategy = monetization.get("strategy", "")
            one_pager.app_name_suggestions = [app_name]

            features = blueprint.get("core_features", [])
            one_pager.features = [
                f.get("name", str(f)) if isinstance(f, dict) else str(f)
                for f in features
            ]

            killer = blueprint.get("killer_feature", "")
            if killer:
                self.log(f"Killer feature: {killer}")

        self.project.one_pager = one_pager
        self.save_state()
        self.log(f"Blueprint ready: {self.project.name}")

        return AgentResult(
            success=True,
            next_phase="visual_identity",
            artifacts=[str(output_path)],
        )


register_agent("ideation", IdeationAgent)
