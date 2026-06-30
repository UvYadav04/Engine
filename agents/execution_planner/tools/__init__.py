"""Execution Planner agent tools."""

from __future__ import annotations

from typing import Any

from autogen_core.memory import ListMemory

from agents.types import AgentType
from clarification.handler import ClarificationHandler
from events.bus import EventBus
from memory.manager import MemoryManager
from repository import RepositoryIntelligence
from tasks.manager import TaskManager

from agents.execution_planner.tools.ask_user import build_ask_user_tool
from agents.execution_planner.tools.create_task import build_create_task_tool
from agents.execution_planner.tools.repository import build_repository_tools


def build_execution_planner_tools(
    *,
    repository: RepositoryIntelligence,
    memory: MemoryManager,
    tasks: TaskManager,
    events: EventBus,
    clarification_handler: ClarificationHandler,
    agent_memory: ListMemory,
    agent: str = "execution_planner",
    agent_type: AgentType = AgentType.EXECUTION_PLANNER,
) -> list[Any]:
    tools = [
        build_ask_user_tool(
            clarification_handler=clarification_handler,
            events=events,
            memory=agent_memory,
            agent=agent,
        ),
        *build_repository_tools(
            repository=repository,
            memory=memory,
            events=events,
            agent_name=agent,
            agent_type=agent_type,
        ),
        build_create_task_tool(tasks=tasks, agent_name=agent),
    ]
    print("Execution Planner tools:", tools)
    return tools