"""WebSocket live feed for real-time agent activity updates."""

import asyncio
import json
from pathlib import Path

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Request
from fastapi.templating import Jinja2Templates

from config.settings import settings

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))

# Connected WebSocket clients
_clients: set[WebSocket] = set()

# Cache: project_id -> project_name (avoid repeated disk reads)
_name_cache: dict[str, str] = {}


def _resolve_project_name(project_id: str) -> str:
    """Look up the app name for a project ID, with caching."""
    if project_id in ("system", "", None):
        return "System"
    if project_id in _name_cache:
        return _name_cache[project_id]

    path = settings.projects_dir / f"{project_id}.json"
    if path.exists():
        try:
            with open(path) as f:
                data = json.load(f)
            name = data.get("name", project_id)
            _name_cache[project_id] = name
            return name
        except (json.JSONDecodeError, IOError):
            pass

    _name_cache[project_id] = project_id
    return project_id


def _enrich_entry(line: str) -> str:
    """Add project_name to an activity entry if missing."""
    try:
        entry = json.loads(line)
        if "project_name" not in entry:
            entry["project_name"] = _resolve_project_name(entry.get("project_id", ""))
        return json.dumps(entry)
    except (json.JSONDecodeError, TypeError):
        return line


@router.get("/feed")
async def feed_page(request: Request):
    """Live feed page."""
    return templates.TemplateResponse("feed.html", {"request": request})


@router.websocket("/ws/feed")
async def websocket_feed(websocket: WebSocket):
    """WebSocket endpoint that tails the activity log and pushes updates."""
    await websocket.accept()
    _clients.add(websocket)

    activity_log = settings.activity_log

    try:
        # Send last 50 entries on connect
        if activity_log.exists():
            lines = activity_log.read_text().strip().split("\n")
            recent = lines[-50:] if len(lines) > 50 else lines
            for line in recent:
                if line.strip():
                    await websocket.send_text(_enrich_entry(line))

        # Then tail for new entries
        last_size = activity_log.stat().st_size if activity_log.exists() else 0

        while True:
            await asyncio.sleep(1)

            if not activity_log.exists():
                continue

            current_size = activity_log.stat().st_size
            if current_size > last_size:
                with open(activity_log) as f:
                    f.seek(last_size)
                    new_data = f.read()
                last_size = current_size

                for line in new_data.strip().split("\n"):
                    if line.strip():
                        await websocket.send_text(_enrich_entry(line))

    except WebSocketDisconnect:
        _clients.discard(websocket)
    except Exception:
        _clients.discard(websocket)


async def broadcast(message: dict) -> None:
    """Broadcast a message to all connected WebSocket clients."""
    text = json.dumps(message)
    disconnected = set()
    for client in _clients:
        try:
            await client.send_text(text)
        except Exception:
            disconnected.add(client)
    _clients -= disconnected
