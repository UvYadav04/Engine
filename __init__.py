"""CloudBridge multi-agent software engineering engine."""

from __future__ import annotations

from typing import TYPE_CHECKING

__all__ = ["Engine", "EngineResult", "RepositoryIntelligence", "RepowiseRepository"]

if TYPE_CHECKING:
    from .engine import Engine, EngineResult
    from .repository import RepositoryIntelligence, RepowiseRepository


def __getattr__(name: str) -> object:
    if name in ("Engine", "EngineResult"):
        from .engine import Engine, EngineResult

        return Engine if name == "Engine" else EngineResult
    if name in ("RepositoryIntelligence", "RepowiseRepository"):
        from .repository import RepositoryIntelligence, RepowiseRepository

        return RepositoryIntelligence if name == "RepositoryIntelligence" else RepowiseRepository
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
