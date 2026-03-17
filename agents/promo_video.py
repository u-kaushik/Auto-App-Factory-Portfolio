"""Phase 8: Promo video agent (Grace) - generates visual assets + video config.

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

# App Store 6.7" display dimensions
SCREENSHOT_WIDTH = 1290
SCREENSHOT_HEIGHT = 2796


class PromoVideoAgent(BaseAgent):
    phase_name = "promo_video"
    model = settings.routing_model  # Sonnet for creative direction

    async def execute(self) -> AgentResult:
        self.log("Grace creating promo video configuration")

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

        # Load visual identity for consistent styling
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
        template = load_prompt_template("promo_video")
        if not template:
            return AgentResult(success=False, error="Promo video prompt not found")

        # Inject TikTok trend intelligence so Grace knows what's working
        try:
            from trend_spy.echo_bridge import get_trend_context_for_grace
            trend_context = get_trend_context_for_grace()
        except Exception:
            trend_context = ""

        prompt = (
            template
            .replace("{one_pager_json}", json.dumps(one_pager, indent=2))
            .replace("{listing_json}", json.dumps(listing_data, indent=2))
            .replace("{trend_context}", trend_context)
        )

        # --- Generate visual assets ---
        assets_dir = settings.outputs_dir / self.project.id / "assets"
        assets_dir.mkdir(parents=True, exist_ok=True)

        app_name = one_pager.get("app_name", self.project.name)
        icon_description = listing_data.get("icon_description", {})
        icon_prompt = icon_description.get("prompt_for_generation", "")
        screenshot_descriptions = listing_data.get("screenshots", [])

        # Derive style consistency from visual identity (screenshots always use dark palette)
        # Support both new dual-mode format {"dark": {...}, "light": {...}} and legacy {"mode": "dark", ...}
        if "dark" in vi_data and isinstance(vi_data["dark"], dict):
            palette = vi_data["dark"]
        else:
            palette = vi_data  # legacy single-mode format
        mode = "dark"
        bg_color = palette.get("background_primary", "#0F1B2D")
        accent = palette.get("accent_primary", "#4F8EF7")
        text_color = palette.get("text_primary", "#FFFFFF")
        ss_bg = palette.get("screenshot_style", {}).get("background", bg_color)
        device_frame = palette.get("screenshot_style", {}).get("device_frame", "space-black")

        if not icon_prompt:
            icon_colors = vi_data.get("icon_colors", {})
            icon_bg_from = icon_colors.get("background_from", "#0F2D6B")
            icon_bg_to = icon_colors.get("background_to", "#4F8EF7")
            icon_symbol = icon_colors.get("symbol", "#FFFFFF")
            icon_prompt = (
                f"iOS app icon, 1024x1024, for '{app_name}'. "
                f"Single clean symbol — no text, no letters, no numbers. "
                f"Centered on {icon_bg_from}-to-{icon_bg_to} soft mesh gradient background. "
                f"Symbol color: {icon_symbol}. "
                f"Subtle inner shadow for depth. Clean minimalist, professional. "
                f"High contrast, recognizable at small sizes. Squircle safe area. "
                f"Concept: {one_pager.get('tagline', '')}. "
                f"No UI chrome, no device frames, no screenshots."
            )

        self.log("Grace generating app icon...")
        try:
            icon_bytes = await generate_image(icon_prompt, size="1024x1024")
            icon_path = assets_dir / "icon_1024.png"
            icon_path.write_bytes(icon_bytes)
            self.project.assets["icon_1024"] = str(icon_path)
            self.log(f"Icon saved: icon_1024.png ({len(icon_bytes) // 1024}KB)")
        except Exception as e:
            self.log(f"Icon generation failed: {e}", "warning")

        # Generate up to 6 App Store screenshots with consistent styling
        num_screenshots = min(len(screenshot_descriptions), 6)
        for i, screen in enumerate(screenshot_descriptions[:num_screenshots], 1):
            headline = screen.get("headline", f"Screen {i}") if isinstance(screen, dict) else f"Screen {i}"
            desc = screen.get("description", str(screen)) if isinstance(screen, dict) else str(screen)
            sub_caption = screen.get("sub_caption", "") if isinstance(screen, dict) else ""
            screen_bg = screen.get("background_color", ss_bg) if isinstance(screen, dict) else ss_bg

            sub_line = f"- Sub-caption below headline: '{sub_caption}' in smaller text\n" if sub_caption else ""
            mode_label = "dark" if mode == "dark" else "light"
            screen_prompt = (
                f"App Store screenshot for iOS app '{app_name}'. "
                f"Dimensions: portrait 9:16 ratio ({SCREENSHOT_WIDTH}x{SCREENSHOT_HEIGHT}px). "
                f"\n\nLAYOUT (top to bottom):\n"
                f"- Solid background color: {screen_bg}\n"
                f"- Bold headline text at top: '{headline}' in {text_color} bold sans-serif font\n"
                f"{sub_line}"
                f"- Modern iPhone 16 Pro device frame ({device_frame} color) centered below headline, "
                f"showing the app screen\n"
                f"\n\nON THE PHONE SCREEN:\n"
                f"{desc}\n"
                f"\n\nSTYLE RULES:\n"
                f"- App uses {mode_label} mode UI throughout\n"
                f"- Primary accent color: {accent}\n"
                f"- Clean iOS 18+ native look: SF Pro font, rounded cards, spacious layout\n"
                f"- The phone screen must show realistic, populated UI — not placeholder text\n"
                f"- No watermarks, no stock photo elements\n"
                f"- Professional App Store quality — match the quality of top-grossing app screenshots"
            )

            self.log(f"Grace generating screenshot {i}/{num_screenshots}: {headline}...")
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

        self.log_cost("Grace promo video")

        # Parse response
        video_data = self.parse_ai_json(response, expected_key="scenes")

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
