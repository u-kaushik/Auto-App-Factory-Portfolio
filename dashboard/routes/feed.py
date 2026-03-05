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
                    await websocket.send_text(line)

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
                        await websocket.send_text(line)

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
