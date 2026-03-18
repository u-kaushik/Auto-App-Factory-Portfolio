"""Regenerate slideshow backgrounds for specific days with real photo prompts.

Usage:
    python -m scripts.regen_slides --days 4 5 6 7
    python -m scripts.regen_slides --days 1 2 3 4 5 6 7   # all days
"""

import asyncio
import json
import sys
from pathlib import Path

# Add project root to path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from orchestrator.session import generate_image
from tools.slideshow_builder import specs_from_echo, generate_slideshow


def _slideshow_bg_prompt(slide_type: str, content_desc: str, palette: dict,
                         headline: str = "", subtext: str = "") -> str:
    """Real cinematic photo prompt for every slide type."""
    mode = palette.get("mode", "dark")
    slide_context = headline or content_desc
    if subtext:
        slide_context = f"{slide_context} — {subtext}"

    # Composition rule: subjects in lower half, upper third clear for text overlay.
    composition = (
        "COMPOSITION: subject positioned in center-lower portion of frame, "
        "upper third of image has negative space, sky, ceiling, or blurred background "
        "— leave headroom clear for text overlay. "
    )

    if slide_type == "hook":
        return (
            f"Dramatic cinematic photograph related to: {slide_context}. "
            f"Portrait 2:3 ratio, moody {mode} tones, shallow depth of field, "
            f"emotional lighting, editorial quality. "
            f"{composition}"
            f"NO TEXT, NO WORDS, NO LETTERS, NO NUMBERS."
        )
    elif slide_type == "cta":
        return (
            f"Lifestyle photo of a person smiling while using a phone, "
            f"portrait 2:3, warm inviting lighting, {mode} mode color tones, "
            f"clean modern setting, editorial quality. "
            f"{composition}"
            f"NO TEXT, NO WORDS, NO LETTERS, NO NUMBERS."
        )
    else:
        return (
            f"Cinematic lifestyle photograph related to: {slide_context}. "
            f"Portrait 2:3 ratio, {mode} moody tones, shallow depth of field, "
            f"professional editorial photography, warm lighting, "
            f"slightly dark background for text readability. "
            f"{composition}"
            f"NO TEXT, NO WORDS, NO LETTERS, NO NUMBERS."
        )


async def regen_days(days: list[int]):
    project_dir = ROOT / "outputs" / "prj_20260310_0d8d14"
    marketing_path = project_dir / "marketing.json"
    content_dir = project_dir / "content"

    with open(marketing_path) as f:
        marketing = json.load(f)

    # Load VI palette
    vi_path = project_dir / "visual_identity.json"
    palette = {"mode": "dark", "background_primary": "#0F1B2D"}
    if vi_path.exists():
        with open(vi_path) as f:
            vi = json.load(f)
            palette = vi.get("color_palette", palette)

    posts = marketing.get("launch_plan", [])

    for post in posts:
        day = post.get("day", 0)
        if day not in days:
            continue

        platform = post.get("platform", "tiktok")
        slides_data = post.get("slides", [])
        if not slides_data:
            print(f"  Day {day}: no slides, skipping")
            continue

        post_dir = content_dir / f"day{day}_{platform}"
        post_dir.mkdir(parents=True, exist_ok=True)
        bg_dir = post_dir / "backgrounds"
        bg_dir.mkdir(parents=True, exist_ok=True)

        content_desc = post.get("content_description", "")
        specs = specs_from_echo(slides_data)

        print(f"\n=== Day {day} — {post.get('hook', '')} ===")

        bg_paths = []
        for j, slide in enumerate(slides_data):
            slide_type = slide.get("type", "value")
            prompt = _slideshow_bg_prompt(
                slide_type, content_desc, palette,
                headline=slide.get("headline", ""),
                subtext=slide.get("subtext", ""),
            )
            print(f"  Slide {j+1}/{len(slides_data)} ({slide_type}): generating bg...")
            try:
                img_bytes = await generate_image(prompt, size="1024x1792")
                bg_path = bg_dir / f"bg_{j+1}.png"
                bg_path.write_bytes(img_bytes)
                bg_paths.append(bg_path)
                print(f"    OK — {len(img_bytes)} bytes")
            except Exception as e:
                print(f"    FAILED: {e}")
                # Solid color fallback
                from PIL import Image
                fallback_bg = palette.get("background_primary", "#0F1B2D")
                img = Image.new("RGB", (1024, 1536), fallback_bg)
                bg_path = bg_dir / f"bg_{j+1}.png"
                img.save(str(bg_path))
                bg_paths.append(bg_path)

        # Composite text
        print(f"  Compositing text overlays...")
        slide_paths = generate_slideshow(bg_paths, specs, post_dir)
        print(f"  Done — {len(slide_paths)} slides at {post_dir}")

    print("\n=== Regeneration complete ===")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", nargs="+", type=int, default=[4, 5, 6, 7])
    args = parser.parse_args()
    print(f"Regenerating days: {args.days}")
    asyncio.run(regen_days(args.days))
