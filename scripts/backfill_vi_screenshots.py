#!/usr/bin/env python3
"""One-off backfill: generate visual identity → re-run app_store_prep → regenerate icon/screenshots.

Research-driven approach (same as ClauseGuard):
1. Luna generates branded VI palette from one-pager
2. Echo re-writes app_store_prep with VI colors baked into screenshot descriptions
3. Luna regenerates icon + 6 screenshots using VI palette + Echo's descriptions

Usage:
    python -m scripts.backfill_vi_screenshots [--dry-run] [--vi-only]

Flags:
    --dry-run   Show which apps would be processed, don't call APIs
    --vi-only   Generate visual identity only, skip app_store_prep + asset regeneration
"""

import asyncio
import json
import logging
import sys
from pathlib import Path

# Ensure project root is on path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config.settings import settings
from orchestrator.session import generate_image, load_prompt_template, run_api_session

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

# App Store 6.7" display dimensions
SCREENSHOT_WIDTH = 1290
SCREENSHOT_HEIGHT = 2796

# Categories where light-mode screenshots convert better (lifestyle, health, education)
# Everything else defaults to dark mode (finance, business, productivity, utilities, etc.)
LIGHT_MODE_CATEGORIES = {
    "health & fitness", "health and fitness",
    "lifestyle",
    "food & drink", "food and drink",
    "photo & video", "photo and video",
    "shopping",
    "social networking",
    "travel",
    "weather",
}


def get_screenshot_mode(app: dict) -> str:
    """Determine dark or light screenshot mode based on App Store category."""
    # Check app_store_prep listing for category
    asp_path = app["dir"] / "app_store_prep.json"
    if asp_path.exists():
        try:
            asp = json.load(open(asp_path))
            category = asp.get("listing", {}).get("primary_category", "").lower().strip()
            if category in LIGHT_MODE_CATEGORIES:
                return "light"
        except (json.JSONDecodeError, IOError):
            pass
    return "dark"


# Patterns that image models render as literal text — strip from descriptions
import re
_SPEC_TEXT_PATTERNS = re.compile(
    r"\b\d+pt\s*(bold|semibold|regular|medium|light|heavy)\b"  # "16pt semibold"
    r"|\b\d+pt\b"  # "16pt"
    r"|\bSF\s*Pro\s*(Display|Text|Rounded)?\s*\w*\s*\d*\.?\d*em\b"  # "SF Pro Regular 0.05em"
    r"|\b\d+\.?\d*em\b"  # "0.05em"
    r"|\b[a-z]+\.[a-z]+(\.[a-z]+)*\b"  # "house.fill", "chart.bar.fill"
    r"|\bgearshape\.\w+\b"  # "gearshape.fill"
    r"|\b(fontSize|fontWeight|letterSpacing|lineHeight)\s*[:=]\s*\S+"  # CSS-like specs
    r"|\bSF\s*Symbol\w*\b",  # "SF Symbols"
    re.IGNORECASE,
)


def _clean_description(desc: str) -> str:
    """Remove font specs, SF Symbol names, and CSS properties from descriptions."""
    cleaned = _SPEC_TEXT_PATTERNS.sub("", desc)
    # Collapse multiple spaces/blank lines
    cleaned = re.sub(r"  +", " ", cleaned)
    cleaned = re.sub(r"\n\s*\n\s*\n", "\n\n", cleaned)
    return cleaned.strip()


def _parse_json(response: str) -> dict:
    """Parse JSON from an AI response with robust fallbacks."""
    json_str = response
    try:
        if "```json" in response:
            json_str = response.split("```json")[1].split("```")[0].strip()
        elif "```" in response:
            json_str = response.split("```")[1].split("```")[0].strip()
        return json.loads(json_str)
    except (json.JSONDecodeError, IndexError):
        pass

    # Fallback: find outermost { ... }
    try:
        start = response.index("{")
        end = response.rindex("}") + 1
        return json.loads(response[start:end])
    except (ValueError, json.JSONDecodeError):
        pass

    return {"_parse_failed": True, "raw_response": response[:500]}


