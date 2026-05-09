"""Rapid validation agent - packages the app concept for a weekend presell test."""

import json

from agents.base import AgentResult, BaseAgent
from config.settings import settings
from dashboard.utils.validation import weekend_validation_benchmark
from orchestrator.dispatcher import register_agent
from orchestrator.session import load_prompt_template, run_api_session


class ValidationAgent(BaseAgent):
    phase_name = "validation"
    model = settings.routing_model

    async def execute(self) -> AgentResult:
        self.log("Preparing rapid B2C presell validation plan from product and visual identity")

        research_path = settings.outputs_dir / self.project.id / "research.json"
        if not research_path.exists():
            return AgentResult(
                success=False,
                error="No research output found. Run research phase first.",
            )

        with open(research_path) as f:
            research_data = json.load(f)

        one_pager_path = settings.outputs_dir / self.project.id / "one_pager.json"
        if not one_pager_path.exists():
            return AgentResult(
                success=False,
                error="No one-pager found. Run ideation phase first.",
            )
        with open(one_pager_path) as f:
            one_pager_data = json.load(f)

        visual_identity_path = settings.outputs_dir / self.project.id / "visual_identity.json"
        if not visual_identity_path.exists():
            return AgentResult(
                success=False,
                error="No visual identity found. Run visual identity phase first.",
            )
        with open(visual_identity_path) as f:
            visual_identity_data = json.load(f)

        template = load_prompt_template("validation")
        if not template:
            return AgentResult(
                success=False,
                error="Validation prompt template not found",
            )

        benchmark = weekend_validation_benchmark()
        prompt = (
            template
            .replace("{project_name}", self.project.name)
            .replace("{research_json}", json.dumps(research_data, indent=2))
            .replace("{one_pager_json}", json.dumps(one_pager_data, indent=2))
            .replace("{visual_identity_json}", json.dumps(visual_identity_data, indent=2))
            .replace("{benchmark_json}", json.dumps(benchmark, indent=2))
        )

        try:
            response = await self.run_with_heartbeat(
                run_api_session(
                    prompt=prompt,
                    model=self.model,
                    max_tokens=3072,
                    timeout=settings.agent_routing_timeout_seconds,
                ),
                message="Drafting weekend validation gate",
            )
        except Exception as e:
            return AgentResult(success=False, error=f"API call failed: {e}")

        self.log_cost("Rapid validation")
        validation_data = self.parse_ai_json(response, expected_key="validation_plan")
        validation_data.setdefault("benchmark", benchmark)

        output_path = settings.outputs_dir / self.project.id / "validation.json"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w") as f:
            json.dump(validation_data, f, indent=2)

        self.log("Validation plan ready - handing off to Kai for build")

        return AgentResult(
            success=True,
            next_phase="build",
            artifacts=[str(output_path)],
        )


register_agent("validation", ValidationAgent)
