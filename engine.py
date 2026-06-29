"""The Engine: pure multi-agent orchestration.

Responsibilities are deliberately thin — the engine wires shared services
(event bus, repository memory, task store) and drives agents in sequence:

    user query -> Planner -> EngineeringObjective -> Execution Planner -> Tasks

It does not perform repository reasoning or editing itself. Agents are
self-contained; the engine wires shared services (event bus, repository memory,
task store) and drives agents in sequence.

This V1 implements the workflow up to and including the Execution Planner
(task creation). The Engineering Manager / worker layer is intentionally not
wired yet, but TaskManager already exposes the consumption API it will use.
"""

from __future__ import annotations

from bootstrap import ensure_paths

ensure_paths()

import logging

from pydantic import BaseModel, Field

from agents.objective import EngineeringObjective
from agents.planner.config import PlannerConfig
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
    objective: EngineeringObjective
    tasks: list[dict] = Field(default_factory=list)
    events: list[dict] = Field(default_factory=list)


class Engine:
    def __init__(
        self,
        *,
        repository: RepositoryIntelligence | None = None,
        event_bus: EventBus | None = None,
        planner_config: PlannerConfig | None = None,
        max_tool_iterations: int = 24,
    ) -> None:
        self._events = event_bus or EventBus()
        self._max_tool_iterations = max_tool_iterations

        self._memory = MemoryManager(event_bus=self._events)
        self._tasks = TaskManager(event_bus=self._events)
        # A provider may be injected here for convenience; indexing (async I/O)
        # is deferred to attach_repository()/run() since __init__ can't await.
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
        """Drive the workflow: Planner -> Execution Planner -> Tasks."""
        # Index lazily if a provider was injected via the constructor and not
        # yet attached. Safe to call repeatedly; the provider guards itself.
        await self._ensure_repository_ready()

        self._events.emit_event(
            EventType.ENGINE_STARTED,
            agent=AGENT,
            message="Engine run started",
            user_query=user_query,
        )

        try:
            from agents.planner.agent import PlannerAgent

            planner = PlannerAgent(event_bus=self._events)
            objective = await planner.run(user_query)

            tasks: list[Task] = []
            # execution_planner = ExecutionPlannerAgent(
            #     repository=self._repository,
            #     memory_manager=self._memory,
            #     task_manager=self._tasks,
            #     event_bus=self._events,
            #     max_tool_iterations=self._max_tool_iterations,
            # )
            # tasks = await execution_planner.run(objective)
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
            objective=objective,
            tasks=[task.to_dict() for task in tasks],
            events=[event.to_dict() for event in self._events.history],
        )

    def event_history(self) -> list[Event]:
        return self._events.history
