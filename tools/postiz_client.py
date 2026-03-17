"""Postiz API client — auto-post approved content via Dash (Channel Deployment).

Handles image uploads, post creation, and scheduling. Runs as a scheduler job
that picks up approved posts from the queue and publishes them via Postiz.
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

from config.settings import settings

logger = logging.getLogger(__name__)

# Rate limits
MAX_POSTS_PER_TICK = 3
POST_SPACING_MINUTES = 120  # 2 hours between scheduled posts


class PostizClient:
    """Async client for the Postiz public API."""

    def __init__(self, api_key: str, base_url: str = "https://postiz.kaush.co"):
        self.base_url = base_url.rstrip("/")
        self.headers = {
            "Authorization": api_key,
            "Accept": "application/json",
        }

    async def list_integrations(self) -> list[dict]:
        """List all connected social media integrations."""
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(
                f"{self.base_url}/public/v1/integrations",
                headers=self.headers,
            )
            resp.raise_for_status()
            return resp.json()

    async def upload_image(self, image_path: Path) -> str:
        """Upload an image file and return the media ID/URL."""
        async with httpx.AsyncClient(timeout=60) as client:
            with open(image_path, "rb") as f:
                resp = await client.post(
                    f"{self.base_url}/public/v1/upload",
                    headers=self.headers,
                    files={"file": (image_path.name, f, "image/png")},
                )
            resp.raise_for_status()
            data = resp.json()
            # Postiz returns the media URL or ID
            return data.get("url") or data.get("id") or data.get("path", "")

    async def upload_images(self, paths: list[Path]) -> list[str]:
        """Upload multiple images, return list of media IDs/URLs."""
        results = []
        for path in paths:
            media_id = await self.upload_image(path)
            results.append(media_id)
        return results

    async def create_post(
        self,
        content: str,
        media_ids: list[str],
        integration_ids: list[str],
        schedule_at: str | None = None,
    ) -> dict:
        """Create a post (immediate or scheduled).

        Args:
            content: Post caption/text.
            media_ids: List of uploaded media URLs/IDs.
            integration_ids: Which Postiz integrations to post to.
            schedule_at: ISO datetime for scheduling. None = post immediately.

        Returns:
            Postiz post response dict.
        """
        payload: dict = {
            "content": content,
            "integration": integration_ids,
            "image": media_ids,
            "type": "image",
        }
        if schedule_at:
            payload["date"] = schedule_at

        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                f"{self.base_url}/public/v1/posts",
                headers={**self.headers, "Content-Type": "application/json"},
                json=payload,
            )
            resp.raise_for_status()
            return resp.json()

    async def get_post(self, post_id: str) -> dict:
        """Get post details by ID."""
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(
                f"{self.base_url}/public/v1/posts/{post_id}",
                headers=self.headers,
            )
            resp.raise_for_status()
            return resp.json()


def _find_integration_ids(integrations: list[dict], platform: str) -> list[str]:
    """Find Postiz integration IDs matching a platform (e.g. 'tiktok')."""
    matches = []
    for integ in integrations:
        provider = (integ.get("providerIdentifier") or integ.get("type", "")).lower()
        if platform.lower() in provider:
            matches.append(integ["id"])
    return matches


def _next_slot(base: datetime, index: int) -> str:
    """Calculate the next available posting slot (spaced 2h apart)."""
    slot = base + timedelta(minutes=POST_SPACING_MINUTES * index)
    return slot.isoformat()


def _load_all_post_queues() -> list[tuple[str, list[dict]]]:
    """Load all project post queues. Returns list of (project_id, records)."""
    queue_dir = settings.post_queue_dir
    if not queue_dir.exists():
        return []

    results = []
    for f in queue_dir.glob("*.json"):
        project_id = f.stem
        try:
            with open(f) as fh:
                records = json.load(fh)
            results.append((project_id, records))
        except (json.JSONDecodeError, IOError):
            continue
    return results


def _save_queue_file(project_id: str, records: list[dict]) -> None:
    """Atomic save of a post queue file."""
    queue_path = settings.post_queue_dir / f"{project_id}.json"
    tmp = queue_path.with_suffix(".tmp")
    with open(tmp, "w") as f:
        json.dump(records, f, indent=2)
    os.replace(str(tmp), str(queue_path))


async def postiz_tick() -> None:
    """Scheduler job: find approved posts, upload to Postiz, mark as scheduled.

    Runs every 30 minutes when postiz_enabled is True. Picks up posts with
    status 'approved', uploads images, creates scheduled posts in Postiz,
    and updates status to 'scheduled'.
    """
    if not settings.postiz_api_key:
        return

    client = PostizClient(settings.postiz_api_key, settings.postiz_base_url)

    # Get available integrations
    try:
        integrations = await client.list_integrations()
    except Exception as e:
        logger.error("Postiz: failed to list integrations: %s", e)
        return

    if not integrations:
        logger.warning("Postiz: no integrations connected")
        return

    # Find approved posts across all projects
    posts_sent = 0
    base_time = datetime.now(timezone.utc) + timedelta(minutes=10)  # start 10min from now

    for project_id, records in _load_all_post_queues():
        if posts_sent >= MAX_POSTS_PER_TICK:
            break

        modified = False
        for rec in records:
            if posts_sent >= MAX_POSTS_PER_TICK:
                break
            if rec.get("status") != "approved":
                continue

            platform = rec.get("platform", "tiktok")
            integration_ids = _find_integration_ids(integrations, platform)
            if not integration_ids:
                logger.warning(
                    "Postiz: no %s integration found for post %s",
                    platform, rec.get("id"),
                )
                continue

            # Resolve asset paths to absolute paths
            asset_paths = []
            for rel_path in rec.get("asset_paths", []):
                abs_path = settings.outputs_dir / rel_path
                if abs_path.exists():
                    asset_paths.append(abs_path)

            if not asset_paths:
                logger.warning("Postiz: no assets found for post %s", rec.get("id"))
                continue

            try:
                # Upload images
                media_ids = await client.upload_images(asset_paths)

                # Create scheduled post
                schedule_at = _next_slot(base_time, posts_sent)
                caption = rec.get("caption", "")
                result = await client.create_post(
                    content=caption,
                    media_ids=media_ids,
                    integration_ids=integration_ids,
                    schedule_at=schedule_at,
                )

                # Update queue record
                rec["status"] = "scheduled"
                rec["postiz_post_id"] = result.get("id", "")
                rec["scheduled_at"] = schedule_at
                rec["updated_at"] = datetime.now(timezone.utc).isoformat()
                modified = True
                posts_sent += 1

                logger.info(
                    "Postiz: scheduled post %s for %s at %s",
                    rec.get("id"), platform, schedule_at,
                )

            except Exception as e:
                logger.error(
                    "Postiz: failed to schedule post %s: %s",
                    rec.get("id"), e,
                )

        if modified:
            _save_queue_file(project_id, records)

    if posts_sent:
        logger.info("Postiz tick: scheduled %d posts", posts_sent)
