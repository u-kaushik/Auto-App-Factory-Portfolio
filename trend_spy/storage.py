"""Atomic JSON I/O for TikTok trend data."""

from __future__ import annotations

import json
import os
from datetime import date, datetime, timezone
from pathlib import Path

from config.settings import settings
from trend_spy.models import (
    CategorySnapshot,
    TrendIndex,
    VideoAnalysis,
    WeeklyPatterns,
)

TRENDS_DIR = settings.tiktok_trends_dir


def _atomic_write(path: Path, data: dict | list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2)
    os.replace(str(tmp), str(path))


def _load_json(path: Path) -> dict | list | None:
    if path.exists():
        try:
            with open(path) as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            pass
    return None


# --- Category snapshots ---

def save_category_snapshot(snapshot: CategorySnapshot) -> None:
    cat_dir = TRENDS_DIR / snapshot.category
    path = cat_dir / f"{snapshot.date}.json"
    _atomic_write(path, snapshot.model_dump())


def load_category_snapshot(category: str, dt: str) -> CategorySnapshot | None:
    path = TRENDS_DIR / category / f"{dt}.json"
    data = _load_json(path)
    return CategorySnapshot(**data) if data else None


def load_latest_snapshot(category: str) -> CategorySnapshot | None:
    cat_dir = TRENDS_DIR / category
    if not cat_dir.exists():
        return None
    files = sorted(cat_dir.glob("*.json"), reverse=True)
    for f in files:
        data = _load_json(f)
        if data:
            return CategorySnapshot(**data)
    return None


# --- Video analysis ---

def save_video_analysis(analysis: VideoAnalysis) -> None:
    path = TRENDS_DIR / "analysis" / f"{analysis.video_id}.json"
    _atomic_write(path, analysis.model_dump())


def load_video_analysis(video_id: str) -> VideoAnalysis | None:
    path = TRENDS_DIR / "analysis" / f"{video_id}.json"
    data = _load_json(path)
    return VideoAnalysis(**data) if data else None


def list_analyzed_video_ids() -> set[str]:
    analysis_dir = TRENDS_DIR / "analysis"
    if not analysis_dir.exists():
        return set()
    return {f.stem for f in analysis_dir.glob("*.json")}


# --- Index ---

def load_index() -> TrendIndex:
    path = TRENDS_DIR / "index.json"
    data = _load_json(path)
    return TrendIndex(**data) if data else TrendIndex()


def save_index(index: TrendIndex) -> None:
    _atomic_write(TRENDS_DIR / "index.json", index.model_dump())


# --- Weekly patterns ---

def save_weekly_patterns(patterns: WeeklyPatterns) -> None:
    path = TRENDS_DIR / "patterns" / f"{patterns.category}_{patterns.week}.json"
    _atomic_write(path, patterns.model_dump())


def load_weekly_patterns(category: str, week: str | None = None) -> WeeklyPatterns | None:
    if week:
        path = TRENDS_DIR / "patterns" / f"{category}_{week}.json"
        data = _load_json(path)
        return WeeklyPatterns(**data) if data else None
    # Load latest
    pat_dir = TRENDS_DIR / "patterns"
    if not pat_dir.exists():
        return None
    files = sorted(pat_dir.glob(f"{category}_*.json"), reverse=True)
    for f in files:
        data = _load_json(f)
        if data:
            return WeeklyPatterns(**data)
    return None


# --- Helpers ---

def get_known_video_ids(category: str, days_back: int = 7) -> set[str]:
    """Get all video IDs already tracked for a category in the last N days."""
    cat_dir = TRENDS_DIR / category
    if not cat_dir.exists():
        return set()
    ids: set[str] = set()
    today = date.today()
    for f in cat_dir.glob("*.json"):
        try:
            file_date = date.fromisoformat(f.stem)
            if (today - file_date).days <= days_back:
                data = _load_json(f)
                if data and "videos" in data:
                    ids.update(v["video_id"] for v in data["videos"])
        except ValueError:
            continue
    return ids


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
