from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_ENV_PATH = _PROJECT_ROOT / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(_ENV_PATH),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Core
    orchestrator_root_dir: Path = Path.home() / ".agent_orchestrator"
    default_model: str = "gpt-4o-mini"

    # Database
    database_url: str = "postgresql+asyncpg://orch_user:orch_pass@localhost:54332/agent_orchestrator"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # LiteLLM — direct SDK mode (no proxy needed).
    # Set OPENAI_API_KEY / ANTHROPIC_API_KEY in .env.
    # Optionally set LITELLM_API_BASE to route through a LiteLLM proxy.
    litellm_api_base: str = ""
    litellm_api_key: str = ""

    # Claude CLI — OAuth token for CLI-based provider
    claude_cli_oauth_token: str = ""

    # API auth / tenancy
    auth_enabled: bool = False
    api_keys: str = ""
    admin_api_keys: str = ""
    default_tenant_id: str = "default"
    data_retention_days: int = 30

    # GitHub OAuth
    github_client_id: str = ""
    github_client_secret: str = ""
    github_oauth_scope: str = "repo read:user"

    @field_validator("orchestrator_root_dir", mode="before")
    @classmethod
    def expand_root_dir(cls, v: str | Path) -> Path:
        return Path(v).expanduser().resolve()

    @property
    def agents_dir(self) -> Path:
        return self.orchestrator_root_dir / "agents"

    @property
    def artifacts_dir(self) -> Path:
        return self.orchestrator_root_dir / "storage" / "artifacts"

    @property
    def logs_dir(self) -> Path:
        return self.orchestrator_root_dir / "storage" / "logs"

    def ensure_dirs(self) -> None:
        """Create all required directories if they don't exist."""
        for d in [self.agents_dir, self.artifacts_dir, self.logs_dir]:
            d.mkdir(parents=True, exist_ok=True)

    @property
    def api_keys_set(self) -> set[str]:
        return {k.strip() for k in self.api_keys.split(",") if k.strip()}

    @property
    def admin_api_keys_set(self) -> set[str]:
        return {k.strip() for k in self.admin_api_keys.split(",") if k.strip()}


def get_settings() -> Settings:
    return Settings()
