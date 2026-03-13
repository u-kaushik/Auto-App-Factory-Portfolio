"""Spawns Claude API and CLI sessions for sub-agents."""

import asyncio
import base64
import logging
import os
import shutil
import subprocess
from pathlib import Path
from typing import Optional

import anthropic
import openai

from config.settings import settings

logger = logging.getLogger(__name__)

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
    client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
    messages = [{"role": "user", "content": prompt}]
    kwargs = {"model": model, "max_tokens": max_tokens, "messages": messages}
    if system_prompt:
        kwargs["system"] = system_prompt

    try:
        response = await asyncio.wait_for(client.messages.create(**kwargs), timeout=timeout)
        return "\n".join(b.text for b in response.content if b.type == "text")
    except asyncio.TimeoutError:
        logger.error(f"Anthropic API session timed out after {timeout}s")
        raise
    except anthropic.APIError as e:
        logger.error(f"Anthropic API error: {e}")
        raise


async def _run_openai_session(
    prompt: str,
    system_prompt: str,
    model: str,
    max_tokens: int,
    timeout: Optional[int],
) -> str:
    """Call the OpenAI API (used for Iris / codex review model)."""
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
        return {
            "success": False,
            "output": "",
            "error": f"CLI session timed out after {timeout}s",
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
    """Generate an image. Tries DALL-E 3 first, falls back to Google Imagen.

    size: "1024x1024" for icons, "1024x1792" for portrait screenshots.
    Returns raw PNG bytes.
    """
    if settings.openai_api_key:
        try:
            return await _generate_dalle(prompt, size)
        except Exception as e:
            logger.warning(f"DALL-E 3 failed: {e} — trying Google Imagen")

    if settings.google_ai_api_key:
        try:
            aspect = "9:16" if size == "1024x1792" else "1:1"
            return await _generate_imagen(prompt, aspect)
        except Exception as e:
            logger.error(f"Google Imagen also failed: {e}")
            raise

    raise RuntimeError("No image generation key configured (OPENAI_API_KEY or GOOGLE_AI_API_KEY)")


async def _generate_dalle(prompt: str, size: str) -> bytes:
    client = openai.AsyncOpenAI(api_key=settings.openai_api_key)
    response = await client.images.generate(
        model="dall-e-3",
        prompt=prompt[:4000],
        n=1,
        size=size,
        quality="standard",
        response_format="b64_json",
    )
    return base64.b64decode(response.data[0].b64_json)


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


def load_prompt_template(phase: str) -> str:
    """Load a prompt template from the prompts directory."""
    path = settings.prompts_dir / f"{phase}.md"
    if not path.exists():
        logger.warning(f"Prompt template not found: {path}")
        return ""
    return path.read_text()
