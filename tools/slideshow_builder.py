"""TikTok slideshow builder — Pillow text compositing on AI-generated backgrounds.

Generates 1024x1536 portrait slides with text overlays for TikTok carousel posts.
Background images are AI-generated (text-free); this module handles all text rendering
with exact font/position control via Pillow.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw, ImageFont

logger = logging.getLogger(__name__)

# TikTok slideshow native dimensions
SLIDE_WIDTH = 1024
SLIDE_HEIGHT = 1536

# Default font path (Inter Bold, bundled)
DEFAULT_FONT_PATH = Path(__file__).resolve().parent.parent / "assets" / "fonts" / "Inter-Bold.ttf"

# Text styling defaults
TEXT_COLOR = "#FFFFFF"
OUTLINE_COLOR = "#000000"
OUTLINE_WIDTH = 3
TEXT_MARGIN_X = 80  # px from each edge
TEXT_MARGIN_TOP = 200  # px from top for hook placement


class SlideType(Enum):
    HOOK = "hook"    # Slide 1: bold hook, large font
    VALUE = "value"  # Slides 2-5: benefit/feature
    CTA = "cta"      # Slide 6: call to action


# Font sizes per slide type
FONT_SIZES = {
    SlideType.HOOK: {"headline": 96, "subtext": 48},
    SlideType.VALUE: {"headline": 72, "subtext": 42},
    SlideType.CTA: {"headline": 84, "subtext": 48},
}


@dataclass
class SlideSpec:
    slide_type: SlideType
    headline: str
    subtext: str = ""
    slide_number: int = 1
    total_slides: int = 6
    text_color: str = TEXT_COLOR
    outline_color: str = OUTLINE_COLOR


def _load_font(font_path: Path, size: int) -> ImageFont.FreeTypeFont:
    """Load a TrueType font, falling back to default if path missing."""
    try:
        return ImageFont.truetype(str(font_path), size)
    except (OSError, IOError):
        logger.warning("Font not found at %s, using Pillow default", font_path)
        try:
            return ImageFont.truetype("arial.ttf", size)
        except (OSError, IOError):
            return ImageFont.load_default()


def wrap_text(text: str, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    """Word-wrap text to fit within max_width pixels."""
    words = text.split()
    if not words:
        return []

    lines: list[str] = []
    current_line = words[0]

    for word in words[1:]:
        test_line = f"{current_line} {word}"
        bbox = font.getbbox(test_line)
        line_width = bbox[2] - bbox[0]
        if line_width <= max_width:
            current_line = test_line
        else:
            lines.append(current_line)
            current_line = word

    lines.append(current_line)
    return lines


def draw_text_with_outline(
    draw: ImageDraw.ImageDraw,
    position: tuple[int, int],
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: str = TEXT_COLOR,
    outline_fill: str = OUTLINE_COLOR,
    outline_width: int = OUTLINE_WIDTH,
) -> None:
    """Draw text with a dark outline for readability on any background."""
    x, y = position
    # Draw outline by offsetting in all directions
    for dx in range(-outline_width, outline_width + 1):
        for dy in range(-outline_width, outline_width + 1):
            if dx == 0 and dy == 0:
                continue
            draw.text((x + dx, y + dy), text, font=font, fill=outline_fill)
    # Draw main text on top
    draw.text((x, y), text, font=font, fill=fill)


def _draw_centered_text_block(
    draw: ImageDraw.ImageDraw,
    lines: list[str],
    font: ImageFont.FreeTypeFont,
    y_start: int,
    canvas_width: int,
    fill: str = TEXT_COLOR,
    outline_fill: str = OUTLINE_COLOR,
    line_spacing: int = 20,
) -> int:
    """Draw multiple lines of text centered horizontally. Returns y after last line."""
    y = y_start
    for line in lines:
        bbox = font.getbbox(line)
        line_width = bbox[2] - bbox[0]
        line_height = bbox[3] - bbox[1]
        x = (canvas_width - line_width) // 2
        draw_text_with_outline(draw, (x, y), line, font, fill, outline_fill)
        y += line_height + line_spacing
    return y


def composite_slide(
    bg_path: Path,
    spec: SlideSpec,
    output_path: Path,
    font_path: Path | None = None,
) -> Path:
    """Overlay text on a background image to create a single slideshow slide.

    Args:
        bg_path: Path to background image (any size, will be resized to 1024x1536).
        spec: SlideSpec with text content and type.
        output_path: Where to save the final PNG.
        font_path: Path to .ttf font file. Defaults to bundled Inter Bold.

    Returns:
        Path to the saved slide PNG.
    """
    font_path = font_path or DEFAULT_FONT_PATH

    # Open and resize background to target dimensions
    img = Image.open(bg_path).convert("RGBA")
    img = img.resize((SLIDE_WIDTH, SLIDE_HEIGHT), Image.Resampling.LANCZOS)

    # Add semi-transparent dark overlay for text readability
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    overlay_draw = ImageDraw.Draw(overlay)

    # Gradient overlay: darker at top (where text lives), lighter at bottom
    for y in range(SLIDE_HEIGHT):
        if y < SLIDE_HEIGHT * 0.6:
            alpha = int(100 * (1 - y / (SLIDE_HEIGHT * 0.6)))
        else:
            alpha = 0
        overlay_draw.line([(0, y), (SLIDE_WIDTH, y)], fill=(0, 0, 0, alpha))

    img = Image.alpha_composite(img, overlay)
    img = img.convert("RGB")

    draw = ImageDraw.Draw(img)

    sizes = FONT_SIZES[spec.slide_type]
    headline_font = _load_font(font_path, sizes["headline"])
    subtext_font = _load_font(font_path, sizes["subtext"])

    max_text_width = SLIDE_WIDTH - (TEXT_MARGIN_X * 2)

    # --- Position text based on slide type ---

    if spec.slide_type == SlideType.HOOK:
        # Hook: large text centered in upper third
        headline_lines = wrap_text(spec.headline, headline_font, max_text_width)
        # Calculate total block height to center vertically in upper portion
        line_heights = [headline_font.getbbox(l)[3] - headline_font.getbbox(l)[1] for l in headline_lines]
        total_height = sum(line_heights) + 20 * (len(headline_lines) - 1)
        y_start = max(TEXT_MARGIN_TOP, (SLIDE_HEIGHT // 3 - total_height) // 2 + 100)
        _draw_centered_text_block(
            draw, headline_lines, headline_font, y_start, SLIDE_WIDTH,
            fill=spec.text_color, outline_fill=spec.outline_color,
        )

    elif spec.slide_type == SlideType.VALUE:
        # Value: headline in upper-center, subtext below
        headline_lines = wrap_text(spec.headline, headline_font, max_text_width)
        y_start = TEXT_MARGIN_TOP + 80
        y_after = _draw_centered_text_block(
            draw, headline_lines, headline_font, y_start, SLIDE_WIDTH,
            fill=spec.text_color, outline_fill=spec.outline_color,
        )

        if spec.subtext:
            subtext_lines = wrap_text(spec.subtext, subtext_font, max_text_width)
            _draw_centered_text_block(
                draw, subtext_lines, subtext_font, y_after + 30, SLIDE_WIDTH,
                fill="#E0E0E0", outline_fill=spec.outline_color,
            )

    elif spec.slide_type == SlideType.CTA:
        # CTA: centered with emphasis
        headline_lines = wrap_text(spec.headline, headline_font, max_text_width)
        line_heights = [headline_font.getbbox(l)[3] - headline_font.getbbox(l)[1] for l in headline_lines]
        total_height = sum(line_heights) + 20 * (len(headline_lines) - 1)
        y_start = (SLIDE_HEIGHT - total_height) // 2 - 60  # slightly above center
        y_after = _draw_centered_text_block(
            draw, headline_lines, headline_font, y_start, SLIDE_WIDTH,
            fill=spec.text_color, outline_fill=spec.outline_color,
        )

        if spec.subtext:
            subtext_lines = wrap_text(spec.subtext, subtext_font, max_text_width)
            _draw_centered_text_block(
                draw, subtext_lines, subtext_font, y_after + 40, SLIDE_WIDTH,
                fill="#E0E0E0", outline_fill=spec.outline_color,
            )

    # Add slide indicator dots at bottom
    _draw_slide_dots(draw, spec.slide_number, spec.total_slides)

    # Save
    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(str(output_path), "PNG", optimize=True)
    logger.info("Slide %d/%d saved: %s", spec.slide_number, spec.total_slides, output_path.name)
    return output_path


def _draw_slide_dots(
    draw: ImageDraw.ImageDraw,
    current: int,
    total: int,
    y_offset: int = 80,
) -> None:
    """Draw navigation dots at the bottom of the slide."""
    dot_radius = 6
    dot_spacing = 24
    total_width = total * dot_spacing
    start_x = (SLIDE_WIDTH - total_width) // 2
    y = SLIDE_HEIGHT - y_offset

    for i in range(1, total + 1):
        x = start_x + (i - 1) * dot_spacing + dot_radius
        fill = "#FFFFFF" if i == current else "#666666"
        draw.ellipse(
            [x - dot_radius, y - dot_radius, x + dot_radius, y + dot_radius],
            fill=fill,
        )


def generate_slideshow(
    bg_paths: list[Path],
    specs: list[SlideSpec],
    output_dir: Path,
    font_path: Path | None = None,
) -> list[Path]:
    """Generate a complete slideshow from background images and slide specs.

    Args:
        bg_paths: List of background image paths (one per slide).
        specs: List of SlideSpec objects (one per slide). Must match bg_paths length.
        output_dir: Directory to save slide PNGs.
        font_path: Optional font path override.

    Returns:
        List of paths to generated slide PNGs.
    """
    if len(bg_paths) != len(specs):
        raise ValueError(
            f"bg_paths ({len(bg_paths)}) and specs ({len(specs)}) must have same length"
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    results: list[Path] = []

    for i, (bg_path, spec) in enumerate(zip(bg_paths, specs), 1):
        spec.slide_number = i
        spec.total_slides = len(specs)
        output_path = output_dir / f"slide_{i}.png"
        composite_slide(bg_path, spec, output_path, font_path)
        results.append(output_path)

    logger.info("Slideshow generated: %d slides in %s", len(results), output_dir)
    return results


def specs_from_echo(slides_data: list[dict]) -> list[SlideSpec]:
    """Convert Echo's slide JSON array into SlideSpec objects.

    Expected format from Echo's marketing.json:
    [
        {"type": "hook", "headline": "...", "subtext": ""},
        {"type": "value", "headline": "...", "subtext": "..."},
        ...
    ]
    """
    type_map = {
        "hook": SlideType.HOOK,
        "value": SlideType.VALUE,
        "cta": SlideType.CTA,
    }

    specs: list[SlideSpec] = []
    total = len(slides_data)

    for i, slide in enumerate(slides_data, 1):
        slide_type = type_map.get(slide.get("type", "value"), SlideType.VALUE)
        specs.append(SlideSpec(
            slide_type=slide_type,
            headline=slide.get("headline", ""),
            subtext=slide.get("subtext", ""),
            slide_number=i,
            total_slides=total,
        ))

    return specs
