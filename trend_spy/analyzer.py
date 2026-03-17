"""Video analysis pipeline: download → ffmpeg keyframes → Claude Vision → Whisper transcript."""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import shutil
import tempfile
from pathlib import Path

import anthropic
import openai

from config.settings import settings
from orchestrator.dispatcher import log_activity
from trend_spy.models import TrendVideo, VideoAnalysis
from trend_spy.storage import (
    list_analyzed_video_ids,
    load_video_analysis,
    now_iso,
    save_video_analysis,
)

logger = logging.getLogger(__name__)

VISION_PROMPT = """Analyze this viral TikTok video's visual strategy. These are keyframes extracted every 2 seconds from a video with {views:,} views and {likes:,} likes.

Video caption: "{description}"

Analyze the frames and return a JSON object with exactly these keys:
{{
    "hook_style": "problem-agitate | did-you-know | pov | question | shocking-stat | before-after | story-time | tutorial | list | reaction",
    "hook_text": "any text visible in the first frame (first 2 seconds), empty string if none",
    "visual_format": "talking_head | green_screen | b_roll | slideshow | screen_recording | text_on_screen | mixed | product_demo",
    "text_overlays": ["list of all visible text overlays across all frames"],
    "text_placement": "center | top_third | bottom_third | mixed | none",
    "scene_count": 0,
    "editing_pace": "fast | medium | slow",
    "cta_style": "follow_for_more | link_in_bio | comment | save_this | none",
    "cta_placement": "end_card | text_overlay | verbal_implied | none",
    "color_palette": ["#hex1", "#hex2", "#hex3"],
    "aesthetic": "clean_minimal | bold_colorful | dark_moody | bright_lifestyle | raw_authentic | professional",
    "audio_type": "voiceover | music_only | asmr_sfx | mix | silent",
    "overall_strategy": "1-2 sentence summary of why this video works and what makes it viral"
}}

Return ONLY the JSON object, no other text."""


