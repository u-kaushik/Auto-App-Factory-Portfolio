"""FastAPI dashboard application for the Autonomous App Factory."""

import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pathlib import Path

from dashboard.routes import dashboard, projects, feed

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(title="App Factory Dashboard")

# Mount static files
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")

# Include routers
app.include_router(dashboard.router)
app.include_router(projects.router)
app.include_router(feed.router)

# Templates
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


def run():
    """CLI entry point for running the dashboard."""
    uvicorn.run("dashboard.app:app", host="0.0.0.0", port=8000, reload=True)


if __name__ == "__main__":
    run()
