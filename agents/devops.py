"""DevOps agent (Dash) - CI/CD pipeline, TestFlight deployment, and infrastructure.

Handles:
- Xcode project validation and build checks
- TestFlight upload preparation
- App signing and provisioning profile verification
- Deployment pipeline configuration
"""

import json
import logging

from agents.base import AgentResult, BaseAgent
from config.settings import settings
from orchestrator.dispatcher import register_agent
from orchestrator.session import load_prompt_template, run_api_session

logger = logging.getLogger(__name__)


class DevOpsAgent(BaseAgent):
    phase_name = "devops"
    model = settings.routing_model  # Sonnet for fast infra decisions

    async def execute(self) -> AgentResult:
        self.log("Dash preparing deployment pipeline")

        # Load build metadata
        build_meta_path = settings.outputs_dir / self.project.id / "build_meta.json"
        if not build_meta_path.exists():
            return AgentResult(success=False, error="No build metadata found. Run build first.")

        with open(build_meta_path) as f:
            build_meta = json.load(f)

        # Load one-pager for app identity
        op_path = settings.outputs_dir / self.project.id / "one_pager.json"
        one_pager = {}
        if op_path.exists():
            with open(op_path) as f:
                one_pager = json.load(f)

        # Load prompt template
        template = load_prompt_template("devops")
        if not template:
            return AgentResult(success=False, error="DevOps prompt not found")

        prompt = (
            template
            .replace("{build_meta_json}", json.dumps(build_meta, indent=2))
            .replace("{one_pager_json}", json.dumps(one_pager, indent=2))
        )

        self.log("Generating CI/CD pipeline and TestFlight config")

        try:
            response = await run_api_session(
                prompt=prompt,
                model=self.model,
                max_tokens=4096,
                timeout=settings.agent_routing_timeout_seconds,
            )
        except Exception as e:
            return AgentResult(success=False, error=f"DevOps API call failed: {e}")

        # Parse response
        try:
            json_str = response
            if "```json" in response:
                json_str = response.split("```json")[1].split("```")[0].strip()
            elif "```" in response:
                json_str = response.split("```")[1].split("```")[0].strip()

            devops_data = json.loads(json_str)
        except (json.JSONDecodeError, IndexError):
            self.log("Failed to parse DevOps response", "warning")
            devops_data = {"raw_response": response}

        # Save output
        output_path = settings.outputs_dir / self.project.id / "devops.json"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w") as f:
            json.dump(devops_data, f, indent=2)

        self.log(f"Deployment pipeline configured: {devops_data.get('pipeline_type', 'standard')}")

        return AgentResult(
            success=True,
            next_phase="marketing",
            artifacts=[str(output_path)],
        )


register_agent("devops", DevOpsAgent)
