"""Engine environment settings (API keys and shared secrets)."""

from __future__ import annotations

from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from exceptions import LLMConfigurationError

_TRUTHY = {"1", "true", "yes", "on", "debug"}


def _default_env_file() -> Path | None:
    engine_root = Path(__file__).resolve().parent.parent
    for candidate in (engine_root.parent / "server" / ".env", Path.cwd() / ".env"):
        if candidate.is_file():
            return candidate
    return None


class Settings(BaseSettings):
    """Secrets and infrastructure values loaded from the environment."""

    model_config = SettingsConfigDict(
        env_file_encoding="utf-8",
        extra="ignore",
    )

    openai_api_key: str | None = None
    gemini_api_key: str | None = None
    anthropic_api_key: str | None = None
    groq_api_key: str | None = None

    github_token: str | None = None
    workspace_root: str = "./workspace"

    repowise_command: str = "C:/Users/uvyad/.local/bin/repowise.exe"
    repowise_init_index_only: bool = True
    repowise_embedder: str = "mock"
    repowise_db_url: str | None = None
    repowise_api_url: str | None = None
    repowise_api_key: str | None = None

    log_level: str = "INFO"
    debug: bool = False

    @field_validator("debug", mode="before")
    @classmethod
    def _coerce_debug(cls, value: object) -> bool:
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            return value.strip().lower() in _TRUTHY
        return bool(value)

    def api_key_for(self, provider: str) -> str:
        normalized = provider.lower()
        keys = {
            "openai": self.openai_api_key,
            "anthropic": self.anthropic_api_key,
            "gemini": self.gemini_api_key,
            "groq": self.groq_api_key,
        }
        api_key = keys.get(normalized) or ""
        if not api_key:
            env_name = {
                "openai": "OPENAI_API_KEY",
                "anthropic": "ANTHROPIC_API_KEY",
                "gemini": "GEMINI_API_KEY",
                "groq": "GROQ_API_KEY",
            }.get(normalized, "API key")
            raise LLMConfigurationError(f"{env_name} is required for {provider} provider")
        return api_key


_settings: Settings | None = None


def get_settings(*, env_file: str | Path | None = None, reload: bool = False) -> Settings:
    """Return cached settings, loading from *env_file* or the default ``.env`` location."""
    global _settings
    if _settings is None or reload or env_file is not None:
        path = Path(env_file) if env_file else _default_env_file()
        if path is not None:
            _settings = Settings(_env_file=str(path))  # type: ignore[call-arg]
        else:
            _settings = Settings()
    return _settings
