"""Structured memory nodes.

Every raw MCP/Repowise response is converted into a :class:`MemoryNode` exactly
once. The full ``raw`` payload is retained in repository memory but is never
fed back into the LLM verbatim on every step. Agents instead receive compact
projections (see :mod:`engine.memory.manager`) and can explicitly recall the
full payload by node id when needed.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum


class MemoryNodeType(str, Enum):
    OVERVIEW = "overview"
    SEARCH = "search"
    CONTEXT = "context"
    SYMBOL = "symbol"
    ANSWER = "answer"


# Maps the originating tool name to the kind of memory node it produces.
TOOL_TO_NODE_TYPE: dict[str, MemoryNodeType] = {
    "get_overview": MemoryNodeType.OVERVIEW,
    "get_repository_overview": MemoryNodeType.OVERVIEW,
    "search_codebase": MemoryNodeType.SEARCH,
    "search_code": MemoryNodeType.SEARCH,
    "get_context": MemoryNodeType.CONTEXT,
    "get_symbol": MemoryNodeType.SYMBOL,
    "get_answer": MemoryNodeType.ANSWER,
    "ask": MemoryNodeType.ANSWER,
    "ask_repository": MemoryNodeType.ANSWER,
}


@dataclass
class MemoryNode:
    type: MemoryNodeType
    label: str
    raw: str
    summary: str
    source_tool: str
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def raw_length(self) -> int:
        return len(self.raw)
