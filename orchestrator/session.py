"""Spawns Claude API and CLI sessions for sub-agents."""

import asyncio

import logging
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import anthropic
import openai

from config.settings import settings

logger = logging.getLogger(__name__)


# --- Token / cost tracking ---

# Approximate $/1M token pricing (input, output) — update as prices change
MODEL_PRICING: dict[str, tuple[float, float]] = {
    "claude-opus-4-6":    (15.0, 75.0),
    "claude-sonnet-4-6":  (3.0,  15.0),
    "claude-haiku-4-5":   (0.80,  4.0),
    "gpt-5.3-codex":      (2.0,   8.0),   # estimate
    "gemini-2.0-flash":   (0.10,  0.40),
}


@dataclass
class TokenUsage:
    """Token usage from a single API call."""
    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0

    def estimate_cost(self) -> float:
        pricing = MODEL_PRICING.get(self.model, (5.0, 15.0))  # default mid-range
        self.cost_usd = (
            self.input_tokens * pricing[0] / 1_000_000
            + self.output_tokens * pricing[1] / 1_000_000
        )
        return self.cost_usd


# Last usage from the most recent API call (agents read this after each call)
_last_usage: TokenUsage = TokenUsage()


def get_last_usage() -> TokenUsage:
    """Return token usage from the most recent API call."""
    return _last_usage

# Common locations where Claude Code CLI is installed
_CLAUDE_SEARCH_PATHS = [
    os.path.expandvars(r"%APPDATA%\npm"),           # Windows npm global
    os.path.expanduser("~/.local/bin"),              # Linux/macOS npm/brew
    "/usr/local/bin",
    "/opt/homebrew/bin",
]


def _find_claude_exe() -> str:
    """Locate the claude CLI executable, checking common install paths."""
    # Try PATH first
    found = shutil.which("claude")
    if found:
        return found

    # Try well-known directories
    for directory in _CLAUDE_SEARCH_PATHS:
        for name in ("claude.cmd", "claude"):
            candidate = os.path.join(directory, name)
            if os.path.isfile(candidate):
                logger.info(f"Found claude CLI at: {candidate}")
                return candidate

    return "claude"  # let subprocess raise FileNotFoundError with clear message


async def run_api_session(
    prompt: str,
    system_prompt: str = "",
    model: Optional[str] = None,
    max_tokens: int = 4096,
    timeout: Optional[int] = None,
) -> str:
    """Send a prompt to the appropriate AI API and return the response text.

    Routing:
      - Non-Claude models (e.g. codex-5.3) → OpenAI API if OPENAI_API_KEY set
      - Claude models + ANTHROPIC_API_KEY set → Anthropic API
      - Anything else → Claude Code CLI (OAuth fallback)
    """
    model = model or settings.routing_model
    timeout = timeout or settings.agent_routing_timeout_seconds

    is_openai_model = not model.startswith("claude-")

    # Route non-Claude models to OpenAI when key is available
    if is_openai_model and settings.openai_api_key:
        return await _run_openai_session(prompt, system_prompt, model, max_tokens, timeout)

    # Fall back to CLI when no Anthropic API key — uses Claude Code OAuth subscription
    if not settings.anthropic_api_key:
        full_prompt = f"{system_prompt}\n\n{prompt}".strip() if system_prompt else prompt
        cli_model = model if model.startswith("claude-") else settings.routing_model
        result = await run_cli_session(
            prompt=full_prompt,
            working_dir=Path("."),
            timeout=timeout,
            model=cli_model,
        )
        if not result["success"]:
            raise RuntimeError(result["error"])
        return result["output"]

    # Anthropic API path
    global _last_usage
    client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
    messages = [{"role": "user", "content": prompt}]
    kwargs = {"model": model, "max_tokens": max_tokens, "messages": messages}
    if system_prompt:
        kwargs["system"] = system_prompt

    try:
        response = await asyncio.wait_for(client.messages.create(**kwargs), timeout=timeout)
        usage = TokenUsage(
            model=model,
            input_tokens=getattr(response.usage, "input_tokens", 0),
            output_tokens=getattr(response.usage, "output_tokens", 0),
        )
        usage.estimate_cost()
        _last_usage = usage
        logger.info(f"Anthropic [{model}] tokens: {usage.input_tokens}in/{usage.output_tokens}out = ${usage.cost_usd:.4f}")
        return "\n".join(b.text for b in response.content if b.type == "text")
    except asyncio.TimeoutError:
        logger.error(f"Anthropic API session timed out after {timeout}s")
        raise
    except anthropic.APIError as e:
        logger.error(f"Anthropic API error: {e}")
        raise


