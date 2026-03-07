"""Product Management agent (Quinn) - feature prioritization, scope control, and roadmap.

Handles:
- MVP scope definition from one-pager features
- Feature prioritization (MoSCoW method)
- Post-launch roadmap planning
- Scope creep prevention during build phase
"""

import json
import logging

from agents.base import AgentResult, BaseAgent
from config.settings import settings
from orchestrator.dispatcher import register_agent
from orchestrator.session import load_prompt_template, run_api_session

logger = logging.getLogger(__name__)


class ProductManagementAgent(BaseAgent):
    phase_name = "product_management"
    model = settings.routing_model  # Sonnet for strategic decisions

    async def execute(self) -> AgentResult:
        self.log("Quinn defining MVP scope and feature priorities")

        # Load one-pager
        op_path = settings.outputs_dir / self.project.id / "one_pager.json"
        if not op_path.exists():
            return AgentResult(success=False, error="No one-pager found. Run ideation first.")

        with open(op_path) as f:
            one_pager = json.load(f)

        # Load research data if available
        research_path = settings.outputs_dir / self.project.id / "research.json"
        research_data = {}
        if research_path.exists():
            try:
                with open(research_path) as f:
                    research_data = json.load(f)
            except (json.JSONDecodeError, IOError):
                pass

        # Load prompt template
        template = load_prompt_template("product_management")
        if not template:
            return AgentResult(success=False, error="Product management prompt not found")

        prompt = (
            template
            .replace("{one_pager_json}", json.dumps(one_pager, indent=2))
            .replace("{research_json}", json.dumps(research_data, indent=2))
        )

        self.log("Prioritizing features and defining MVP scope")

        try:
            response = await run_api_session(
                prompt=prompt,
                model=self.model,
                max_tokens=4096,
                timeout=settings.agent_routing_timeout_seconds,
            )
        except Exception as e:
            return AgentResult(success=False, error=f"Product management API call failed: {e}")

        # Parse response
        try:
            json_str = response
            if "```json" in response:
                json_str = response.split("```json")[1].split("```")[0].strip()
            elif "```" in response:
                json_str = response.split("```")[1].split("```")[0].strip()

            pm_data = json.loads(json_str)
        except (json.JSONDecodeError, IndexError):
            self.log("Failed to parse PM response", "warning")
            pm_data = {"raw_response": response}

        # Save output
        output_path = settings.outputs_dir / self.project.id / "product_plan.json"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w") as f:
            json.dump(pm_data, f, indent=2)

        mvp_features = pm_data.get("mvp_features", [])
        self.log(f"MVP scope defined: {len(mvp_features)} must-have features")

        return AgentResult(
            success=True,
            next_phase="build",
            artifacts=[str(output_path)],
        )


register_agent("product_management", ProductManagementAgent)
