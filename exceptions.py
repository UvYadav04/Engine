"""Engine-local exceptions.

Kept independent of the server so the engine package has no hard dependency on
``app.core.exceptions``.
"""

from __future__ import annotations


class EngineError(Exception):
    """Base class for all engine errors."""


class RepositoryIntelligenceError(EngineError):
    """Raised when a repository intelligence operation fails."""


class LLMConfigurationError(EngineError):
    """Raised when LLM provider settings are invalid or incomplete."""
