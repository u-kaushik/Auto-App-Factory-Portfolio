"""FastAPI dashboard application for the Autonomous App Factory."""

import os
import secrets

import uvicorn
from fastapi import FastAPI, Request, Response
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pathlib import Path
from starlette.middleware.base import BaseHTTPMiddleware

from config.settings import settings
from dashboard.routes import dashboard, projects, feed, marketing, trends

BASE_DIR = Path(__file__).resolve().parent

# Dashboard password — set via DASHBOARD_PASSWORD env var or defaults to "factory"
DASHBOARD_PASSWORD = os.environ.get("DASHBOARD_PASSWORD", "factory")


class BasicAuthMiddleware(BaseHTTPMiddleware):
    """Simple cookie-based password wall for the dashboard."""

    async def dispatch(self, request: Request, call_next):
        # Allow static files and asset images through
        if request.url.path.startswith("/static") or request.url.path.startswith("/assets/") or request.url.path.startswith("/content/"):
            return await call_next(request)

        # Check for auth cookie
        auth_cookie = request.cookies.get("factory_auth")
        if auth_cookie == _auth_token:
            return await call_next(request)

        # Handle login form POST
        if request.url.path == "/login" and request.method == "POST":
            form = await request.form()
            if form.get("password") == DASHBOARD_PASSWORD:
                response = Response(status_code=303, headers={"Location": "/"})
                response.set_cookie("factory_auth", _auth_token, httponly=True, max_age=86400 * 30)
                return response
            return HTMLResponse(_login_page(error=True), status_code=401)

        # Show login page
        if request.url.path == "/login":
            return HTMLResponse(_login_page())

        # Not authenticated — redirect to login
        return Response(status_code=303, headers={"Location": "/login"})


# Generate a random auth token on startup (changes on restart = forces re-login)
_auth_token = secrets.token_hex(32)


def _login_page(error=False):
    err_msg = '<p style="color:#ef4444;margin-bottom:1rem">Wrong password.</p>' if error else ""
    return f"""<!DOCTYPE html><html><head><title>App Factory — Login</title>
<style>body{{font-family:system-ui;display:flex;justify-content:center;align-items:center;min-height:100vh;
background:#0f172a;color:#e2e8f0;margin:0}}
.box{{background:#1e293b;padding:2.5rem;border-radius:12px;width:340px;box-shadow:0 4px 24px rgba(0,0,0,.4)}}
h1{{margin:0 0 1.5rem;font-size:1.4rem;text-align:center}}
input{{width:100%;padding:.75rem;border:1px solid #334155;border-radius:8px;background:#0f172a;color:#e2e8f0;
font-size:1rem;box-sizing:border-box;margin-bottom:1rem}}
button{{width:100%;padding:.75rem;border:none;border-radius:8px;background:#3b82f6;color:white;
font-size:1rem;cursor:pointer}}button:hover{{background:#2563eb}}</style></head>
<body><div class="box"><h1>App Factory</h1>{err_msg}
<form method="POST" action="/login"><input type="password" name="password" placeholder="Password" autofocus>
<button type="submit">Enter</button></form></div></body></html>"""


app = FastAPI(title="App Factory Dashboard")
app.add_middleware(BasicAuthMiddleware)

# Mount static files
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")

# Include routers
app.include_router(dashboard.router)
app.include_router(projects.router)
app.include_router(projects.assets_router)
app.include_router(feed.router)
app.include_router(marketing.router)
app.include_router(trends.router)

# Templates
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


# --- Global Jinja2 filters ---

def _short_date(iso_str: str) -> str:
    """Convert '2026-03-11T23:21:51' to '23:21 11/3'."""
    if not iso_str or len(iso_str) < 16:
        return iso_str or ""
    try:
        day = iso_str[8:10].lstrip("0")
        month = iso_str[5:7].lstrip("0")
        time = iso_str[11:16]
        return f"{time} {day}/{month}"
    except (IndexError, ValueError):
        return iso_str[:16]


# Register filter on ALL Jinja2 environments used by routers
def _register_filters():
    from dashboard.routes import dashboard as _dash, projects as _proj, feed as _feed, marketing as _mktg, trends as _trends
    from dashboard.utils import prettify
    for mod in (_dash, _proj, _feed, _mktg, _trends):
        env = mod.templates.env
        env.filters["shortdate"] = _short_date
        env.filters["prettify"] = prettify
    templates.env.filters["shortdate"] = _short_date
    templates.env.filters["prettify"] = prettify

_register_filters()


def run():
    """CLI entry point for running the dashboard."""
    uvicorn.run("dashboard.app:app", host="0.0.0.0", port=8000, reload=True)


if __name__ == "__main__":
    run()
