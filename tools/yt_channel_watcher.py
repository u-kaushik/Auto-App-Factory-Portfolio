"""Lightweight YouTube channel watcher — detects new videos and auto-ingests to KB.

Designed to run as a cron job (daily or on VPS scheduler). Checks configured
channels for new uploads, transcribes them, and inserts into the Supabase
knowledge base. Keeps a local state file to avoid re-checking.

Usage:
    # Check for new videos and ingest
    python tools/yt_channel_watcher.py

    # Dry run (show what would be ingested)
    python tools/yt_channel_watcher.py --dry-run

    # Add a new channel to watch
    python tools/yt_channel_watcher.py --add-channel "https://www.youtube.com/@stevencravotta" --tags "app-marketing,ios,indie-dev"

    # List watched channels
    python tools/yt_channel_watcher.py --list
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

# State file: tracks watched channels and known video IDs
STATE_FILE = Path(__file__).resolve().parent.parent / "state" / "yt_watcher.json"


def _load_state() -> dict:
    if STATE_FILE.exists():
        try:
            with open(STATE_FILE) as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            pass
    return {"channels": {}, "last_check": None}


def _save_state(state: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix(".tmp")
    with open(tmp, "w") as f:
        json.dump(state, f, indent=2)
    import os
    os.replace(str(tmp), str(STATE_FILE))


def _get_channel_videos(channel_url: str) -> list[dict]:
    """Fetch current video list from a channel."""
    import scrapetube

    videos = []
    for v in scrapetube.get_channel(channel_url=channel_url):
        title_runs = v.get("title", {}).get("runs", [{}])
        title = title_runs[0].get("text", "Unknown") if title_runs else "Unknown"
        videos.append({
            "video_id": v["videoId"],
            "title": title,
            "url": f"https://www.youtube.com/watch?v={v['videoId']}",
            "view_count": v.get("viewCountText", {}).get("simpleText", ""),
            "channel_url": channel_url,
        })
    return videos


def add_channel(channel_url: str, tags: list[str]) -> None:
    """Add a channel to the watch list."""
    state = _load_state()
    state["channels"][channel_url] = {
        "tags": tags,
        "known_video_ids": [],
        "added_at": datetime.now(timezone.utc).isoformat(),
    }
    _save_state(state)
    logger.info(f"Added channel: {channel_url} (tags: {tags})")


def list_channels() -> None:
    """Print all watched channels."""
    state = _load_state()
    if not state["channels"]:
        print("No channels being watched. Use --add-channel to add one.")
        return

    print(f"Last check: {state.get('last_check', 'never')}\n")
    for url, info in state["channels"].items():
        known = len(info.get("known_video_ids", []))
        print(f"  {url}")
        print(f"    Tags: {info.get('tags', [])}")
        print(f"    Known videos: {known}")
        print(f"    Added: {info.get('added_at', '?')}")
        print()


def check_and_ingest(dry_run: bool = False) -> dict:
    """Check all channels for new videos and ingest them.

    Returns dict with stats: {channel_url: {new: N, ingested: N, failed: N}}
    """
    # Import the ingestion function from youtube_to_kb
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from tools.youtube_to_kb import process_video

    state = _load_state()
    results = {}

    for channel_url, info in state["channels"].items():
        logger.info(f"Checking {channel_url}...")
        tags = info.get("tags", [])
        known_ids = set(info.get("known_video_ids", []))

        try:
            current_videos = _get_channel_videos(channel_url)
        except Exception as e:
            logger.error(f"Failed to fetch {channel_url}: {e}")
            results[channel_url] = {"new": 0, "ingested": 0, "failed": 1}
            continue

        current_ids = {v["video_id"] for v in current_videos}
        new_ids = current_ids - known_ids

        if not new_ids:
            logger.info(f"  No new videos (total: {len(current_ids)})")
            # Update known IDs in case first run
            info["known_video_ids"] = list(current_ids)
            results[channel_url] = {"new": 0, "ingested": 0, "failed": 0}
            continue

        new_videos = [v for v in current_videos if v["video_id"] in new_ids]
        logger.info(f"  Found {len(new_videos)} new video(s)")

        ingested = 0
        failed = 0
        for video in new_videos:
            logger.info(f"  -> {video['title']}")
            try:
                ok = process_video(video, tags, dry_run)
                if ok:
                    ingested += 1
                else:
                    # Already existed or empty transcript — still mark as known
                    pass
            except Exception as e:
                logger.error(f"    Failed: {e}")
                failed += 1

            time.sleep(4)  # Rate limiting

        # Update known video IDs (all current, not just new)
        info["known_video_ids"] = list(current_ids)
        results[channel_url] = {"new": len(new_videos), "ingested": ingested, "failed": failed}

    state["last_check"] = datetime.now(timezone.utc).isoformat()
    if not dry_run:
        _save_state(state)

    return results


def seed_known_ids() -> None:
    """Seed known_video_ids for all channels without fetching transcripts.

    Use this after first bulk ingestion to mark all existing videos as known,
    so only truly new uploads trigger ingestion.
    """
    state = _load_state()

    for channel_url, info in state["channels"].items():
        logger.info(f"Seeding known IDs for {channel_url}...")
        try:
            videos = _get_channel_videos(channel_url)
            info["known_video_ids"] = [v["video_id"] for v in videos]
            logger.info(f"  Seeded {len(videos)} video IDs")
        except Exception as e:
            logger.error(f"  Failed: {e}")

    _save_state(state)


def main():
    parser = argparse.ArgumentParser(description="YouTube channel watcher + auto-KB ingestion")
    parser.add_argument("--dry-run", action="store_true", help="Show what would be ingested")
    parser.add_argument("--add-channel", help="Add a channel URL to watch")
    parser.add_argument("--tags", default="", help="Tags for --add-channel (comma-separated)")
    parser.add_argument("--list", action="store_true", help="List watched channels")
    parser.add_argument("--seed", action="store_true", help="Seed known IDs (run after bulk ingestion)")
    args = parser.parse_args()

    if args.list:
        list_channels()
        return

    if args.add_channel:
        tags = [t.strip() for t in args.tags.split(",") if t.strip()]
        add_channel(args.add_channel, tags)
        return

    if args.seed:
        seed_known_ids()
        return

    # Default: check all channels for new videos
    results = check_and_ingest(dry_run=args.dry_run)

    # Summary
    total_new = sum(r["new"] for r in results.values())
    total_ingested = sum(r["ingested"] for r in results.values())
    total_failed = sum(r["failed"] for r in results.values())
    logger.info(f"\nSummary: {total_new} new, {total_ingested} ingested, {total_failed} failed")


if __name__ == "__main__":
    main()