async def _download_video(url: str, dest: Path) -> bool:
    """Download TikTok video using yt-dlp."""
    if not url:
        return False
    try:
        proc = await asyncio.create_subprocess_exec(
            "yt-dlp",
            "--no-warnings",
            "--quiet",
            "-o", str(dest),
            url,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        _, stderr = await asyncio.wait_for(proc.communicate(), timeout=60)
        if proc.returncode == 0 and dest.exists():
            return True
        logger.warning(f"yt-dlp failed ({proc.returncode}): {stderr.decode()[:200]}")
    except asyncio.TimeoutError:
        logger.warning("yt-dlp timed out")
    except FileNotFoundError:
        logger.warning("yt-dlp not installed")
    return False


async def _extract_keyframes(
    video_path: Path, output_dir: Path, interval_seconds: int = 2
) -> list[Path]:
    """Extract keyframes using ffmpeg. Returns list of JPEG paths."""
    try:
        proc = await asyncio.create_subprocess_exec(
            "ffmpeg",
            "-i", str(video_path),
            "-vf", f"fps=1/{interval_seconds}",
            "-q:v", "3",
            str(output_dir / "frame_%03d.jpg"),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        await asyncio.wait_for(proc.communicate(), timeout=30)
        frames = sorted(output_dir.glob("frame_*.jpg"))
        return frames[:8]  # cap at 8 frames to control cost
    except asyncio.TimeoutError:
        logger.warning("ffmpeg timed out")
    except FileNotFoundError:
        logger.warning("ffmpeg not installed")
    return []


async def _analyze_frames_gemini(
    frames: list[Path], prompt_text: str, video_id: str
) -> str | None:
    """Analyze frames with Gemini Flash Vision (free tier: 15 RPM, 1M tokens/day)."""
    try:
        from google import genai as gai

        def _sync() -> str:
            client = gai.Client(api_key=settings.google_ai_api_key)
            # Build parts: images + text
            parts = []
            for frame_path in frames:
                img_data = frame_path.read_bytes()
                parts.append({"inline_data": {"mime_type": "image/jpeg", "data": base64.standard_b64encode(img_data).decode()}})
            parts.append({"text": prompt_text})
            response = client.models.generate_content(
                model=settings.gemini_model,
                contents=[{"parts": parts}],
            )
            return response.text or ""

        text = await asyncio.wait_for(asyncio.to_thread(_sync), timeout=60)
        if text:
            logger.info(f"Gemini vision analysis done for {video_id}")
        return text
    except Exception as e:
        logger.warning(f"Gemini vision failed for {video_id}: {e}")
        return None


async def _analyze_frames_anthropic(
    frames: list[Path], prompt_text: str, video_id: str
) -> str | None:
    """Analyze frames with Claude Haiku Vision (paid fallback)."""
    try:
        client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
        content: list[dict] = []
        for frame_path in frames:
            img_data = base64.standard_b64encode(frame_path.read_bytes()).decode()
            content.append({
                "type": "image",
                "source": {"type": "base64", "media_type": "image/jpeg", "data": img_data},
            })
        content.append({"type": "text", "text": prompt_text})

        response = await asyncio.wait_for(
            client.messages.create(
                model=settings.trend_spy_vision_model,
                max_tokens=1024,
                messages=[{"role": "user", "content": content}],
            ),
            timeout=60,
        )
        text = "\n".join(b.text for b in response.content if b.type == "text")
        if text:
            logger.info(f"Anthropic vision analysis done for {video_id}")
        return text
    except Exception as e:
        logger.warning(f"Anthropic vision failed for {video_id}: {e}")
        return None


async def _analyze_frames(
    frames: list[Path], video: TrendVideo
) -> VideoAnalysis | None:
    """Send frames to Gemini Flash Vision (free) or Claude Haiku (fallback)."""
    prompt_text = VISION_PROMPT.format(
        views=video.views,
        likes=video.likes,
        description=video.description[:500],
    )

    # Prefer Gemini Flash (free vision API)
    if settings.google_ai_api_key:
        text = await _analyze_frames_gemini(frames, prompt_text, video.video_id)
    elif settings.anthropic_api_key:
        text = await _analyze_frames_anthropic(frames, prompt_text, video.video_id)
    else:
        logger.warning("No Google AI or Anthropic API key — skipping vision analysis")
        return None

    if not text:
        return None

    try:

        # Parse JSON from response
        if "```json" in text:
            text = text.split("```json")[1].split("```")[0].strip()
        elif "```" in text:
            text = text.split("```")[1].split("```")[0].strip()

        start = text.find("{")
        end = text.rfind("}") + 1
        if start < 0 or end <= 0:
            logger.warning(f"No JSON in vision response for {video.video_id}")
            return None

        data = json.loads(text[start:end])

        return VideoAnalysis(
            video_id=video.video_id,
            analyzed_at=now_iso(),
            frames_analyzed=len(frames),
            hook_style=data.get("hook_style", ""),
            hook_text=data.get("hook_text", ""),
            visual_format=data.get("visual_format", ""),
            text_overlays=data.get("text_overlays", []),
            text_placement=data.get("text_placement", ""),
            scene_count=data.get("scene_count", 0),
            editing_pace=data.get("editing_pace", ""),
            cta_style=data.get("cta_style", ""),
            cta_placement=data.get("cta_placement", ""),
            color_palette=data.get("color_palette", []),
            aesthetic=data.get("aesthetic", ""),
            audio_type=data.get("audio_type", ""),
            overall_strategy=data.get("overall_strategy", ""),
            confidence=0.8,  # base confidence
        )

    except json.JSONDecodeError as e:
        logger.warning(f"Failed to parse vision JSON for {video.video_id}: {e}")
    except Exception as e:
        logger.error(f"Vision analysis failed for {video.video_id}: {e}")
    return None


async def _extract_audio(video_path: Path, output_path: Path) -> bool:
    """Extract audio track from video using ffmpeg."""
    try:
        proc = await asyncio.create_subprocess_exec(
            "ffmpeg", "-y",
            "-i", str(video_path),
            "-vn",  # no video
            "-acodec", "libmp3lame",
            "-ar", "16000",  # 16kHz for Whisper
            "-ac", "1",  # mono
            "-q:a", "5",  # decent quality, small file
            str(output_path),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        await asyncio.wait_for(proc.communicate(), timeout=30)
        return output_path.exists() and output_path.stat().st_size > 1000
    except (asyncio.TimeoutError, FileNotFoundError):
        return False


async def _transcribe_audio(audio_path: Path) -> str:
    """Transcribe audio via Groq Whisper (preferred) or OpenAI Whisper fallback."""
    # Groq: faster + cheaper ($0.02/hr vs OpenAI $0.006/min)
    if settings.groq_api_key:
        try:
            client = openai.AsyncOpenAI(
                api_key=settings.groq_api_key,
                base_url="https://api.groq.com/openai/v1",
            )
            with open(audio_path, "rb") as f:
                transcript = await asyncio.wait_for(
                    client.audio.transcriptions.create(
                        model="whisper-large-v3",
                        file=f,
                        response_format="text",
                    ),
                    timeout=60,
                )
            if transcript:
                logger.info("Transcribed via Groq Whisper")
                return transcript.strip()
        except Exception as e:
            logger.warning(f"Groq transcription failed, trying OpenAI: {e}")

    # Fallback: OpenAI Whisper
    if not settings.openai_api_key:
        logger.info("No Groq or OpenAI API key — skipping transcription")
        return ""
    try:
        client = openai.AsyncOpenAI(api_key=settings.openai_api_key)
        with open(audio_path, "rb") as f:
            transcript = await asyncio.wait_for(
                client.audio.transcriptions.create(
                    model="whisper-1",
                    file=f,
                    response_format="text",
                ),
                timeout=60,
            )
        return transcript.strip() if transcript else ""
    except Exception as e:
        logger.warning(f"Whisper transcription failed: {e}")
        return ""


async def analyze_video(video: TrendVideo) -> VideoAnalysis | None:
    """Full pipeline: download → keyframes → vision analysis."""
    # Skip if already analyzed
    existing = load_video_analysis(video.video_id)
    if existing:
        return existing

    tmpdir = Path(tempfile.mkdtemp(prefix="trendspy_"))
    try:
        video_path = tmpdir / "video.mp4"
        frames_dir = tmpdir / "frames"
        frames_dir.mkdir()

        # Download video
        downloaded = await _download_video(video.url, video_path)
        if not downloaded:
            logger.info(f"Could not download {video.video_id} — skipping analysis")
            return None

        # Extract keyframes
        frames = await _extract_keyframes(video_path, frames_dir)
        if not frames:
            logger.info(f"No keyframes extracted for {video.video_id}")
            return None

        # Extract audio + transcribe in parallel with vision
        audio_path = tmpdir / "audio.mp3"
        transcript = ""
        has_audio = await _extract_audio(video_path, audio_path)
        if has_audio:
            transcript = await _transcribe_audio(audio_path)
            if transcript:
                logger.info(f"Transcribed {video.video_id}: {len(transcript)} chars")

        # Run vision analysis
        analysis = await _analyze_frames(frames, video)
        if analysis:
            analysis.transcript = transcript
            if transcript:
                # Summarize the script's key message in one line
                analysis.transcript_summary = transcript[:200]
            save_video_analysis(analysis)
            logger.info(
                f"Analyzed {video.video_id}: {analysis.hook_style} / "
                f"{analysis.visual_format} / {analysis.aesthetic}"
            )
            log_activity("system", "research", "info",
                         f"Sola analyzed viral video — {analysis.hook_style} hook, "
                         f"{analysis.visual_format} format, {analysis.aesthetic} aesthetic")
        return analysis

    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


async def analyze_batch(videos: list[TrendVideo]) -> int:
    """Analyze a batch of videos. Returns count of successful analyses."""
    already_analyzed = list_analyzed_video_ids()
    to_analyze = [v for v in videos if v.video_id not in already_analyzed]

    if not to_analyze:
        logger.info("No new videos to analyze")
        return 0

    count = 0
    for video in to_analyze:
        result = await analyze_video(video)
        if result:
            count += 1
        await asyncio.sleep(1)  # pace API calls

    logger.info(f"Analyzed {count}/{len(to_analyze)} videos")
    if count:
        log_activity("system", "research", "info",
                     f"Sola finished vision analysis — {count}/{len(to_analyze)} videos analyzed")
    return count
