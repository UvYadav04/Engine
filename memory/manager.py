"""MemoryManager: the projection layer between tools and agents.

Architecture mandates that raw tool output is *never* repeatedly inserted into
the LLM context. Instead every tool result flows through this manager which:

1. Ingests the raw payload into :class:`RepositoryMemory` as a single node.
2. Computes a compact summary.
3. Returns a *projection* sized for the requesting agent type.

Different agents get different budgets. The Execution Planner (which explores
the repo) gets a richer view than downstream agents like the Engineering
Manager, which only needs task-relevant pointers. Hidden detail always remains
recallable by node id without another MCP round-trip.
"""

from __future__ import annotations

from agents.types import AgentType
from events.bus import EventBus
from events.types import EventType
from memory.nodes import TOOL_TO_NODE_TYPE, MemoryNode, MemoryNodeType
from memory.repository_memory import RepositoryMemory

# How many characters of a single tool result each agent is allowed to see
# directly. Everything beyond this stays in memory and is recallable by id.
_PROJECTION_BUDGET: dict[AgentType, int] = {
    AgentType.EXECUTION_PLANNER: 2000,
    AgentType.ENGINEERING_MANAGER: 800,
    AgentType.PLANNER: 0,  # the planner never sees repository content
}

_DEFAULT_BUDGET = 1200
_SUMMARY_CHARS = 240


class MemoryManager:
    def __init__(self, *, event_bus: EventBus, memory: RepositoryMemory | None = None) -> None:
        self._memory = memory or RepositoryMemory()
        self._events = event_bus

    @property
    def memory(self) -> RepositoryMemory:
        return self._memory

    def ingest(self, *, source_tool: str, label: str, raw: str) -> MemoryNode:
        """Store a raw tool result as a single structured memory node."""
        node_type = TOOL_TO_NODE_TYPE.get(source_tool, MemoryNodeType.CONTEXT)
        node = MemoryNode(
            type=node_type,
            label=label,
            raw=raw or "",
            summary=self._summarize(raw or ""),
            source_tool=source_tool,
        )
        self._memory.add(node)
        self._events.emit_event(
            EventType.MEMORY_NODE_ADDED,
            agent="memory_manager",
            message=f"Stored {node.type.value} node '{label}' ({node.raw_length} chars)",
            node_id=node.id,
            node_type=node.type.value,
            label=label,
            raw_length=node.raw_length,
        )
        return node

    def project_tool_result(self, agent_type: AgentType, node: MemoryNode) -> str:
        """Return what a given agent is allowed to see for a single tool result."""
        budget = _PROJECTION_BUDGET.get(agent_type, _DEFAULT_BUDGET)
        if budget <= 0:
            return f"[memory:{node.id}] {node.summary}"

        body = node.raw.strip()
        header = f"[memory:{node.id}] {node.type.value} — {node.label}"
        if len(body) <= budget:
            return f"{header}\n{body}"

        truncated = body[:budget].rstrip()
        hidden = len(body) - len(truncated)
        return (
            f"{header}\n{truncated}\n"
            f"... [{hidden} more chars stored in memory node {node.id}; "
            f"call recall_memory('{node.id}') to retrieve the full content]"
        )

    def working_context(self, agent_type: AgentType) -> str:
        """A compressed index of everything known so far, for the given agent."""
        nodes = self._memory.all()
        if not nodes:
            return "Repository memory is empty. No tools have been called yet."

        lines = [f"Repository memory ({len(nodes)} nodes):"]
        for node in nodes:
            lines.append(f"- [{node.id}] {node.type.value}: {node.label} — {node.summary}")
        if agent_type is not AgentType.EXECUTION_PLANNER:
            lines.append(
                "(Full content is hidden. Use recall_memory(node_id) to expand a node.)"
            )
        return "\n".join(lines)

    def recall(self, node_id: str, *, agent: str = "unknown") -> str:
        node = self._memory.get(node_id)
        if node is None:
            return f"No memory node found with id '{node_id}'."
        self._events.emit_event(
            EventType.MEMORY_RECALLED,
            agent=agent,
            message=f"Recalled full content of node {node_id} ({node.label})",
            node_id=node_id,
        )
        return f"[memory:{node.id}] {node.type.value} — {node.label}\n{node.raw}"

    @staticmethod
    def _summarize(raw: str) -> str:
        text = " ".join(raw.split())
        if len(text) <= _SUMMARY_CHARS:
            return text or "(empty result)"
        return text[:_SUMMARY_CHARS].rstrip() + "…"