async def run_research_session(
    prompt: str,
    system_prompt: str = "",
    model: Optional[str] = None,
    max_tokens: int = 4096,
    timeout: Optional[int] = None,
    max_searches: int = 5,
) -> str:
    """Run an Anthropic API session with web search enabled.

    Uses Anthropic's native web_search server tool — searches are executed
    server-side within the same API call. No agentic loop needed.
    Falls back to regular run_api_session() if no Anthropic API key.
    """
    model = model or settings.routing_model
    timeout = timeout or settings.agent_routing_timeout_seconds

    # Web search requires Anthropic API — fall back to regular session otherwise
    if not settings.anthropic_api_key:
        return await run_api_session(prompt, system_prompt, model, max_tokens, timeout)

    global _last_usage
    client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)

    messages = [{"role": "user", "content": prompt}]
    kwargs = {
        "model": model,
        "max_tokens": max_tokens,
        "messages": messages,
        "tools": [
            {"type": "web_search_20250305", "name": "web_search", "max_uses": max_searches}
        ],
    }
    if system_prompt:
        kwargs["system"] = system_prompt

    try:
        response = await asyncio.wait_for(client.messages.create(**kwargs), timeout=timeout)

        usage = TokenUsage(
            model=model,
            input_tokens=getattr(response.usage, "input_tokens", 0),
            output_tokens=getattr(response.usage, "output_tokens", 0),
        )
        usage.estimate_cost()
        _last_usage = usage

        # Log search count if available
        search_count = 0
        stu = getattr(response.usage, "server_tool_use", None)
        if stu:
            search_count = getattr(stu, "web_search_requests", 0)
        logger.info(
            f"Research [{model}] tokens: {usage.input_tokens}in/{usage.output_tokens}out "
            f"= ${usage.cost_usd:.4f} | {search_count} web searches"
        )

        # Extract text blocks only (skip server_tool_use and web_search_tool_result)
        return "\n".join(b.text for b in response.content if b.type == "text")

    except asyncio.TimeoutError:
        logger.error(f"Research session timed out after {timeout}s")
        raise
    except anthropic.APIError as e:
        logger.error(f"Research API error: {e}")
        raise


