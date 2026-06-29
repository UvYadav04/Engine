from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, Field

from clarification.handler import (
    AutoClarificationHandler,
    CLIClarificationHandler,
    ClarificationHandler,
)
from llm.provider import LLMConfig, LLMProvider
from settings import get_settings

if TYPE_CHECKING:
    from autogen_core.models import ChatCompletionClient

ClarificationMode = Literal["auto", "cli"]

_CONFIG_PATH = Path(__file__).with_name("planner.config.json")


class LLMProfile(BaseModel):
    provider: str
    model: str


class PlannerConfigFile(BaseModel):
    llm: LLMProfile
    fallback_llm: LLMProfile | None = None
    clarification_mode: ClarificationMode = "auto"
    agent_max_tool_iterations: int = Field(default=2, ge=1)
    reflect_on_tool_use: bool = True


@dataclass(frozen=True)
class PlannerConfig:
    llm: LLMProfile
    fallback_llm: LLMProfile
    clarification_mode: ClarificationMode = "auto"
    agent_max_tool_iterations: int = 2
    reflect_on_tool_use: bool = True

    @classmethod
    def load(cls, path: str | Path | None = None) -> PlannerConfig:
        config_path = Path(path) if path else _CONFIG_PATH
        raw = json.loads(config_path.read_text(encoding="utf-8"))
        parsed = PlannerConfigFile.model_validate(raw)
        fallback = parsed.fallback_llm or parsed.llm
        return cls(
            llm=parsed.llm,
            fallback_llm=fallback,
            clarification_mode=parsed.clarification_mode,
            agent_max_tool_iterations=parsed.agent_max_tool_iterations,
            reflect_on_tool_use=parsed.reflect_on_tool_use,
        )

    def with_clarification_mode(self, mode: ClarificationMode) -> PlannerConfig:
        return PlannerConfig(
            llm=self.llm,
            fallback_llm=self.fallback_llm,
            clarification_mode=mode,
            agent_max_tool_iterations=self.agent_max_tool_iterations,
            reflect_on_tool_use=self.reflect_on_tool_use,
        )

    def create_model_client(self) -> ChatCompletionClient:
        return LLMProvider.create(self._llm_config(self.llm))

    def create_fallback_model_client(self) -> ChatCompletionClient:
        return LLMProvider.create(self._llm_config(self.fallback_llm))

    def create_clarification_handler(self) -> ClarificationHandler:
        if self.clarification_mode == "cli":
            return CLIClarificationHandler()
        return AutoClarificationHandler()

    @staticmethod
    def _llm_config(profile: LLMProfile) -> LLMConfig:
        settings = get_settings()
        return LLMConfig(
            provider=profile.provider.lower(),
            model=profile.model,
            api_key=settings.api_key_for(profile.provider),
        )
