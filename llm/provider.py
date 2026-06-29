"""AutoGen model client factory for the engine."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from exceptions import LLMConfigurationError
from llm.logger import LoggingModel

if TYPE_CHECKING:
    from autogen_core.models import ChatCompletionClient, ModelInfo

GROQ_OPENAI_BASE_URL = "https://api.groq.com/openai/v1"
GEMINI_OPENAI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"


@dataclass(frozen=True)
class LLMConfig:
    provider: str
    model: str
    api_key: str

    @classmethod
    def for_provider(cls, provider: str, model: str) -> LLMConfig:
        """Build config using API keys from :func:`settings.get_settings`."""
        from settings import get_settings

        settings = get_settings()
        return cls(
            provider=provider.lower(),
            model=model,
            api_key=settings.api_key_for(provider),
        )

    @classmethod
    def from_env(
        cls,
        *,
        provider: str,
        model: str,
        openai_api_key: str | None = None,
        anthropic_api_key: str | None = None,
        gemini_api_key: str | None = None,
        groq_api_key: str | None = None,
    ) -> LLMConfig:
        """Build config from provider name and explicit API keys."""
        normalized = provider.lower()
        key_by_provider = {
            "openai": openai_api_key,
            "anthropic": anthropic_api_key,
            "gemini": gemini_api_key,
            "groq": groq_api_key,
        }
        api_key = key_by_provider.get(normalized) or ""
        if not api_key:
            env_name = {
                "openai": "OPENAI_API_KEY",
                "anthropic": "ANTHROPIC_API_KEY",
                "gemini": "GEMINI_API_KEY",
                "groq": "GROQ_API_KEY",
            }.get(normalized, "API key")
            raise LLMConfigurationError(f"{env_name} is required for {provider} provider")
        return cls(provider=normalized, model=model, api_key=api_key)


class LLMProvider:
    """Creates AutoGen :class:`ChatCompletionClient` instances."""

    @staticmethod
    def create(config: LLMConfig) -> Any:
        from autogen_core.models import ModelFamily, ModelInfo
        from autogen_ext.models.anthropic import AnthropicChatCompletionClient
        from autogen_ext.models.openai import OpenAIChatCompletionClient

        groq_model_info: ModelInfo = {
            "vision": False,
            "function_calling": True,
            "json_output": True,
            "family": ModelFamily.UNKNOWN,
            "structured_output": False,
            "multiple_system_messages": True,
        }

        provider = config.provider.lower()
        model = config.model

        if provider == "openai":
            return OpenAIChatCompletionClient(model=model, api_key=config.api_key)

        if provider == "anthropic":
            return AnthropicChatCompletionClient(model=model, api_key=config.api_key)

        if provider == "gemini":
            return OpenAIChatCompletionClient(
                model=model,
                api_key=config.api_key,
                base_url=GEMINI_OPENAI_BASE_URL,
            )

        if provider == "groq":
            return LoggingModel(
                model=model,
                api_key=config.api_key,
                base_url=GROQ_OPENAI_BASE_URL,
                model_info=groq_model_info,
                include_name_in_message=False,
                parallel_tool_calls=False,
            )

        raise LLMConfigurationError(f"Unsupported LLM provider: {config.provider}")
