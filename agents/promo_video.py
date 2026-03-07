"""Phase 8: Promo video agent (Luna) - generates video config via Votion.

Creates a 15-30 second promotional video for TikTok/Instagram and App Store.
Uses Votion inside Claude Code for actual video generation.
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
        self.log("Luna creating promo video configuration")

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

        prompt = (
            template
            .replace("{one_pager_json}", json.dumps(one_pager, indent=2))
            .replace("{listing_json}", json.dumps(listing_data, indent=2))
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

        # Parse response
        try:
            json_str = response
            if "```json" in response:
                json_str = response.split("```json")[1].split("```")[0].strip()
            elif "```" in response:
                json_str = response.split("```")[1].split("```")[0].strip()

            video_data = json.loads(json_str)
        except (json.JSONDecodeError, IndexError):
            self.log("Failed to parse video config response", "warning")
            video_data = {"raw_response": response}

        # Save output
        output_path = settings.outputs_dir / self.project.id / "promo_video.json"
        with open(output_path, "w") as f:
            json.dump(video_data, f, indent=2)

        scenes = video_data.get("scenes", [])
        duration = video_data.get("video_config", {}).get("duration_seconds", "?")
        self.log(f"Promo video configured: {len(scenes)} scenes, {duration}s duration")

        return AgentResult(
            success=True,
            next_phase="marketing",
            artifacts=[str(output_path)],
        )


register_agent("promo_video", PromoVideoAgent)
