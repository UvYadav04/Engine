"""The Engine: pure multi-agent orchestration.

Wires shared services (event bus, repository memory, task store) and drives the
Execution Planner agent:

    user query -> Execution Planner -> Tasks

Agents load their own LLM config. The engine only injects shared services.
"""

from __future__ import annotations

from bootstrap import ensure_paths

ensure_paths()

import logging

from pydantic import BaseModel, Field

from agents.execution_planner.config import ExecutionPlannerConfig
from events.bus import EventBus
from events.types import Event, EventType
from memory.manager import MemoryManager
from repository import RepositoryIntelligence
from tasks.manager import TaskManager
from tasks.models import Task

logger = logging.getLogger("engine")

AGENT = "engine"


class EngineResult(BaseModel):
    user_query: str
    tasks: list[dict] = Field(default_factory=list)
    events: list[dict] = Field(default_factory=list)


class Engine:
    def __init__(
        self,
        *,
        repository: RepositoryIntelligence | None = None,
        event_bus: EventBus | None = None,
        execution_planner_config: ExecutionPlannerConfig | None = None,
    ) -> None:
        self._events = event_bus or EventBus()
        self._execution_planner_config = execution_planner_config
        self._memory = MemoryManager(event_bus=self._events)
        self._tasks = TaskManager(event_bus=self._events)
        self._repository: RepositoryIntelligence | None = repository
        self._repository_ready = False

    @property
    def events(self) -> EventBus:
        return self._events

    @property
    def task_manager(self) -> TaskManager:
        return self._tasks

    @property
    def memory_manager(self) -> MemoryManager:
        return self._memory

    async def attach_repository(
        self,
        repository: RepositoryIntelligence,
        *,
        reindex: bool = False,
    ) -> None:
        self._repository = repository
        self._repository_ready = False
        await self._ensure_repository_ready(reindex=reindex)

    async def _ensure_repository_ready(self, *, reindex: bool = False) -> None:
        if self._repository is None:
            raise RuntimeError("No repository attached. Pass one to Engine(...) or attach_repository().")
        if self._repository_ready:
            return

        self._events.emit_event(
            EventType.REPOSITORY_ATTACHED,
            agent=AGENT,
            message="Repository attached; ensuring index",
        )
        await self._repository.ensure_indexed(reindex=reindex)
        self._repository_ready = True
        self._events.emit_event(
            EventType.REPOSITORY_INDEXED,
            agent=AGENT,
            message="Repository index ready",
        )

    async def run(self, user_query: str) -> EngineResult:
        """Drive the workflow: Execution Planner -> Tasks."""
        await self._ensure_repository_ready()

        self._events.emit_event(
            EventType.ENGINE_STARTED,
            agent=AGENT,
            message="Engine run started",
            user_query=user_query,
        )

        try:
            from agents.execution_planner.agent import ExecutionPlannerAgent

            execution_planner = ExecutionPlannerAgent(
                repository=self._repository,
                memory_manager=self._memory,
                task_manager=self._tasks,
                event_bus=self._events,
                config=self._execution_planner_config,
            )
            tasks: list[Task] = await execution_planner.run(user_query)
        except Exception as exc:
            self._events.emit_event(
                EventType.ENGINE_FAILED,
                agent=AGENT,
                message=f"Engine run failed: {exc}",
                error=str(exc),
            )
            raise

        self._events.emit_event(
            EventType.ENGINE_COMPLETED,
            agent=AGENT,
            message=f"Engine run completed with {len(tasks)} task(s)",
            task_count=len(tasks),
        )

        return EngineResult(
            user_query=user_query,
            tasks=[task.to_dict() for task in tasks],
            events=[event.to_dict() for event in self._events.history],
        )

    def event_history(self) -> list[Event]:
        return self._events.history
