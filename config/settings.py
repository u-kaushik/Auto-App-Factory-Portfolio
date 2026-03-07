from pathlib import Path
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}

    # API keys
    anthropic_api_key: str = ""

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

    # Models
    build_model: str = "claude-opus-4-6"
    review_model: str = "claude-opus-4-6"
    routing_model: str = "claude-sonnet-4-6"

    # Paths
    data_dir: Path = Path("state")
    outputs_dir: Path = Path("outputs")
    prompts_dir: Path = Path("prompts")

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
