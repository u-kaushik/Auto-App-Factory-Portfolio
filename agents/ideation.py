"""Phase 2: Ideation & validation agent (Archie) - validates research and produces a one-pager."""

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
        self.log("Archie starting idea validation")

        # Load research output
        research_path = settings.outputs_dir / self.project.id / "research.json"
        if not research_path.exists():
            return AgentResult(
                success=False,
                error="No research output found. Run research phase first.",
            )

        with open(research_path) as f:
            research_data = json.load(f)

        research_json = json.dumps(research_data, indent=2)

        # Load and fill the prompt template
        template = load_prompt_template("ideation")
        if not template:
            return AgentResult(
                success=False,
                error="Ideation prompt template not found",
            )

        prompt = template.replace("{research_json}", research_json)

        self.log("Validating idea and generating one-pager")

        try:
            response = await run_api_session(
                prompt=prompt,
                model=self.model,
                max_tokens=4096,
                timeout=settings.agent_routing_timeout_seconds,
            )
        except Exception as e:
            return AgentResult(success=False, error=f"API call failed: {e}")

        # Parse the validation response
        try:
            json_str = response
            if "```json" in response:
                json_str = response.split("```json")[1].split("```")[0].strip()
            elif "```" in response:
                json_str = response.split("```")[1].split("```")[0].strip()

            validation_data = json.loads(json_str)
        except (json.JSONDecodeError, IndexError):
            self.log("Failed to parse validation response as JSON", "warning")
            validation_data = {"raw_response": response, "validated": False}

        # Save one-pager output
        output_path = settings.outputs_dir / self.project.id / "one_pager.json"
        with open(output_path, "w") as f:
            json.dump(validation_data, f, indent=2)

        # Check if the idea was validated
        validated = validation_data.get("validated", False)
        if not validated:
            reason = validation_data.get("rejection_reason", "Idea did not pass validation")
            self.log(f"Idea rejected: {reason}", "warning")
            self.project.errors.append(f"Idea rejected: {reason}")
            self.project.status = "failed"
            self.save_state()
            return AgentResult(
                success=False,
                error=f"Idea rejected: {reason}",
            )

        # Update project state with validated one-pager
        from orchestrator.project_manager import OnePager

        one_pager = self.project.one_pager or OnePager()
        one_pager.research_findings = json.dumps(research_data)

        if isinstance(validation_data, dict):
            # Update the project name to the validated app name
            app_name = validation_data.get("app_name", self.project.name)
            self.project.name = app_name

            one_pager.pain_points = validation_data.get("pain_points_addressed", one_pager.pain_points)
            one_pager.target_user = validation_data.get("target_user", one_pager.target_user)
            one_pager.monetization_strategy = validation_data.get("monetization_strategy", "")
            one_pager.app_name_suggestions = [app_name]

            features = validation_data.get("core_features", [])
            one_pager.features = [
                f.get("name", str(f)) if isinstance(f, dict) else str(f)
                for f in features
            ]

        self.project.one_pager = one_pager
        self.save_state()
        self.log(f"Idea validated: {self.project.name}")

        return AgentResult(
            success=True,
            next_phase="build",
            artifacts=[str(output_path)],
        )


register_agent("ideation", IdeationAgent)