def find_apps_needing_vi() -> list[dict]:
    """Find projects that have one_pager + app_store_prep but no visual_identity."""
    results = []
    outputs = settings.outputs_dir
    if not outputs.exists():
        return results

    for proj_dir in sorted(outputs.iterdir()):
        if not proj_dir.is_dir():
            continue
        proj_id = proj_dir.name
        one_pager_path = proj_dir / "one_pager.json"
        vi_path = proj_dir / "visual_identity.json"
        asp_path = proj_dir / "app_store_prep.json"
        mon_path = proj_dir / "monetization.json"

        if not one_pager_path.exists():
            continue
        if vi_path.exists():
            continue  # already has VI
        if not asp_path.exists():
            continue  # not far enough in pipeline

        with open(one_pager_path) as f:
            op = json.load(f)

        monetization_data = {}
        if mon_path.exists():
            try:
                with open(mon_path) as f:
                    monetization_data = json.load(f)
            except (json.JSONDecodeError, IOError):
                pass

        app_name = op.get("app_name", proj_id)

        ss_count = len(list((proj_dir / "assets").glob("screenshot_*.png"))) if (proj_dir / "assets").exists() else 0
        icon_exists = (proj_dir / "assets" / "icon_1024.png").exists()

        results.append({
            "id": proj_id,
            "name": app_name,
            "dir": proj_dir,
            "one_pager": op,
            "monetization": monetization_data,
            "screenshots": ss_count,
            "has_icon": icon_exists,
        })

    return results


async def generate_vi(app: dict) -> dict | None:
    """Step 1: Luna generates visual identity from one-pager."""
    template = load_prompt_template("visual_identity")
    if not template:
        logger.error("Visual identity prompt template not found")
        return None

    prompt = template.replace("{one_pager_json}", json.dumps(app["one_pager"], indent=2))

    logger.info(f"  [Luna] Generating visual identity for {app['name']}...")
    try:
        response = await run_api_session(
            prompt=prompt,
            model=settings.routing_model,
            max_tokens=4096,
            timeout=settings.agent_routing_timeout_seconds,
        )
    except Exception as e:
        logger.error(f"  VI API call failed for {app['name']}: {e}")
        return None

    vi_data = _parse_json(response)
    if vi_data.get("_parse_failed"):
        logger.error(f"  Failed to parse VI response for {app['name']}")
        return None

    # Save
    vi_path = app["dir"] / "visual_identity.json"
    with open(vi_path, "w") as f:
        json.dump(vi_data, f, indent=2)

    accent = vi_data.get("dark", {}).get("accent_primary", "?")
    rationale = vi_data.get("rationale", "")[:80]
    logger.info(f"  VI saved: accent={accent} | {rationale}")
    return vi_data


async def regenerate_app_store_prep(app: dict, vi_data: dict) -> dict | None:
    """Step 2: Echo re-writes app_store_prep with VI colors in screenshot descriptions."""
    template = load_prompt_template("app_store_prep")
    if not template:
        logger.error("App store prep prompt template not found")
        return None

    prompt = (
        template
        .replace("{one_pager_json}", json.dumps(app["one_pager"], indent=2))
        .replace("{monetization_json}", json.dumps(app["monetization"], indent=2))
        .replace("{visual_identity_json}", json.dumps(vi_data, indent=2))
    )

    logger.info(f"  [Echo] Re-generating app store listing with VI colors for {app['name']}...")
    try:
        response = await run_api_session(
            prompt=prompt,
            model=settings.routing_model,
            max_tokens=4096,
            timeout=settings.agent_routing_timeout_seconds,
        )
    except Exception as e:
        logger.error(f"  App store prep API call failed for {app['name']}: {e}")
        return None

    asp_data = _parse_json(response)
    if asp_data.get("_parse_failed"):
        logger.error(f"  Failed to parse app_store_prep response for {app['name']}")
        return None

    # Save (overwrites old one)
    asp_path = app["dir"] / "app_store_prep.json"
    with open(asp_path, "w") as f:
        json.dump(asp_data, f, indent=2)

    screenshots = asp_data.get("screenshots", [])
    listing = asp_data.get("listing", {})
    logger.info(f"  App store prep saved: {listing.get('app_name', '?')} | {len(screenshots)} screenshots")
    return asp_data


