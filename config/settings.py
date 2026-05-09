from pathlib import Path
from pydantic_settings import BaseSettings


# Agent personas - each phase has a named agent with personality
AGENT_PERSONAS = {
    "orchestrator": {
        "name": "Jarvis",
        "role": "Orchestrator",
        "avatar": "JV",
        "image": "/static/img/avatars/Jarvis.png",
        "color": "bg-indigo-500",
    },
    "research": {
        "name": "Sola",
        "role": "Research",
        "avatar": "SO",
        "image": "/static/img/avatars/Sola.png",
        "color": "bg-amber-500",
    },
    "teardown": {
        "name": "Tess",
        "role": "Competitor Teardown",
        "avatar": "TE",
        "image": "/static/img/avatars/Sola.png",
        "color": "bg-orange-500",
    },
    "ideation": {
        "name": "Archie",
        "role": "Architect",
        "avatar": "AR",
        "image": "/static/img/avatars/Archie.png",
        "color": "bg-purple-500",
    },
    "build": {
        "name": "Kai",
        "role": "Engineer",
        "avatar": "KA",
        "image": "/static/img/avatars/Kai.png",
        "color": "bg-blue-500",
    },
    "review": {
        "name": "Iris",
        "role": "Code Review",
        "avatar": "IR",
        "image": "/static/img/avatars/Iris.png",
        "color": "bg-emerald-500",
    },
    "monetization": {
        "name": "Penny",
        "role": "Monetization",
        "avatar": "PE",
        "image": "/static/img/avatars/Penny.png",
        "color": "bg-lime-500",
    },
    "visual_identity": {
        "name": "Luna",
        "role": "Visual Identity",
        "avatar": "LU",
        "image": "/static/img/avatars/Luna.png",
        "color": "bg-cyan-500",
    },
    "app_store_prep": {
        "name": "Echo",
        "role": "Copywriting",
        "avatar": "EC",
        "image": "/static/img/avatars/Echo.png",
        "color": "bg-pink-500",
    },
    "promo_video": {
        "name": "Grace",
        "role": "Video Production",
        "avatar": "GR",
        "image": "/static/img/avatars/Grace.png",
        "color": "bg-violet-500",
    },
    "marketing": {
        "name": "Echo",
        "role": "Marketing",
        "avatar": "EC",
        "image": "/static/img/avatars/Echo.png",
        "color": "bg-pink-500",
    },
    "devops": {
        "name": "Dash",
        "role": "Channel Deployment",
        "avatar": "DA",
        "image": "/static/img/avatars/Dash.png",
        "color": "bg-orange-500",
    },
    "product_management": {
        "name": "Quinn",
        "role": "Product Management",
        "avatar": "QU",
        "image": "/static/img/avatars/Quinn.png",
        "color": "bg-rose-500",
    },
    "finance": {
        "name": "Penny",
        "role": "Financial Controlling",
        "avatar": "PE",
        "image": "/static/img/avatars/Penny.png",
        "color": "bg-lime-500",
    },
    "content_production": {
        "name": "Luna",
        "role": "Content Producer",
        "avatar": "LU",
        "image": "/static/img/avatars/Luna.png",
        "color": "bg-cyan-500",
    },
    "human": {
        "name": "Utkarsh",
        "role": "Human in the Loop",
        "avatar": "UK",
        "image": "/static/img/avatars/Utkarsh.png",
        "color": "bg-slate-700",
    },
}


class Settings(BaseSettings):
    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}

    # API keys
    anthropic_api_key: str = ""
    openai_api_key: str = ""       # For Codex review model + DALL-E image gen
    google_ai_api_key: str = ""    # For Gemini Flash + Imagen fallback
    youtube_api_key: str = ""      # For Sola research (trending niches, App Store reviews)
    github_pat: str = ""           # For creating private repos for generated apps
    github_owner: str = "u-kaushik"  # GitHub username for repo creation
    apple_team_id: str = "43HDRPSGZ8"  # Apple Developer Team ID for code signing
    videogen_api_key: str = ""     # VideoGenAPI key for Higgsfield video generation
    videogen_api_url: str = "https://videogenapi.com/api/v1/generate"
    apify_api_key: str = ""        # Apify fallback for TikTok scraping
    groq_api_key: str = ""         # Groq (fast Whisper transcription)

    # Postiz (social media auto-posting via Dash)
    postiz_api_key: str = ""
    postiz_base_url: str = "https://postiz.kaush.co"
    postiz_enabled: bool = False

    # Trend Spy
    trend_spy_enabled: bool = True
    trend_spy_interval_hours: int = 24
    trend_spy_videos_per_category: int = 12  # wider net for agent training
    trend_spy_vision_model: str = "claude-haiku-4-5"

    # Orchestrator
    dispatcher_enabled: bool = True  # Set False to only run Trend Spy (no app builds)
    orchestrator_interval_seconds: int = 300
    max_active_projects: int = 5

    # Review RALP retry limit (Kai ↔ Iris loop until all issues fixed)
    quality_gate_max_attempts: int = 10

    # Agent limits
    agent_max_turns: int = 50
    agent_max_budget_usd: float = 2.0
    agent_timeout_seconds: int = 1800  # 30 min — Opus retry builds read 20+ files then edit
    agent_routing_timeout_seconds: int = 360  # 6 min for research/routing agents

    # Models (matching Doobie's setup)
    build_model: str = "claude-opus-4-6"       # Kai - builds Swift/SwiftUI code
    review_model: str = "gpt-5.3-codex"        # Iris - independent review (avoids self-review bias)
    routing_model: str = "claude-sonnet-4-6"   # Jarvis - fast routing, logging, metadata
    gemini_model: str = "gemini-2.5-flash"     # In-app AI features + Trend Spy vision

    # Paths
    data_dir: Path = Path("state")
    outputs_dir: Path = Path("outputs")
    prompts_dir: Path = Path("prompts")
    templates_dir: Path = Path("templates")

    @property
    def projects_dir(self) -> Path:
        return self.data_dir / "projects"

    @property
    def locks_dir(self) -> Path:
        return self.data_dir / "locks"

    @property
    def queue_file(self) -> Path:
        return self.data_dir / "queue.json"

    @property
    def activity_log(self) -> Path:
        return self.data_dir / "activity.jsonl"

    @property
    def post_queue_dir(self) -> Path:
        return self.data_dir / "post_queue"

    @property
    def social_accounts_file(self) -> Path:
        return self.data_dir / "social_accounts.json"

    @property
    def trending_audio_file(self) -> Path:
        return self.data_dir / "trending_audio.json"

    @property
    def tiktok_trends_dir(self) -> Path:
        return self.data_dir / "tiktok_trends"


settings = Settings()
