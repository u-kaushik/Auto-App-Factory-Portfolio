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

        self.log_cost("Archie ideation")

        # Parse the validation response
        validation_data = self.parse_ai_json(response, expected_key="validated")
        if validation_data.get("_parse_failed"):
            validation_data["validated"] = False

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

        # --- Generate Visual Identity ---
        vi_template = load_prompt_template("visual_identity")
        if vi_template:
            self.log("Archie generating visual identity")
            vi_prompt = vi_template.replace(
                "{one_pager_json}", json.dumps(validation_data, indent=2)
            )
            try:
                vi_response = await run_api_session(
                    prompt=vi_prompt,
                    model=self.model,
                    max_tokens=2048,
                    timeout=settings.agent_routing_timeout_seconds,
                )
                vi_data = self.parse_ai_json(vi_response, expected_key="dark")
                vi_path = settings.outputs_dir / self.project.id / "visual_identity.json"
                with open(vi_path, "w") as f:
                    json.dump(vi_data, f, indent=2)
                dark_accent = vi_data.get("dark", {}).get("accent_primary", vi_data.get("accent_primary", "?"))
                self.log(f"Visual identity saved: dark+light palettes, accent {dark_accent}")
            except Exception as e:
                self.log(f"Visual identity generation failed (non-blocking): {e}", "warning")

        return AgentResult(
            success=True,
            next_phase="build",
            artifacts=[str(output_path)],
        )


register_agent("ideation", IdeationAgent)