async def regenerate_assets(app: dict, vi_data: dict, listing_data: dict) -> None:
    """Step 3: Luna generates icon + 6 screenshots using VI palette + Echo's descriptions."""
    proj_dir = app["dir"]
    assets_dir = proj_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    app_name = app["name"]
    one_pager = app["one_pager"]

    # Pick dark or light palette based on app category
    mode = get_screenshot_mode(app)
    palette = vi_data.get(mode, vi_data.get("dark", vi_data))
    accent = palette.get("accent_primary", "#4F8EF7")
    text_color = palette.get("text_primary", "#FFFFFF" if mode == "dark" else "#1C1C1E")
    ss_bg = palette.get("screenshot_style", {}).get("background", palette.get("background_primary", "#0F1B2D"))
    device_frame = palette.get("screenshot_style", {}).get("device_frame", "space-black" if mode == "dark" else "silver")
    ui_mode = "dark" if mode == "dark" else "light"
    logger.info(f"  Screenshot mode: {mode} (palette: bg={ss_bg}, accent={accent})")

    # Icon colors from VI
    icon_colors = vi_data.get("icon_colors", {})
    icon_bg_from = icon_colors.get("background_from", "#0F2D6B")
    icon_bg_to = icon_colors.get("background_to", accent)
    icon_symbol = icon_colors.get("symbol", "#FFFFFF")

    # Use Echo's icon prompt if available, otherwise build from VI
    icon_desc = listing_data.get("icon_description", {})
    icon_prompt = icon_desc.get("prompt_for_generation", "")
    if not icon_prompt:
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

    # --- Generate icon ---
    logger.info(f"  [Luna] Generating icon for {app_name}...")
    try:
        icon_bytes = await generate_image(icon_prompt, size="1024x1024")
        icon_path = assets_dir / "icon_1024.png"
        icon_path.write_bytes(icon_bytes)
        logger.info(f"  Icon saved: {len(icon_bytes) // 1024}KB")
    except Exception as e:
        logger.warning(f"  Icon generation failed for {app_name}: {e}")

    # --- Generate screenshots ---
    screenshot_descriptions = listing_data.get("screenshots", [])
    num_screenshots = min(len(screenshot_descriptions), 6)

    for i, screen in enumerate(screenshot_descriptions[:num_screenshots], 1):
        headline = screen.get("headline", f"Screen {i}") if isinstance(screen, dict) else f"Screen {i}"
        raw_desc = screen.get("description", str(screen)) if isinstance(screen, dict) else str(screen)
        desc = _clean_description(raw_desc)
        sub_caption = screen.get("sub_caption", "") if isinstance(screen, dict) else ""
        screen_bg = screen.get("background_color", ss_bg) if isinstance(screen, dict) else ss_bg

        sub_line = f"- Sub-caption below headline: '{sub_caption}' in smaller text\n" if sub_caption else ""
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
            f"- App uses {ui_mode} mode UI throughout\n"
            f"- Primary accent color: {accent}\n"
            f"- Clean iOS 18+ native look: SF Pro font, rounded cards, spacious layout\n"
            f"- The phone screen must show realistic, populated UI — not placeholder text\n"
            f"- No watermarks, no stock photo elements\n"
            f"- NEVER render font sizes, font weights, letter-spacing values, or SF Symbol names as visible text\n"
            f"- Professional App Store quality — match the quality of top-grossing app screenshots"
        )

        logger.info(f"  [Luna] Screenshot {i}/{num_screenshots}: {headline}...")
        try:
            screen_bytes = await generate_image(screen_prompt, size="1024x1792")
            screen_path = assets_dir / f"screenshot_{i}.png"
            screen_path.write_bytes(screen_bytes)
            logger.info(f"  Screenshot {i} saved ({len(screen_bytes) // 1024}KB)")
        except Exception as e:
            logger.warning(f"  Screenshot {i} failed for {app_name}: {e}")


async def main():
    dry_run = "--dry-run" in sys.argv
    vi_only = "--vi-only" in sys.argv

    apps = find_apps_needing_vi()

    if not apps:
        logger.info("No apps need VI backfill — all good!")
        return

    logger.info(f"Found {len(apps)} apps needing visual identity backfill:")
    for app in apps:
        logger.info(f"  {app['name']} ({app['id']}) — {app['screenshots']} existing ss, icon={'Y' if app['has_icon'] else 'N'}")

    if dry_run:
        logger.info("Dry run — exiting without API calls")
        return

    for app in apps:
        logger.info(f"\n{'='*60}")
        logger.info(f"Processing {app['name']}...")

        # Step 1: Luna generates visual identity
        vi_data = await generate_vi(app)
        if not vi_data:
            logger.error(f"Skipping {app['name']} — VI generation failed")
            continue

        if vi_only:
            continue

        # Step 2: Echo re-writes app_store_prep with VI colors
        asp_data = await regenerate_app_store_prep(app, vi_data)
        if not asp_data:
            logger.warning(f"  App store prep regen failed — using existing for assets")
            with open(app["dir"] / "app_store_prep.json") as f:
                asp_data = json.load(f)

        # Step 3: Luna regenerates icon + screenshots
        await regenerate_assets(app, vi_data, asp_data)

        logger.info(f"Done: {app['name']}")

    logger.info(f"\nBackfill complete!")


if __name__ == "__main__":
    asyncio.run(main())