async def _run_openai_session(
    prompt: str,
    system_prompt: str,
    model: str,
    max_tokens: int,
    timeout: Optional[int],
) -> str:
    """Call the OpenAI API (used for Iris / codex review model)."""
    global _last_usage
    client = openai.AsyncOpenAI(api_key=settings.openai_api_key)

    # Codex models use the Responses API, not Chat Completions
    is_codex = "codex" in model.lower()

    try:
        if is_codex:
            full_prompt = f"{system_prompt}\n\n{prompt}" if system_prompt else prompt
            response = await asyncio.wait_for(
                client.responses.create(
                    model=model,
                    input=full_prompt,
                ),
                timeout=timeout,
            )
            # Codex Responses API usage
            u = getattr(response, "usage", None)
            usage = TokenUsage(
                model=model,
                input_tokens=getattr(u, "input_tokens", 0) if u else 0,
                output_tokens=getattr(u, "output_tokens", 0) if u else 0,
            )
            usage.estimate_cost()
            _last_usage = usage
            logger.info(f"OpenAI [{model}] tokens: {usage.input_tokens}in/{usage.output_tokens}out = ${usage.cost_usd:.4f}")
            return response.output_text or ""
        else:
            messages = []
            if system_prompt:
                messages.append({"role": "system", "content": system_prompt})
            messages.append({"role": "user", "content": prompt})
            response = await asyncio.wait_for(
                client.chat.completions.create(
                    model=model,
                    messages=messages,
                    max_completion_tokens=max_tokens,
                ),
                timeout=timeout,
            )
            # Chat Completions usage
            u = response.usage
            usage = TokenUsage(
                model=model,
                input_tokens=u.prompt_tokens if u else 0,
                output_tokens=u.completion_tokens if u else 0,
            )
            usage.estimate_cost()
            _last_usage = usage
            logger.info(f"OpenAI [{model}] tokens: {usage.input_tokens}in/{usage.output_tokens}out = ${usage.cost_usd:.4f}")
            return response.choices[0].message.content or ""
    except asyncio.TimeoutError:
        logger.error(f"OpenAI session timed out after {timeout}s")
        raise
    except openai.APIError as e:
        logger.error(f"OpenAI API error: {e}")
        raise


