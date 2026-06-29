"""Small shared helpers for engine agents."""

from __future__ import annotations


def strip_json_fences(content: str) -> str:
    """Remove ```json fences some models wrap structured output in."""
    normalized = content.strip()
    if normalized.startswith("```json"):
        normalized = normalized.removeprefix("```json").strip()
    elif normalized.startswith("```"):
        normalized = normalized.removeprefix("```").strip()
    if normalized.endswith("```"):
        normalized = normalized.removesuffix("```").strip()
    return normalized
