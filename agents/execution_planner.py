"""Execution Planner Agent.

The only agent that explores the repository. It receives the Planner's
:class:`EngineeringObjective` and performs unlimited Repowise tool calls until
it understands the repository well enough to convert the objective into
concrete engineering tasks.

Key wiring:
* Repository tools (overview/search/context/symbol/ask) are wrapped so every
  raw result is ingested by the :class:`MemoryManager` and the agent only ever
  sees a projection sized for the Execution Planner.
* Task tools (``create_task``) write into the :class:`TaskManager`.
* ``recall_memory`` lets the agent re-expand any previously hidden node without
  another MCP round-trip.
* Every tool invocation is logged as an event.
"""

from __future__ import annotations

import logging
from typing import Any

from autogen_agentchat.agents import AssistantAgent
from autogen_agentchat.base import TaskResult
from autogen_agentchat.messages import TextMessage
from autogen_agentchat.messages import (
    ToolCallRequestEvent,
    ToolCallExecutionEvent,
    ToolCallSummaryMessage,
    TextMessage,
)
from autogen_agentchat.base import TaskResult

from agents.objective import EngineeringObjective
from agents.tools import build_repository_tools, build_task_tools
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

_SYSTEM_MESSAGE = """
You are the Execution Planner in a multi-agent software engineering system.

You are given an engineering objective. You are the ONLY agent allowed to
explore the repository. Your job is to understand the repository deeply enough
to convert the objective into precise, deterministic engineering tasks.

You do NOT edit code. You only investigate and then create tasks.

Available repository tools (call as many times as needed):
- get_overview(): high-level architecture.
- search_codebase(query): semantic search for relevant code.
- ask_repository(question): natural-language question about the repo.
- get_context(target): context for a file/module/symbol.
- get_symbol(symbol): exact source + metadata for a symbol.
- recall_memory(node_id): re-expand earlier tool output stored in memory.

Workflow:
1. Start with get_overview().
2. Use search_codebase() and ask_repository() to locate candidate edit targets.
3. Use get_context() then get_symbol() to VERIFY a candidate truly needs change.
   - If a symbol only delegates and needs no change, do NOT create a task.
4. For every required change, call create_task(...).

Task creation:
- create_task(type, objective, target, path, requirements, suggested_imports)
- type is one of: UPDATE_SYMBOL, CREATE_FILE, DELETE_SYMBOL, DELETE_FILE, RUN_COMMAND.
- For UPDATE_SYMBOL/DELETE_SYMBOL set `target` to a symbol reference like
  "path/to/file.py::function_name".
- For CREATE_FILE/DELETE_FILE set `path` to the file path.
- requirements must be concrete and preserve existing behaviour where relevant.

Finish only after every required repository modification has been converted into
a task. When done, reply with a short plain-text summary of the tasks created
and stop.
""".strip()


class ExecutionPlannerAgent:
    def __init__(
        self,
        *,
        model_client: Any,
        repository: RepositoryIntelligence,
        memory_manager: MemoryManager,
        task_manager: TaskManager,
        event_bus: EventBus,
        max_tool_iterations: int = 24,
    ) -> None:
        self._model = model_client
        self._repository = repository
        self._memory = memory_manager
        self._tasks = task_manager
        self._events = event_bus
        self._max_tool_iterations = max_tool_iterations

    async def run(self, objective: EngineeringObjective) -> list[Task]:
        self._events.emit_event(
            EventType.EXECUTION_PLANNER_STARTED,
            agent=AGENT,
            message="Beginning repository discovery",
            objective=objective.model_dump(),
        )

        tools = [
            *build_repository_tools(
                repository=self._repository,
                memory=self._memory,
                events=self._events,
                agent_name=AGENT,
                agent_type=_AGENT_TYPE,
            ),
            *build_task_tools(tasks=self._tasks, events=self._events, agent_name=AGENT),
        ]
        agent = AssistantAgent(
            name=AGENT,
            model_client=self._model,
            system_message=_SYSTEM_MESSAGE,
            tools=tools,
            max_tool_iterations=self._max_tool_iterations,
            reflect_on_tool_use=True,
        )

        task_prompt = (
            "Engineering objective to plan for:\n\n"
            f"{objective.as_prompt()}\n\n"
            "Explore the repository and create one task per required change. "
            "Begin with get_overview()."
        )



        result = None

        async for event in agent.run_stream(task=task_prompt):

            if isinstance(event, ToolCallRequestEvent):
                print("\n🔧 TOOL REQUEST")
                print(event.model_dump_json(indent=2))

            elif isinstance(event, ToolCallExecutionEvent):
                print("\n✅ TOOL RESULT")
                print(event.model_dump_json(indent=2))

            elif isinstance(event, ToolCallSummaryMessage):
                print("\n📋 TOOL SUMMARY")
                print(event.content)

            elif isinstance(event, TextMessage):
                print("\n💬 ASSISTANT")
                print(event.content)

            elif isinstance(event, TaskResult):
                result = event
        summary = self._extract_summary(result.messages)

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
