"""Phase 10: Content Production agent (Luna) - generates image/slideshow assets and seeds post queue.

Reads Echo's marketing launch plan (marketing.json) and produces actual images
for each post. TikTok slideshows (6 slides) are the primary format — backgrounds are
AI-generated (text-free), then text is composited via Pillow for exact control.
Seeds the post queue for human review before posting via Postiz.
Video posts are delegated to Grace (promo_video phase).
"""

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

from agents.base import AgentResult, BaseAgent
from config.settings import settings
from orchestrator.dispatcher import register_agent
from orchestrator.session import generate_image
from tools.slideshow_builder import generate_slideshow, specs_from_echo

logger = logging.getLogger(__name__)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _load_trending_audio() -> list[dict]:
    """Load curated trending audio list if it exists."""
    if settings.trending_audio_file.exists():
        try:
            with open(settings.trending_audio_file) as f:
                data = json.load(f)
            return [a for a in data if a.get("active", True)]
        except (json.JSONDecodeError, IOError):
            pass
    return []


def _pick_audio(trending: list[dict], platform: str, index: int) -> dict | None:
    """Pick a suggested trending audio for this post."""
    if not trending:
        return None
    # Filter by platform if possible
    candidates = [a for a in trending if platform in a.get("platforms", [platform])]
    if not candidates:
        candidates = trending
    return candidates[index % len(candidates)]


def _build_video_prompt(hook: str, content_desc: str, larry_prompt: str) -> str:
    """Build a Veo-optimized video prompt based on content style."""
    # Base context from larry_image_prompt if available
    visual_desc = larry_prompt or content_desc

    # Detect content style from hook/description keywords
    hook_lower = hook.lower()
    desc_lower = content_desc.lower()

    if any(w in hook_lower for w in ("pov:", "pov ", "reaction")):
        style = (
            "POV-style vertical video. Camera starts tight on a document/screen, "
            "slow dramatic zoom revealing key details. Text overlay style. "
            "Moody lighting, shallow depth of field."
        )
    elif any(w in desc_lower for w in ("before", "after", "vs", "comparison")):
        style = (
            "Split-screen comparison video. Left side muted/gray showing the problem, "
            "right side vibrant showing the solution. Smooth transition between both. "
            "Clean, modern, high-contrast."
        )
    elif any(w in desc_lower for w in ("tutorial", "how to", "step", "script", "use this")):
        style = (
            "Tutorial-style screen recording aesthetic. iPhone mockup centered in frame, "
            "finger tapping through app screens. Clean background, "
            "soft shadows, professional lighting."
        )
    elif any(w in desc_lower for w in ("story", "almost", "lost", "saved")):
        style = (
            "Cinematic storytelling video. Dramatic lighting, slow-motion moments, "
            "close-ups of hands on phone screen. Emotional tension building. "
            "Dark moody tones transitioning to bright relief."
        )
    elif any(w in desc_lower for w in ("testimonial", "real", "review", "proof")):
        style = (
            "Social proof montage. Quick cuts between different phone screens "
            "showing the app. Clean typography overlays. "
            "Bright, trustworthy, professional feel."
        )
    else:
        style = (
            "Cinematic app promo. Dramatic lighting, smooth camera movement, "
            "iPhone screen with sleek dark-mode UI. High-contrast, modern."
        )

    return (
        f"Vertical 9:16 social media video for TikTok/Instagram Reels. "
        f"{style} "
        f"Hook: {hook}. "
        f"Visual: {visual_desc[:200]}"
    )


