"""GTM (Go-To-Market) marketing dashboard route with post queue, accounts, and trending audio."""

import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.templating import Jinja2Templates

from config.settings import settings
from orchestrator.project_manager import list_projects

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# --- Marketing data helpers ---

def _load_marketing(project_id: str) -> dict | None:
    """Try loading marketing.json from outputs directory."""
    path = settings.outputs_dir / project_id / "marketing.json"
    if path.exists():
        try:
            with open(path) as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            return None
    return None


# --- Post queue helpers ---

def _load_post_queue(project_id: str) -> list[dict]:
    """Load post queue for a project."""
    path = settings.post_queue_dir / f"{project_id}.json"
    if path.exists():
        try:
            with open(path) as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            pass
    return []


def _save_post_queue(project_id: str, records: list[dict]) -> None:
    """Atomically save post queue for a project."""
    settings.post_queue_dir.mkdir(parents=True, exist_ok=True)
    path = settings.post_queue_dir / f"{project_id}.json"
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w") as f:
        json.dump(records, f, indent=2)
    os.replace(str(tmp), str(path))


# --- Account helpers ---

def _load_accounts() -> list[dict]:
    """Load social accounts."""
    if settings.social_accounts_file.exists():
        try:
            with open(settings.social_accounts_file) as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            pass
    return []


def _save_accounts(accounts: list[dict]) -> None:
    """Atomically save social accounts."""
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    tmp = settings.social_accounts_file.with_suffix(".tmp")
    with open(tmp, "w") as f:
        json.dump(accounts, f, indent=2)
    os.replace(str(tmp), str(settings.social_accounts_file))


# --- Trending audio helpers ---

def _load_trending_audio() -> list[dict]:
    """Load trending audio list."""
    if settings.trending_audio_file.exists():
        try:
            with open(settings.trending_audio_file) as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            pass
    return []


def _save_trending_audio(audio_list: list[dict]) -> None:
    """Atomically save trending audio list."""
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    tmp = settings.trending_audio_file.with_suffix(".tmp")
    with open(tmp, "w") as f:
        json.dump(audio_list, f, indent=2)
    os.replace(str(tmp), str(settings.trending_audio_file))


# ============================================================
# GTM page
# ============================================================

@router.get("/gtm")
async def gtm_page(request: Request, project_id: str = ""):
    """GTM dashboard showing launch plans, Larry config, KPIs, and post queue."""
    all_projects = list_projects()

    # Only projects that have marketing.json
    gtm_projects = []
    for p in all_projects:
        mdata = _load_marketing(p.id)
        if mdata is not None:
            gtm_projects.append({
                "id": p.id,
                "name": p.name,
                "marketing": mdata,
            })

    # Selected project: from query param or first available
    selected = None
    selected_id = project_id
    if not selected_id and gtm_projects:
        selected_id = gtm_projects[0]["id"]
    for p in gtm_projects:
        if p["id"] == selected_id:
            selected = p
            break

    # Load post queue and accounts for template
    post_queue = _load_post_queue(selected_id) if selected_id else []
    accounts = _load_accounts()
    trending_audio = _load_trending_audio()

    # Load ASO keywords from app_store_prep.json
    aso_keywords = []
    if selected_id:
        asp_path = settings.outputs_dir / selected_id / "app_store_prep.json"
        if asp_path.exists():
            try:
                with open(asp_path) as f:
                    asp = json.load(f)
                kw_str = asp.get("listing", {}).get("keywords", "")
                if kw_str:
                    aso_keywords = [k.strip() for k in kw_str.split(",") if k.strip()]
            except (json.JSONDecodeError, IOError):
                pass

    # Load content assets (images/videos from Grace)
    content_assets = []
    if selected_id:
        content_dir = settings.outputs_dir / selected_id / "content"
        if content_dir.exists():
            for post_dir in sorted(content_dir.iterdir()):
                if not post_dir.is_dir():
                    continue
                for asset_file in sorted(post_dir.iterdir()):
                    if asset_file.is_file() and asset_file.suffix.lower() in (".png", ".jpg", ".mp4", ".webm"):
                        size_bytes = asset_file.stat().st_size
                        is_video = asset_file.suffix.lower() in (".mp4", ".webm")
                        content_assets.append({
                            "name": asset_file.name,
                            "folder": post_dir.name,
                            "path": f"{selected_id}/{post_dir.name}/{asset_file.name}",
                            "type": "video" if is_video else "image",
                            "size_mb": round(size_bytes / 1_048_576, 1),
                            "est_cost": 0.05 if is_video else 0.02,
                        })

    return templates.TemplateResponse("marketing.html", {
        "request": request,
        "gtm_projects": gtm_projects,
        "selected": selected,
        "selected_id": selected_id,
        "post_queue": post_queue,
        "accounts": accounts,
        "trending_audio": trending_audio,
        "content_assets": content_assets,
        "aso_keywords": aso_keywords,
    })


