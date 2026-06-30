"""Execution Planner Agent.

Receives the user's request, explores the repository, and creates engineering
tasks. Loads its own LLM and clarification policy from :class:`ExecutionPlannerConfig`.
Repository, memory, and task store are shared services injected by the Engine.
"""

from __future__ import annotations

import logging
from typing import Any

from autogen_agentchat.agents import AssistantAgent
from autogen_agentchat.base import TaskResult
from autogen_agentchat.messages import (
    TextMessage,
    ToolCallExecutionEvent,
    ToolCallRequestEvent,
    ToolCallSummaryMessage,
)
from autogen_core.memory import ListMemory, MemoryContent, MemoryMimeType

from agents.execution_planner.config import ExecutionPlannerConfig
from agents.execution_planner.prompt import SYSTEM_MESSAGE, build_task_prompt
from agents.execution_planner.tools import build_execution_planner_tools
from agents.types import AgentType
from events.bus import EventBus
from events.types import EventType
from memory.manager import MemoryManager
from repository import RepositoryIntelligence
from tasks.manager import TaskManager
from tasks.models import Task

logger = logging.getLogger("engine.execution_planner")

AGENT = "execution_planner"
_AGENT_TYPE = AgentType.EXECUTION_PLANNER


class ExecutionPlannerAgent:
    def __init__(
        self,
        *,
        repository: RepositoryIntelligence,
        memory_manager: MemoryManager,
        task_manager: TaskManager,
        event_bus: EventBus | None = None,
        config: ExecutionPlannerConfig | None = None,
    ) -> None:
        self._config = config or ExecutionPlannerConfig.load()
        self._model = self._config.create_model_client()
        self._clarification = self._config.create_clarification_handler()
        self._repository = repository
        self._memory = memory_manager
        self._tasks = task_manager
        self._events = event_bus or EventBus()

    async def run(self, user_query: str) -> list[Task]:
        self._events.emit_event(
            EventType.EXECUTION_PLANNER_STARTED,
            agent=AGENT,
            message="Beginning repository discovery",
            user_query=user_query,
        )

        agent_memory = ListMemory(name="execution_planner_memory")
        await agent_memory.add(
            MemoryContent(content=f"User request: {user_query}", mime_type=MemoryMimeType.TEXT)
        )

        agent = AssistantAgent(
            name=AGENT,
            model_client=self._model,
            system_message=SYSTEM_MESSAGE,
            memory=[agent_memory],
            tools=build_execution_planner_tools(
                repository=self._repository,
                memory=self._memory,
                tasks=self._tasks,
                events=self._events,
                clarification_handler=self._clarification,
                agent_memory=agent_memory,
                agent=AGENT,
                agent_type=_AGENT_TYPE,
            ),
            max_tool_iterations=self._config.agent_max_tool_iterations,
            reflect_on_tool_use=self._config.reflect_on_tool_use,
        )

        task_prompt = build_task_prompt(user_query)

        result = None

        async for event in agent.run_stream(task=task_prompt):
            if isinstance(event, ToolCallRequestEvent):
                print("\n🔧 TOOL CALLS REQUESTED")
                for call in event.content:
                    try:
                        import json as _json
                        args = _json.dumps(_json.loads(call.arguments), indent=2)
                    except Exception:
                        args = call.arguments
                    print(f"  → {call.name}({args})")

            elif isinstance(event, ToolCallExecutionEvent):
                print("\n✅ TOOL RESULTS")
                for res in event.content:
                    content_str = str(res.content)
                    preview = content_str[:400] + ("…" if len(content_str) > 400 else "")
                    print(f"  ← {res.call_id}: {preview}")

            elif isinstance(event, ToolCallSummaryMessage):
                print("\n📋 TOOL SUMMARY")
                print(event.content)

            elif isinstance(event, TextMessage):
                print("\n💬 ASSISTANT")
                print(event.content)

            elif isinstance(event, TaskResult):
                result = event

        summary = self._extract_summary(result.messages if result else [])

        created = self._tasks.all_tasks()
        self._events.emit_event(
            EventType.EXECUTION_PLANNER_COMPLETED,
            agent=AGENT,
            message=f"Repository discovery complete; {len(created)} task(s) created",
            summary=summary,
            task_ids=[task.id for task in created],
        )
        return created

    @staticmethod
    def _extract_summary(messages: list[Any]) -> str:
        for message in reversed(messages):
            if isinstance(message, TextMessage) and message.source == AGENT:
                content = message.content.strip()
                if content:
                    return content
        return ""