def _build_image_prompt(larry_prompt: str, hook: str, content_desc: str,
                        slide_num: int = 0, total_slides: int = 0) -> str:
    """Build a style-aware image prompt for Nano Banana Pro."""
    desc_lower = content_desc.lower()

    if slide_num > 0:
        # Carousel/slideshow slide
        if any(w in desc_lower for w in ("before", "after", "vs")):
            style = "Clean split-panel comparison card"
        elif any(w in desc_lower for w in ("testimonial", "real", "proof", "quote")):
            style = "Premium social proof testimonial card"
        elif any(w in desc_lower for w in ("explain", "educational", "clause", "guide")):
            style = "Clean educational infographic card"
        else:
            style = "Modern social media carousel card"

        base = larry_prompt or f"{hook} — {content_desc}"
        return (
            f"Slide {slide_num}/{total_slides}. {style}. "
            f"Dark navy background (#0F1B2D), white text, premium iOS app aesthetic. "
            f"9:16 portrait format. {base}"
        )

    # Single image — use larry_prompt if available, it's usually well-crafted
    if larry_prompt:
        return (
            f"Premium social media post image. 9:16 portrait. "
            f"Modern, high-contrast, clean app marketing style. "
            f"{larry_prompt}"
        )

    return (
        f"Premium social media post image. 9:16 portrait format. "
        f"Dark mode aesthetic, sleek iPhone mockup, dramatic lighting. "
        f"{hook} — {content_desc}"
    )


