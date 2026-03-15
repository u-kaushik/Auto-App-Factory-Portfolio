"""Phase 7: App Store prep agent (Echo) - listing, screenshots, icon, onboarding.

Generates everything needed for App Store submission:
- App Store listing (name, subtitle, description, keywords)
- Screenshot descriptions for 5 screens
- Icon generation prompt for Nano Banana Pro
- 3-5 onboarding screens
"""

import json
import logging

from agents.base import AgentResult, BaseAgent
from config.settings import settings
from orchestrator.dispatcher import register_agent
from orchestrator.session import load_prompt_template, run_api_session

logger = logging.getLogger(__name__)


class AppStorePrepAgent(BaseAgent):
    phase_name = "app_store_prep"
    model = settings.routing_model  # Sonnet for copywriting

    async def execute(self) -> AgentResult:
        self.log("Echo preparing App Store submission package")

        # Load one-pager
        op_path = settings.outputs_dir / self.project.id / "one_pager.json"
        if not op_path.exists():
            return AgentResult(success=False, error="No one-pager found")

        with open(op_path) as f:
            one_pager = json.load(f)

        # Load monetization config
        mon_path = settings.outputs_dir / self.project.id / "monetization.json"
        monetization_data = {}
        if mon_path.exists():
            try:
                with open(mon_path) as f:
                    monetization_data = json.load(f)
            except (json.JSONDecodeError, IOError):
                pass

        # Load visual identity
        vi_path = settings.outputs_dir / self.project.id / "visual_identity.json"
        vi_data = {}
        if vi_path.exists():
            try:
                with open(vi_path) as f:
                    vi_data = json.load(f)
                self.log(f"Visual identity loaded: {vi_data.get('mode', '?')} mode")
            except (json.JSONDecodeError, IOError):
                pass

        # Load prompt template
        template = load_prompt_template("app_store_prep")
        if not template:
            return AgentResult(success=False, error="App store prep prompt not found")

        prompt = (
            template
            .replace("{one_pager_json}", json.dumps(one_pager, indent=2))
            .replace("{monetization_json}", json.dumps(monetization_data, indent=2))
            .replace("{visual_identity_json}", json.dumps(vi_data, indent=2) if vi_data else "(not yet generated — choose a cohesive color palette yourself)")
        )

        self.log("Generating App Store listing, screenshots, and icon")

        try:
            response = await run_api_session(
                prompt=prompt,
                model=self.model,
                max_tokens=4096,
                timeout=settings.agent_routing_timeout_seconds,
            )
        except Exception as e:
            return AgentResult(success=False, error=f"App store prep API call failed: {e}")

        self.log_cost("Echo app store prep")

        # Parse response
        prep_data = self.parse_ai_json(response, expected_key="listing")

        # Save output
        output_path = settings.outputs_dir / self.project.id / "app_store_prep.json"
        with open(output_path, "w") as f:
            json.dump(prep_data, f, indent=2)

        listing = prep_data.get("listing", {})
        screenshots = prep_data.get("screenshots", [])
        self.log(
            f"App Store package ready: "
            f"'{listing.get('app_name', 'unnamed')}' | "
            f"{len(screenshots)} screenshots | "
            f"icon prompt generated"
        )

        return AgentResult(
            success=True,
            next_phase="promo_video",
            artifacts=[str(output_path)],
        )


register_agent("app_store_prep", AppStorePrepAgent)
