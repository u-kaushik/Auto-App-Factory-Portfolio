"""TikTok Trends dashboard routes — sub-tabs: Trends, Patterns, Winners."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from fastapi.templating import Jinja2Templates

from trend_spy.backends import CATEGORIES
from trend_spy.storage import (
    load_index,
    load_latest_snapshot,
    load_video_analysis,
    load_weekly_patterns,
)

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))

CATEGORY_META = {
    "health_fitness": {"name": "Health & Fitness", "color": "rose", "icon": "M4.318 6.318a4.5 4.5 0 000 6.364L12 20.364l7.682-7.682a4.5 4.5 0 00-6.364-6.364L12 7.636l-1.318-1.318a4.5 4.5 0 00-6.364 0z"},
    "home_lifestyle": {"name": "Home & Lifestyle", "color": "amber", "icon": "M3 12l2-2m0 0l7-7 7 7M5 10v10a1 1 0 001 1h3m10-11l2 2m-2-2v10a1 1 0 01-1 1h-3m-6 0a1 1 0 001-1v-4a1 1 0 011-1h2a1 1 0 011 1v4a1 1 0 001 1m-6 0h6"},
    "productivity": {"name": "Productivity", "color": "blue", "icon": "M13 10V3L4 14h7v7l9-11h-7z"},
    "personal_finance": {"name": "Personal Finance", "color": "emerald", "icon": "M12 8c-1.657 0-3 .895-3 2s1.343 2 3 2 3 .895 3 2-1.343 2-3 2m0-8c1.11 0 2.08.402 2.599 1M12 8V7m0 1v8m0 0v1m0-1c-1.11 0-2.08-.402-2.599-1M21 12a9 9 0 11-18 0 9 9 0 0118 0z"},
    "tech_apps": {"name": "Tech & Apps", "color": "violet", "icon": "M12 18h.01M8 21h8a2 2 0 002-2V5a2 2 0 00-2-2H8a2 2 0 00-2 2v14a2 2 0 002 2z"},
    "food_cooking": {"name": "Food & Cooking", "color": "orange", "icon": "M17.657 18.657A8 8 0 016.343 7.343S7 9 9 10c0-2 .5-5 2.986-7C14 5 16.09 5.777 17.656 7.343A7.975 7.975 0 0120 13a7.975 7.975 0 01-2.343 5.657z"},
    "gardening": {"name": "Gardening", "color": "green", "icon": "M5 3v4M3 5h4M6 17v4m-2-2h4m5-16l2.286 6.857L21 12l-5.714 2.143L13 21l-2.286-6.857L5 12l5.714-2.143L13 3z"},
}


def _load_trends_data(category: str = "all") -> dict:
    """Shared data loader for all trends sub-tabs."""
    index = load_index()
    categories_data: list[dict] = []
    videos_with_analysis: list[dict] = []

    # Always load all categories (for filter bar + patterns)
    for cat in CATEGORIES:
        snapshot = load_latest_snapshot(cat)
        patterns = load_weekly_patterns(cat)
        meta = CATEGORY_META.get(cat, {"name": cat, "color": "gray", "icon": ""})

        cat_info = {
            "id": cat,
            "name": meta["name"],
            "color": meta["color"],
            "video_count": len(snapshot.videos) if snapshot else 0,
            "patterns": patterns.model_dump() if patterns else None,
            "top_hashtags": snapshot.top_hashtags[:10] if snapshot else [],
            "top_sounds": snapshot.top_sounds[:5] if snapshot else [],
        }
        categories_data.append(cat_info)

        if snapshot:
            for v in snapshot.videos:
                analysis = load_video_analysis(v.video_id)
                videos_with_analysis.append({
                    "video": v.model_dump(),
                    "analysis": analysis.model_dump() if analysis else None,
                    "category": cat,
                    "category_name": meta["name"],
                    "category_color": meta["color"],
                })

    # Sort by views descending
    videos_with_analysis.sort(key=lambda x: x["video"].get("views", 0), reverse=True)

    return {
        "index": index.model_dump(),
        "categories": categories_data,
        "category_meta": CATEGORY_META,
        "all_categories": CATEGORIES,
        "selected_category": category,
        "videos": videos_with_analysis,
    }


@router.get("/trends")
async def trends_page(request: Request, category: str = "all"):
    """Trends tab: video grid with hashtags and sounds."""
    data = _load_trends_data(category)
    return templates.TemplateResponse("trends.html", {
        "request": request,
        **data,
        "active_tab": "trends",
        "tab_url": "/trends",
    })


@router.get("/trends/patterns")
async def trends_patterns(request: Request, category: str = "all"):
    """Patterns tab: weekly pattern analysis per category."""
    data = _load_trends_data(category)
    return templates.TemplateResponse("trends_patterns.html", {
        "request": request,
        **data,
        "active_tab": "patterns",
        "tab_url": "/trends/patterns",
    })


@router.get("/trends/winners")
async def trends_winners(request: Request, category: str = "all"):
    """Winners tab: top-performing analyzed videos sorted by engagement."""
    data = _load_trends_data(category)
    # Sort winners by engagement rate (not views)
    data["videos"].sort(
        key=lambda x: x["video"].get("engagement_rate", 0), reverse=True
    )
    return templates.TemplateResponse("trends_winners.html", {
        "request": request,
        **data,
        "active_tab": "winners",
        "tab_url": "/trends/winners",
    })


# --- API endpoints ---

@router.get("/api/trends/videos/{category}")
async def api_trend_videos(category: str, days: int = 3):
    """API: fetch trend videos for a category."""
    snapshot = load_latest_snapshot(category)
    if not snapshot:
        return JSONResponse([])
    return JSONResponse([v.model_dump() for v in snapshot.videos])


@router.get("/api/trends/analysis/{video_id}")
async def api_video_analysis(video_id: str):
    """API: get vision analysis for a specific video."""
    analysis = load_video_analysis(video_id)
    if not analysis:
        return JSONResponse({"error": "not found"}, status_code=404)
    return JSONResponse(analysis.model_dump())