class ContentProductionAgent(BaseAgent):
    phase_name = "content_production"
    model = settings.routing_model  # No LLM call, but inherited

    def _load_vi_palette(self) -> dict:
        """Load visual identity palette for consistent styling."""
        vi_path = settings.outputs_dir / self.project.id / "visual_identity.json"
        if not vi_path.exists():
            return {}
        try:
            with open(vi_path) as f:
                vi = json.load(f)
            # Support dual-mode format
            if "dark" in vi and isinstance(vi["dark"], dict):
                return vi["dark"]
            return vi
        except (json.JSONDecodeError, IOError):
            return {}

    def _slideshow_bg_prompt(self, slide_type: str, content_desc: str,
                             palette: dict, headline: str = "",
                             subtext: str = "") -> str:
        """Build a text-free background image prompt for a slideshow slide.

        Every slide gets a real cinematic photo — no plain backgrounds or gradients.
        TikTok carousels with real photos on every slide get 1.9x more likes
        and 2.9x more comments than those with graphic-only slides.
        """
        mode = palette.get("mode", "dark")
        # Use headline + subtext to inform the photo subject
        slide_context = headline or content_desc
        if subtext:
            slide_context = f"{slide_context} — {subtext}"

        # Composition rule: subjects in lower half, upper third clear for text overlay.
        # This prevents text from covering people's faces.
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
            # Value slides — real contextual photos, NOT gradients
            return (
                f"Cinematic lifestyle photograph related to: {slide_context}. "
                f"Portrait 2:3 ratio, {mode} moody tones, shallow depth of field, "
                f"professional editorial photography, warm lighting, "
                f"slightly dark background for text readability. "
                f"{composition}"
                f"NO TEXT, NO WORDS, NO LETTERS, NO NUMBERS."
            )

    async def _generate_slideshow_post(self, post: dict, post_dir: Path,
                                       palette: dict) -> list[str]:
        """Generate a complete slideshow (6 slides) with Pillow text overlay.

        Returns list of relative asset paths.
        """
        slides_data = post.get("slides", [])
        if not slides_data:
            self.log("No slides array in post — falling back to single image", "warning")
            return []

        content_desc = post.get("content_description", "")
        specs = specs_from_echo(slides_data)
        bg_dir = post_dir / "backgrounds"
        bg_dir.mkdir(parents=True, exist_ok=True)

        # Generate text-free background images
        bg_paths: list[Path] = []
        for j, slide in enumerate(slides_data):
            slide_type = slide.get("type", "value")
            prompt = self._slideshow_bg_prompt(
                slide_type, content_desc, palette,
                headline=slide.get("headline", ""),
                subtext=slide.get("subtext", ""),
            )
            self.log(f"  Generating background {j + 1}/{len(slides_data)}")
            try:
                img_bytes = await generate_image(prompt, size="1024x1792")
                bg_path = bg_dir / f"bg_{j + 1}.png"
                bg_path.write_bytes(img_bytes)
                bg_paths.append(bg_path)
            except Exception as e:
                self.log(f"  Background {j + 1} failed: {e}", "warning")
                # Create a solid-color fallback background
                from PIL import Image
                fallback_bg = palette.get("background_primary", "#0F1B2D")
                img = Image.new("RGB", (1024, 1536), fallback_bg)
                bg_path = bg_dir / f"bg_{j + 1}.png"
                img.save(str(bg_path))
                bg_paths.append(bg_path)

        # Composite text onto backgrounds
        slide_paths = generate_slideshow(bg_paths, specs, post_dir)

        # Return relative paths for the post queue
        day = post.get("day", 1)
        platform = post.get("platform", "tiktok")
        return [
            f"{self.project.id}/content/day{day}_{platform}/{p.name}"
            for p in slide_paths
        ]

    async def execute(self) -> AgentResult:
        self.log("Luna starting content production — generating media assets")

        # Load marketing.json
        mktg_path = settings.outputs_dir / self.project.id / "marketing.json"
        if not mktg_path.exists():
            return AgentResult(success=False, error="No marketing.json found — run marketing phase first")

        with open(mktg_path) as f:
            marketing_data = json.load(f)

        launch_plan = marketing_data.get("launch_plan", [])
        if not launch_plan:
            return AgentResult(
                success=False,
                error="marketing.json has no launch_plan entries",
            )

        # Load trending audio + visual identity
        trending = _load_trending_audio()
        palette = self._load_vi_palette()

        # Create content output directory
        content_dir = settings.outputs_dir / self.project.id / "content"
        content_dir.mkdir(parents=True, exist_ok=True)

        # Track post queue records
        post_records = []
        generated_count = 0
        video_count = 0
        slideshow_count = 0

        for i, post in enumerate(launch_plan):
            day = post.get("day", i + 1)
            platform = post.get("platform", "tiktok")
            fmt_raw = post.get("format", "static").lower()
            hook = post.get("hook", "")
            content_desc = post.get("content_description", "")
            caption = post.get("caption", "")
            cta = post.get("cta", "")
            larry_prompt = post.get("larry_image_prompt", "")

            # Normalize format
            has_slides = bool(post.get("slides"))
            is_slideshow = "slideshow" in fmt_raw or (has_slides and "carousel" in fmt_raw)
            is_video = "video" in fmt_raw or "reel" in fmt_raw
            is_carousel = ("carousel" in fmt_raw or "slideshow" in fmt_raw) and not has_slides

            post_dir = content_dir / f"day{day}_{platform}"
            post_dir.mkdir(parents=True, exist_ok=True)

            asset_paths = []
            post_id = f"post_{self.project.id}_day{day}"

            self.log(f"Day {day} ({platform}): generating assets")

            # Generate assets based on format
            try:
                if is_slideshow and has_slides:
                    # TikTok slideshow: AI backgrounds + Pillow text overlay
                    self.log(f"Day {day}: generating {len(post['slides'])}-slide slideshow")
                    asset_paths = await self._generate_slideshow_post(
                        post, post_dir, palette
                    )
                    slideshow_count += 1

                elif is_video and settings.google_ai_api_key:
                    # Video via Google Veo with style-aware prompt
                    try:
                        from orchestrator.session import generate_video
                        video_prompt = _build_video_prompt(hook, content_desc, larry_prompt)
                        video_bytes = await generate_video(
                            video_prompt, duration=8, aspect_ratio="9:16"
                        )
                        video_path = post_dir / "video.mp4"
                        video_path.write_bytes(video_bytes)
                        asset_paths.append(
                            f"{self.project.id}/content/day{day}_{platform}/video.mp4"
                        )
                        video_count += 1
                        self.log(f"Day {day}: video generated ({len(video_bytes):,} bytes)")
                    except Exception as e:
                        # Fallback to single image
                        self.log(f"Day {day}: video failed ({e}), falling back to image", "warning")
                        img_prompt = _build_image_prompt(larry_prompt, hook, content_desc)
                        img_bytes = await generate_image(img_prompt)
                        img_path = post_dir / "image_1.png"
                        img_path.write_bytes(img_bytes)
                        asset_paths.append(
                            f"{self.project.id}/content/day{day}_{platform}/image_1.png"
                        )

                elif is_carousel:
                    # Generate 3 images for carousel with style-aware prompts
                    for img_num in range(1, 4):
                        slide_prompt = _build_image_prompt(
                            larry_prompt, hook, content_desc,
                            slide_num=img_num, total_slides=3,
                        )
                        img_bytes = await generate_image(slide_prompt)
                        img_path = post_dir / f"image_{img_num}.png"
                        img_path.write_bytes(img_bytes)
                        asset_paths.append(
                            f"{self.project.id}/content/day{day}_{platform}/image_{img_num}.png"
                        )
                    self.log(f"Day {day}: 3 carousel images generated")

                else:
                    # Static / single image with style-aware prompt
                    img_prompt = _build_image_prompt(larry_prompt, hook, content_desc)
                    img_bytes = await generate_image(img_prompt)
                    img_path = post_dir / "image_1.png"
                    img_path.write_bytes(img_bytes)
                    asset_paths.append(
                        f"{self.project.id}/content/day{day}_{platform}/image_1.png"
                    )

                generated_count += 1

            except Exception as e:
                self.log(f"Day {day}: asset generation failed — {e}", "error")
                # Still create the post queue record with no assets

            # Pick suggested audio
            audio = _pick_audio(trending, platform, i)

            # Build post queue record
            record = {
                "id": post_id,
                "project_id": self.project.id,
                "day": day,
                "platform": platform,
                "format": "slideshow" if is_slideshow else fmt_raw,
                "hook": hook,
                "content_description": content_desc,
                "caption": caption,
                "cta": cta,
                "larry_image_prompt": larry_prompt,
                "asset_paths": asset_paths,
                "suggested_audio": (
                    {"title": audio["title"], "artist": audio.get("artist", "")}
                    if audio else None
                ),
                "status": "pending",
                "review_note": "",
                "created_at": _now_iso(),
                "updated_at": _now_iso(),
                "posted_at": None,
            }
            post_records.append(record)

        # Save content_production.json manifest
        manifest = {
            "project_id": self.project.id,
            "generated_at": _now_iso(),
            "total_posts": len(post_records),
            "images_generated": generated_count,
            "videos_generated": video_count,
            "slideshows_generated": slideshow_count,
            "posts": post_records,
        }
        manifest_path = settings.outputs_dir / self.project.id / "content_production.json"
        with open(manifest_path, "w") as f:
            json.dump(manifest, f, indent=2)

        # Seed post queue (idempotent — only overwrites records still in pending)
        self._seed_post_queue(post_records)

        self.log(
            f"Content production complete: {generated_count} posts, "
            f"{slideshow_count} slideshows, {video_count} videos | "
            f"Post queue seeded with {len(post_records)} entries"
        )

        # Mark project as completed — full pipeline done!
        self.project.status = "completed"
        self.save_state()

        return AgentResult(
            success=True,
            next_phase="completed",
            artifacts=[str(manifest_path)],
        )

    def _seed_post_queue(self, records: list[dict]) -> None:
        """Write post records to the post queue file. Idempotent for pending records."""
        settings.post_queue_dir.mkdir(parents=True, exist_ok=True)
        queue_path = settings.post_queue_dir / f"{self.project.id}.json"

        # Load existing queue if present
        existing = {}
        if queue_path.exists():
            try:
                with open(queue_path) as f:
                    for rec in json.load(f):
                        existing[rec["id"]] = rec
            except (json.JSONDecodeError, IOError):
                pass

        # Merge: only overwrite records still in pending status
        for rec in records:
            rid = rec["id"]
            if rid not in existing or existing[rid].get("status") == "pending":
                existing[rid] = rec

        # Atomic write
        final = sorted(existing.values(), key=lambda r: r.get("day", 0))
        tmp = queue_path.with_suffix(".tmp")
        with open(tmp, "w") as f:
            json.dump(final, f, indent=2)
        os.replace(str(tmp), str(queue_path))


register_agent("content_production", ContentProductionAgent)