# ============================================================
# Content asset serving
# ============================================================

@router.get("/content/{project_id}/{subpath:path}")
async def serve_content(project_id: str, subpath: str):
    """Serve generated content assets (images/videos) from outputs directory."""
    file_path = settings.outputs_dir / project_id / "content" / subpath
    if not file_path.exists() or not file_path.is_file():
        return JSONResponse({"error": "not found"}, status_code=404)

    ext = file_path.suffix.lower()
    media_types = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".mp4": "video/mp4",
        ".webm": "video/webm",
        ".gif": "image/gif",
    }
    return FileResponse(
        str(file_path),
        media_type=media_types.get(ext, "application/octet-stream"),
    )


# ============================================================
# Post Queue CRUD
# ============================================================

@router.get("/api/gtm/queue/{project_id}")
async def list_post_queue(project_id: str, status: str = ""):
    """List all posts in the queue, optionally filtered by status."""
    records = _load_post_queue(project_id)
    if status:
        records = [r for r in records if r.get("status") == status]
    return JSONResponse(records)


@router.post("/api/gtm/queue/{project_id}/{post_id}/approve")
async def approve_post(project_id: str, post_id: str):
    """Approve a post for posting."""
    records = _load_post_queue(project_id)
    for rec in records:
        if rec["id"] == post_id:
            rec["status"] = "approved"
            rec["updated_at"] = _now_iso()
            _save_post_queue(project_id, records)
            return JSONResponse({"ok": True, "status": "approved"})
    return JSONResponse({"error": "post not found"}, status_code=404)


@router.post("/api/gtm/queue/{project_id}/{post_id}/reject")
async def reject_post(request: Request, project_id: str, post_id: str):
    """Reject a post with optional note."""
    body = await request.json() if request.headers.get("content-type", "").startswith("application/json") else {}
    note = body.get("note", "")
    records = _load_post_queue(project_id)
    for rec in records:
        if rec["id"] == post_id:
            rec["status"] = "rejected"
            rec["review_note"] = note
            rec["updated_at"] = _now_iso()
            _save_post_queue(project_id, records)
            return JSONResponse({"ok": True, "status": "rejected"})
    return JSONResponse({"error": "post not found"}, status_code=404)


@router.post("/api/gtm/queue/{project_id}/{post_id}/mark-posted")
async def mark_posted(project_id: str, post_id: str):
    """Mark a post as posted."""
    records = _load_post_queue(project_id)
    for rec in records:
        if rec["id"] == post_id:
            rec["status"] = "posted"
            rec["posted_at"] = _now_iso()
            rec["updated_at"] = _now_iso()
            _save_post_queue(project_id, records)
            return JSONResponse({"ok": True, "status": "posted"})
    return JSONResponse({"error": "post not found"}, status_code=404)


# ============================================================
# Account Management CRUD
# ============================================================

@router.get("/api/gtm/accounts")
async def list_accounts():
    """List all social accounts."""
    return JSONResponse(_load_accounts())


@router.post("/api/gtm/accounts")
async def create_account(request: Request):
    """Create a new social account."""
    body = await request.json()
    accounts = _load_accounts()
    account = {
        "id": f"acct_{uuid.uuid4().hex[:8]}",
        "platform": body.get("platform", "tiktok"),
        "handle": body.get("handle", ""),
        "display_name": body.get("display_name", ""),
        "category": body.get("category", ""),
        "created_at": _now_iso(),
        "active": True,
    }
    accounts.append(account)
    _save_accounts(accounts)
    return JSONResponse(account, status_code=201)


@router.put("/api/gtm/accounts/{account_id}")
async def update_account(request: Request, account_id: str):
    """Update a social account."""
    body = await request.json()
    accounts = _load_accounts()
    for acct in accounts:
        if acct["id"] == account_id:
            for key in ("handle", "display_name", "category", "active", "platform"):
                if key in body:
                    acct[key] = body[key]
            _save_accounts(accounts)
            return JSONResponse(acct)
    return JSONResponse({"error": "account not found"}, status_code=404)


