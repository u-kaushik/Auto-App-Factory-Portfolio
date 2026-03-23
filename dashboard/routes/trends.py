"""TikTok Trends routes — redirects to /gtm + backward-compat API endpoints."""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse, RedirectResponse

from trend_spy.storage import load_latest_snapshot, load_video_analysis

router = APIRouter()


# --- Page routes: 301 redirect to GTM ---

@router.get("/trends")
async def trends_page():
    return RedirectResponse(url="/gtm", status_code=301)


@router.get("/trends/patterns")
async def trends_patterns():
    return RedirectResponse(url="/gtm", status_code=301)


@router.get("/trends/winners")
async def trends_winners():
    return RedirectResponse(url="/gtm", status_code=301)


# --- API endpoints (backward compatibility) ---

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
