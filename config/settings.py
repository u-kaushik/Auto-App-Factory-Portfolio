from pathlib import Path
from pydantic_settings import BaseSettings


# Agent personas - each phase has a named agent with personality
AGENT_PERSONAS = {
    "orchestrator": {
        "name": "Jarvis",
        "role": "Orchestrator",
        "avatar": "JV",
        "color": "bg-indigo-500",
    },
    "research": {
        "name": "Sola",
        "role": "Research",
        "avatar": "SO",
        "color": "bg-amber-500",
    },
    "ideation": {
        "name": "Archie",
        "role": "Architect",
        "avatar": "AR",
        "color": "bg-purple-500",
    },
    "build": {
        "name": "Kai",
        "role": "Engineer",
        "avatar": "KA",
        "color": "bg-blue-500",
    },
    "review": {
        "name": "Iris",
        "role": "Reviewer",
        "avatar": "IR",
        "color": "bg-emerald-500",
    },
    "quality_gates": {
        "name": "Iris",
        "role": "Quality Gates",
        "avatar": "IR",
        "color": "bg-emerald-500",
    },
    "monetization": {
        "name": "Archie",
        "role": "Monetization",
        "avatar": "AR",
        "color": "bg-purple-500",
    },
    "app_store_prep": {
        "name": "Echo",
        "role": "Copywriting",
        "avatar": "EC",
        "color": "bg-pink-500",
    },
    "promo_video": {
        "name": "Luna",
        "role": "Visual Design",
        "avatar": "LU",
        "color": "bg-cyan-500",
    },
    "marketing": {
        "name": "Echo",
        "role": "Marketing",
        "avatar": "EC",
        "color": "bg-pink-500",
    },
}


class Settings(BaseSettings):
    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}

    # API keys
    anthropic_api_key: str = ""
    openai_api_key: str = ""       # For Codex review model
    google_ai_api_key: str = ""    # For Gemini Flash (in-app AI features)

    # Orchestrator
    orchestrator_interval_seconds: int = 300
    max_active_projects: int = 5

    # Quality gates
    quality_gate_pass_threshold: int = 8
    quality_gate_max_attempts: int = 3

    # Agent limits
    agent_max_turns: int = 50
    agent_max_budget_usd: float = 2.0
    agent_timeout_seconds: int = 600  # 10 min default
    agent_routing_timeout_seconds: int = 120  # 2 min for fast agents

    # Models (matching Doobie's setup)
    build_model: str = "claude-opus-4-6"       # Kai - builds Swift/SwiftUI code
    review_model: str = "codex-5.3"            # Iris - independent review (avoids self-review bias)
    routing_model: str = "claude-sonnet-4-6"   # Jarvis - fast routing, logging, metadata
    gemini_model: str = "gemini-2.0-flash"     # In-app AI features wrapper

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


settings = Settings()