@router.delete("/api/gtm/accounts/{account_id}")
async def delete_account(account_id: str):
    """Delete a social account."""
    accounts = _load_accounts()
    accounts = [a for a in accounts if a["id"] != account_id]
    _save_accounts(accounts)
    return JSONResponse({"ok": True})


# ============================================================
# Trending Audio CRUD
# ============================================================

@router.get("/api/gtm/trending-audio")
async def list_trending_audio():
    """List all trending audio entries."""
    return JSONResponse(_load_trending_audio())


@router.post("/api/gtm/trending-audio")
async def add_trending_audio(request: Request):
    """Add a trending audio entry."""
    body = await request.json()
    audio_list = _load_trending_audio()
    entry = {
        "id": f"audio_{uuid.uuid4().hex[:8]}",
        "title": body.get("title", ""),
        "artist": body.get("artist", ""),
        "platforms": body.get("platforms", ["tiktok", "instagram"]),
        "genre": body.get("genre", ""),
        "active": True,
        "added_at": _now_iso(),
    }
    audio_list.append(entry)
    _save_trending_audio(audio_list)
    return JSONResponse(entry, status_code=201)


@router.delete("/api/gtm/trending-audio/{audio_id}")
async def delete_trending_audio(audio_id: str):
    """Remove a trending audio entry."""
    audio_list = _load_trending_audio()
    audio_list = [a for a in audio_list if a["id"] != audio_id]
    _save_trending_audio(audio_list)
    return JSONResponse({"ok": True})


# ============================================================
# Analytics Tracking
# ============================================================

@router.post("/api/gtm/queue/{project_id}/{post_id}/analytics")
async def save_analytics(request: Request, project_id: str, post_id: str):
    """Save performance analytics for a posted item."""
    body = await request.json()
    records = _load_post_queue(project_id)
    for rec in records:
        if rec["id"] == post_id:
            views = int(body.get("views", 0))
            likes = int(body.get("likes", 0))
            comments = int(body.get("comments", 0))
            shares = int(body.get("shares", 0))
            engagement_rate = (
                round((likes + comments + shares) / views * 100, 1)
                if views > 0 else 0
            )
            rec["analytics"] = {
                "views": views,
                "likes": likes,
                "comments": comments,
                "shares": shares,
                "engagement_rate": engagement_rate,
                "updated_at": _now_iso(),
            }
            rec["updated_at"] = _now_iso()
            _save_post_queue(project_id, records)
            return JSONResponse({"ok": True, "analytics": rec["analytics"]})
    return JSONResponse({"error": "post not found"}, status_code=404)


# ============================================================
# Postiz Integration
# ============================================================

@router.post("/api/gtm/queue/{project_id}/{post_id}/send-to-postiz")
async def send_to_postiz(project_id: str, post_id: str):
    """Manually trigger sending an approved post to Postiz for scheduling."""
    if not settings.postiz_enabled or not settings.postiz_api_key:
        return JSONResponse({"error": "Postiz not configured"}, status_code=400)

    records = _load_post_queue(project_id)
    rec = None
    for r in records:
        if r["id"] == post_id:
            rec = r
            break
    if not rec:
        return JSONResponse({"error": "post not found"}, status_code=404)
    if rec.get("status") not in ("approved", "pending"):
        return JSONResponse({"error": f"post status is '{rec.get('status')}', expected 'approved'"}, status_code=400)

    from tools.postiz_client import PostizClient, _find_integration_ids

    client = PostizClient(settings.postiz_api_key, settings.postiz_base_url)

    try:
        integrations = await client.list_integrations()
        platform = rec.get("platform", "tiktok")
        integration_ids = _find_integration_ids(integrations, platform)
        if not integration_ids:
            return JSONResponse({"error": f"No {platform} integration in Postiz"}, status_code=400)

        # Upload images
        asset_paths = []
        for rel_path in rec.get("asset_paths", []):
            abs_path = settings.outputs_dir / rel_path
            if abs_path.exists():
                asset_paths.append(abs_path)

        if not asset_paths:
            return JSONResponse({"error": "No assets found for post"}, status_code=400)

        media_ids = await client.upload_images(asset_paths)
        result = await client.create_post(
            content=rec.get("caption", ""),
            media_ids=media_ids,
            integration_ids=integration_ids,
        )

        rec["status"] = "scheduled"
        rec["postiz_post_id"] = result.get("id", "")
        rec["updated_at"] = _now_iso()
        _save_post_queue(project_id, records)

        return JSONResponse({"ok": True, "status": "scheduled", "postiz_id": result.get("id")})

    except Exception as e:
        return JSONResponse({"error": f"Postiz API error: {e}"}, status_code=500)
