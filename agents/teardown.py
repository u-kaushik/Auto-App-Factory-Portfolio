"""Competitor teardown agent - deconstructs revenue-proven apps before ideation."""

import json

from agents.base import AgentResult, BaseAgent
from config.settings import settings
from orchestrator.dispatcher import register_agent
from orchestrator.session import load_prompt_template, run_research_session


class TeardownAgent(BaseAgent):
    phase_name = "teardown"
    model = settings.routing_model

    async def execute(self) -> AgentResult:
        self.log("Starting competitor teardown for revenue-proven app pattern")

        research_path = settings.outputs_dir / self.project.id / "research.json"
        if not research_path.exists():
            return AgentResult(
                success=False,
                error="No research output found. Run research phase first.",
            )

        with open(research_path) as f:
            research_data = json.load(f)

        template = load_prompt_template("teardown")
        if not template:
            return AgentResult(
                success=False,
                error="Teardown prompt template not found",
            )

        prompt = (
            template
            .replace("{project_name}", self.project.name)
            .replace("{research_json}", json.dumps(research_data, indent=2))
        )

        try:
            response = await self.run_with_heartbeat(
                run_research_session(
                    prompt=prompt,
                    model=self.model,
                    max_tokens=4096,
                    timeout=settings.agent_routing_timeout_seconds,
                    max_searches=8,
                ),
                message="Deconstructing competitor listing, reviews, pricing, and positioning",
            )
        except Exception as e:
            return AgentResult(success=False, error=f"Teardown failed: {e}")

        self.log_cost("Competitor teardown")
        teardown_data = self.parse_ai_json(response, expected_key="teardown")

        output_path = settings.outputs_dir / self.project.id / "teardown.json"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w") as f:
            json.dump(teardown_data, f, indent=2)

        target = teardown_data.get("target_app", {}) if isinstance(teardown_data, dict) else {}
        app_name = target.get("name", "target app") if isinstance(target, dict) else "target app"
        self.log(f"Teardown ready for {app_name} - handing off to Archie for variant blueprint")

        return AgentResult(
            success=True,
            next_phase="ideation",
            artifacts=[str(output_path)],
        )


register_agent("teardown", TeardownAgent)