async def run_cli_session(
    prompt: str,
    working_dir: Path,
    timeout: Optional[int] = None,
    model: Optional[str] = None,
) -> dict:
    """Spawn a Claude Code CLI session for code generation.

    Used for the builder agent which needs file I/O tool use.
    Returns dict with 'success', 'output', and 'error' keys.
    """
    timeout = timeout or settings.agent_timeout_seconds
    model = model or settings.build_model
    working_dir.mkdir(parents=True, exist_ok=True)

    claude_exe = _find_claude_exe()
    # Pass prompt via stdin to avoid Windows arg truncation on multi-line prompts
    cmd = [
        claude_exe,
        "--print",
        "--dangerously-skip-permissions",
        "--model", model,
        "--max-turns", str(settings.agent_max_turns),
    ]

    try:
        process = await asyncio.create_subprocess_exec(
            *cmd,
            cwd=str(working_dir),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

        stdout, stderr = await asyncio.wait_for(
            process.communicate(input=prompt.encode("utf-8")),
            timeout=timeout,
        )

        output = stdout.decode("utf-8", errors="replace")
        error = stderr.decode("utf-8", errors="replace")

        if error:
            logger.warning(f"CLI stderr: {error[:500]}")
        if process.returncode != 0:
            logger.error(f"CLI exited with rc={process.returncode}: {error[:500]}")

        return {
            "success": process.returncode == 0,
            "output": output,
            "error": error if process.returncode != 0 else "",
            "return_code": process.returncode,
        }
    except asyncio.TimeoutError:
        logger.error(f"CLI session timed out after {timeout}s")
        if process:
            process.kill()
            # Wait briefly to collect any buffered stderr
            try:
                _, stderr = await asyncio.wait_for(process.communicate(), timeout=3)
                stderr_text = stderr.decode("utf-8", errors="replace") if stderr else ""
                if stderr_text:
                    logger.error(f"CLI stderr on timeout: {stderr_text[:500]}")
            except Exception:
                stderr_text = ""
        else:
            stderr_text = ""
        return {
            "success": False,
            "output": "",
            "error": f"CLI session timed out after {timeout}s. {stderr_text}".strip(),
            "return_code": -1,
        }
    except FileNotFoundError:
        logger.error("Claude CLI not found. Ensure 'claude' is in PATH.")
        return {
            "success": False,
            "output": "",
            "error": "Claude CLI not found in PATH",
            "return_code": -1,
        }


async def generate_image(prompt: str, size: str = "1024x1024") -> bytes:
    """Generate an image via Nano Banana Pro, with Imagen fallback.

    size: "1024x1024" for icons, "1024x1792" for portrait screenshots.
    Returns raw PNG bytes.
    """
    if settings.google_ai_api_key:
        try:
            return await _generate_nanobanana(prompt, size)
        except Exception as e:
            logger.warning(f"Nano Banana Pro failed: {e} — trying Imagen fallback")

        try:
            aspect = "9:16" if size == "1024x1792" else "1:1"
            return await _generate_imagen(prompt, aspect)
        except Exception as e:
            logger.error(f"Imagen also failed: {e}")
            raise

    raise RuntimeError("No GOOGLE_AI_API_KEY configured for image generation")


async def _generate_nanobanana(prompt: str, size: str) -> bytes:
    """Generate image via Nano Banana Pro (gemini-3-pro-image-preview)."""
    try:
        from google import genai as gai
    except ImportError:
        raise RuntimeError("google-genai not installed. Run: pip install google-genai")

    def _sync() -> bytes:
        client = gai.Client(api_key=settings.google_ai_api_key)
        response = client.models.generate_content(
            model="gemini-3-pro-image-preview",
            contents=prompt,
        )
        for part in response.parts:
            if part.inline_data is not None:
                return part.inline_data.data
        raise RuntimeError("Nano Banana Pro returned no image parts")

    return await asyncio.to_thread(_sync)


async def _generate_imagen(prompt: str, aspect_ratio: str) -> bytes:
    try:
        from google import genai as gai
        from google.genai import types as gtypes
    except ImportError:
        raise RuntimeError("google-genai not installed. Run: pip install google-genai")

    def _sync() -> bytes:
        client = gai.Client(api_key=settings.google_ai_api_key)
        result = client.models.generate_images(
            model="imagen-3.0-generate-001",
            prompt=prompt,
            config=gtypes.GenerateImagesConfig(
                number_of_images=1,
                aspect_ratio=aspect_ratio,
            ),
        )
        return result.generated_images[0].image.image_bytes

    return await asyncio.to_thread(_sync)


async def generate_video(prompt: str, duration: int = 8,
                         aspect_ratio: str = "9:16", timeout: int = 300) -> bytes:
    """Generate short video via Google Veo (gemini API). Returns MP4 bytes.

    Uses the same GOOGLE_AI_API_KEY as image generation.
    aspect_ratio: "9:16" for portrait (TikTok/Reels), "16:9" for landscape.
    duration: 4, 6, or 8 seconds.
    """
    if not settings.google_ai_api_key:
        raise RuntimeError("No GOOGLE_AI_API_KEY configured for video generation")

    def _sync() -> bytes:
        import time
        try:
            from google import genai as gai
            from google.genai import types as gtypes
        except ImportError:
            raise RuntimeError("google-genai not installed. Run: pip install google-genai")

        client = gai.Client(api_key=settings.google_ai_api_key)

        # Clamp duration to Veo's supported values
        veo_duration = str(min(8, max(4, duration)))

        operation = client.models.generate_videos(
            model="veo-3.1-generate-preview",
            prompt=prompt,
            config=gtypes.GenerateVideosConfig(
                aspect_ratio=aspect_ratio,
                duration_seconds=veo_duration,
            ),
        )

        # Poll for completion
        elapsed = 0
        while not operation.done:
            time.sleep(10)
            elapsed += 10
            if elapsed >= timeout:
                raise RuntimeError(f"Veo timed out after {timeout}s")
            operation = client.operations.get(operation)

        generated_video = operation.response.generated_videos[0]
        # Download and return bytes
        client.files.download(file=generated_video.video)
        generated_video.video.save("/tmp/veo_output.mp4")
        with open("/tmp/veo_output.mp4", "rb") as f:
            return f.read()

    return await asyncio.to_thread(_sync)


def load_prompt_template(phase: str) -> str:
    """Load a prompt template from the prompts directory."""
    path = settings.prompts_dir / f"{phase}.md"
    if not path.exists():
        logger.warning(f"Prompt template not found: {path}")
        return ""
    return path.read_text()
