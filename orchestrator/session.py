"""Spawns Claude API and CLI sessions for sub-agents."""

import asyncio
import json
import logging
import os
import shutil
import subprocess
from pathlib import Path
from typing import Optional

import anthropic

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
    """Send a prompt to Claude API and return the response text.

    Used for reasoning tasks: research, ideation, quality gates, monetization.
    Falls back to Claude Code CLI (OAuth) if no API key is configured.
    """
    model = model or settings.routing_model
    timeout = timeout or settings.agent_routing_timeout_seconds

    # Fall back to CLI when no API key — uses Claude Code OAuth subscription
    if not settings.anthropic_api_key:
        full_prompt = f"{system_prompt}\n\n{prompt}".strip() if system_prompt else prompt
        # Only Claude models work with the CLI — remap foreign models (e.g. codex-5.3) to routing model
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

    client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)

    messages = [{"role": "user", "content": prompt}]
    kwargs = {
        "model": model,
        "max_tokens": max_tokens,
        "messages": messages,
    }
    if system_prompt:
        kwargs["system"] = system_prompt

    try:
        response = await asyncio.wait_for(
            client.messages.create(**kwargs),
            timeout=timeout,
        )
        # Extract text from response
        text_parts = []
        for block in response.content:
            if block.type == "text":
                text_parts.append(block.text)
        return "\n".join(text_parts)
    except asyncio.TimeoutError:
        logger.error(f"API session timed out after {timeout}s")
        raise
    except anthropic.APIError as e:
        logger.error(f"Anthropic API error: {e}")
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


def load_prompt_template(phase: str) -> str:
    """Load a prompt template from the prompts directory."""
    path = settings.prompts_dir / f"{phase}.md"
    if not path.exists():
        logger.warning(f"Prompt template not found: {path}")
        return ""
    return path.read_text()
