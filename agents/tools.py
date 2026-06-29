"""Agent tool factories.

A single place that turns the shared services into AutoGen-compatible tools, so
agents don't hand-roll tool wrappers. Two families are provided:

* :func:`build_repository_tools` — wraps a :class:`RepositoryIntelligence`
  provider (e.g. :class:`~engine.repository.RepowiseRepository`). Every result
  is recorded in repository memory and the agent receives a projection sized
  for its agent type; ``recall_memory`` re-expands hidden detail. Every call is
  logged as an event.
* :func:`build_task_tools` — exposes the task store's ``create_task`` so an
  agent can turn findings into deterministic engineering tasks.
"""

from __future__ import annotations

from typing import Any, Callable

from agents.types import AgentType
from events.bus import EventBus
from events.types import EventType
from memory.manager import MemoryManager
from repository import RepositoryIntelligence
from tasks.manager import TaskManager
from tasks.models import TaskType


def build_repository_tools(
    *,
    repository: RepositoryIntelligence,
    memory: MemoryManager,
    events: EventBus,
    agent_name: str,
    agent_type: AgentType,
) -> list[Callable[..., Any]]:
    """Build repository-exploration tools backed by ``repository``."""

    def _log_call(tool: str, **args: Any) -> None:
        events.emit_event(
            EventType.TOOL_CALLED,
            agent=agent_name,
            message=f"Calling {tool}({', '.join(f'{k}={v!r}' for k, v in args.items())})",
            tool=tool,
            arguments=args,
        )

    def _ingest(tool: str, label: str, raw: str) -> str:
        events.emit_event(
            EventType.TOOL_RESULT,
            agent=agent_name,
            message=f"{tool} returned {len(raw)} chars (stored in memory)",
            tool=tool,
            raw_length=len(raw),
        )
        node = memory.ingest(source_tool=tool, label=label, raw=raw)
        return memory.project_tool_result(agent_type, node)

    async def get_overview() -> str:
        """Get a high-level repository architecture overview."""
        _log_call("get_overview")
        raw = await repository.get_repository_overview()
        return _ingest("get_overview", "repository-overview", raw)

    async def search_codebase(query: str) -> str:
        """Semantically search the repository for code and documentation."""
        _log_call("search_codebase", query=query)
        raw = await repository.search_code(query)
        return _ingest("search_codebase", f"search:{query}", raw)

    async def ask_repository(question: str) -> str:
        """Ask a natural-language question about the repository."""
        _log_call("ask_repository", question=question)
        raw = await repository.ask(question)
        return _ingest("ask_repository", f"ask:{question}", raw)

    async def get_context(target: str) -> str:
        """Get contextual information for a file, module, or symbol."""
        _log_call("get_context", target=target)
        raw = await repository.get_context(target)
        return _ingest("get_context", f"context:{target}", raw)

    async def get_symbol(symbol: str) -> str:
        """Get exact source code and metadata for an indexed symbol."""
        _log_call("get_symbol", symbol=symbol)
        raw = await repository.get_symbol(symbol)
        return _ingest("get_symbol", f"symbol:{symbol}", raw)

    async def recall_memory(node_id: str) -> str:
        """Re-expand the full content of a previously stored memory node."""
        _log_call("recall_memory", node_id=node_id)
        return memory.recall(node_id, agent=agent_name)

    return [get_overview, search_codebase, ask_repository, get_context, get_symbol, recall_memory]


def build_task_tools(
    *,
    tasks: TaskManager,
    events: EventBus,
    agent_name: str,
) -> list[Callable[..., Any]]:
    """Build task-store tools (currently ``create_task``)."""

    async def create_task(
        type: str,
        objective: str,
        target: str = "",
        path: str = "",
        requirements: list[str] | None = None,
        suggested_imports: list[str] | None = None,
    ) -> str:
        """Create a deterministic engineering task for a required change.

        type: one of UPDATE_SYMBOL, CREATE_FILE, DELETE_SYMBOL, DELETE_FILE,
        RUN_COMMAND. Use `target` (file::symbol) for symbol tasks and `path`
        for file tasks.
        """
        try:
            task_type = TaskType(type.strip().upper())
        except ValueError:
            valid = ", ".join(t.value for t in TaskType)
            return f"Invalid task type '{type}'. Valid types: {valid}."

        task = tasks.create_task(
            type=task_type,
            objective=objective,
            target=target,
            path=path,
            requirements=requirements,
            suggested_imports=suggested_imports,
            agent=agent_name,
        )
        return f"Created task {task.id} [{task.type.value}] for {task.reference}."

    return [create_task]
