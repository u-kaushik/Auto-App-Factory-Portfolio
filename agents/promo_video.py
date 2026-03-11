"""Phase 8: Promo video agent (Luna) - generates visual assets + video config.

Generates real images (icon + screenshots) via DALL-E 3 / Google Imagen,
then produces a Votion video script for TikTok/Instagram/App Store.
"""

import json
import logging

from agents.base import AgentResult, BaseAgent
from config.settings import settings
from orchestrator.dispatcher import register_agent
from orchestrator.session import generate_image, load_prompt_template, run_api_session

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

        # --- Generate visual assets ---
        assets_dir = settings.outputs_dir / self.project.id / "assets"
        assets_dir.mkdir(parents=True, exist_ok=True)

        app_name = one_pager.get("app_name", self.project.name)
        icon_prompt = listing_data.get("icon_prompt", "")
        screenshot_descriptions = listing_data.get("screenshots", [])

        if not icon_prompt:
            icon_prompt = (
                f"App icon for '{app_name}': clean, minimal, modern iOS app icon. "
                f"{one_pager.get('tagline', '')}. "
                "Bold design, vibrant gradient, white background, no text."
            )

        self.log("Luna generating app icon via DALL-E 3...")
        try:
            icon_bytes = await generate_image(icon_prompt, size="1024x1024")
            icon_path = assets_dir / "icon_1024.png"
            icon_path.write_bytes(icon_bytes)
            self.project.assets["icon_1024"] = str(icon_path)
            self.log(f"Icon saved: icon_1024.png ({len(icon_bytes) // 1024}KB)")
        except Exception as e:
            self.log(f"Icon generation failed: {e}", "warning")

        # Generate up to 3 portrait screenshots
        for i, screen in enumerate(screenshot_descriptions[:3], 1):
            title = screen.get("title", f"Screen {i}") if isinstance(screen, dict) else f"Screen {i}"
            desc = screen.get("description", str(screen)) if isinstance(screen, dict) else str(screen)
            screen_prompt = (
                f"iPhone app screenshot mockup for '{app_name}', screen {i}: {title}. "
                f"{desc}. Clean UI, modern design, light theme, realistic iPhone interface."
            )
            self.log(f"Luna generating screenshot {i}/3: {title}...")
            try:
                screen_bytes = await generate_image(screen_prompt, size="1024x1792")
                screen_path = assets_dir / f"screenshot_{i}.png"
                screen_path.write_bytes(screen_bytes)
                self.project.assets[f"screenshot_{i}"] = str(screen_path)
                self.log(f"Screenshot {i} saved ({len(screen_bytes) // 1024}KB)")
            except Exception as e:
                self.log(f"Screenshot {i} generation failed: {e}", "warning")

        self.save_state()  # persist asset paths so builder + marketing can find them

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
