"""Optional: Promo video agent (Grace) - generates video script only.

NOT part of the default pipeline. Invoke manually when you want a promo video
for App Store preview or TikTok/Instagram Reels.

Icon + screenshot generation is handled by Echo (app_store_prep).
"""

import json
import logging

from agents.base import AgentResult, BaseAgent
from config.settings import settings
from orchestrator.dispatcher import register_agent
from orchestrator.session import load_prompt_template, run_api_session

logger = logging.getLogger(__name__)


class PromoVideoAgent(BaseAgent):
    phase_name = "promo_video"
    model = settings.routing_model  # Sonnet for creative direction

    async def execute(self) -> AgentResult:
        self.log("Grace creating promo video script")

        # Load one-pager
        op_path = settings.outputs_dir / self.project.id / "one_pager.json"
        if not op_path.exists():
            return AgentResult(success=False, error="No one-pager found")

        with open(op_path) as f:
            one_pager = json.load(f)

        # Load app store listing
        listing_path = settings.outputs_dir / self.project.id / "app_store_prep.json"
        listing_data = {}
        if listing_path.exists():
            try:
                with open(listing_path) as f:
                    listing_data = json.load(f)
            except (json.JSONDecodeError, IOError):
                pass

        # Load prompt template
        template = load_prompt_template("promo_video")
        if not template:
            return AgentResult(success=False, error="Promo video prompt not found")

        # Inject TikTok trend intelligence
        try:
            from trend_spy.echo_bridge import get_trend_context_for_echo
            trend_context = get_trend_context_for_echo()
        except Exception:
            trend_context = ""

        prompt = (
            template
            .replace("{one_pager_json}", json.dumps(one_pager, indent=2))
            .replace("{listing_json}", json.dumps(listing_data, indent=2))
            .replace("{trend_context}", trend_context)
        )

        self.log("Generating Votion video script and scene configuration")

        try:
            response = await run_api_session(
                prompt=prompt,
                model=self.model,
                max_tokens=4096,
                timeout=settings.agent_routing_timeout_seconds,
            )
        except Exception as e:
            return AgentResult(success=False, error=f"Promo video API call failed: {e}")

        self.log_cost("Grace promo video")

        video_data = self.parse_ai_json(response, expected_key="scenes")

        output_path = settings.outputs_dir / self.project.id / "promo_video.json"
        with open(output_path, "w") as f:
            json.dump(video_data, f, indent=2)

        scenes = video_data.get("scenes", [])
        duration = video_data.get("video_config", {}).get("duration_seconds", "?")
        self.log(f"Promo video configured: {len(scenes)} scenes, {duration}s duration")

        return AgentResult(
            success=True,
            artifacts=[str(output_path)],
        )


register_agent("promo_video", PromoVideoAgent)
