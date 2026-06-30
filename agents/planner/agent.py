"""Planner Agent.

Responsibility: understand the user's request and turn it into a precise,
repository-agnostic :class:`EngineeringObjective`. The Planner never knows
anything about the repository.

The Planner is self-contained: it loads its own LLM client and clarification
policy from :class:`PlannerConfig` and runs an autonomous reasoning loop where it
can think, call ``ask_user`` mid-process, persist Q&A into memory, and finally
call ``record_objective`` once confident.
"""

from __future__ import annotations

import json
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
from autogen_core.models import SystemMessage, UserMessage
from pydantic import ValidationError

from agents.objective import EngineeringObjective
from agents.planner.config import PlannerConfig
from agents.planner.prompt import FALLBACK_SYSTEM, SYSTEM_MESSAGE, build_task_prompt
from agents.planner.tools import build_planner_tools
from agents.utils import strip_json_fences
from events.bus import EventBus
from events.types import EventType

logger = logging.getLogger("engine.planner")

AGENT = "planner"


class PlannerAgent:
    def __init__(
        self,
        *,
        config: PlannerConfig | None = None,
        event_bus: EventBus | None = None,
    ) -> None:
        self._config = config or PlannerConfig.load()
        self._model = self._config.create_model_client()
        self._fallback_model = self._config.create_fallback_model_client()
        self._clarification = self._config.create_clarification_handler()
        self._events = event_bus or EventBus()

    async def run(self, user_query: str) -> EngineeringObjective:
        self._events.emit_event(
            EventType.PLANNER_STARTED,
            agent=AGENT,
            message="Interpreting user request",
            user_query=user_query,
        )

        memory = ListMemory(name="planner_memory")
        await memory.add(
            MemoryContent(content=f"User request: {user_query}", mime_type=MemoryMimeType.TEXT)
        )

        captured: dict[str, EngineeringObjective] = {}
        agent = AssistantAgent(
            name=AGENT,
            model_client=self._model,
            system_message=SYSTEM_MESSAGE,
            memory=[memory],
            tools=build_planner_tools(
                clarification_handler=self._clarification,
                events=self._events,
                memory=memory,
                captured=captured,
            ),
            max_tool_iterations=self._config.agent_max_tool_iterations,
            reflect_on_tool_use=self._config.reflect_on_tool_use,
        )

        task = build_task_prompt(user_query)

        result = None

        async for event in agent.run_stream(task=task):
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

        objective = captured.get("objective")
        if objective is None:
            logger.info("Planner did not call record_objective; running fallback synthesis")
            objective = await self._fallback_objective(user_query, result.messages)

        self._events.emit_event(
            EventType.PLANNER_OBJECTIVE_READY,
            agent=AGENT,
            message="Engineering objective ready",
            objective=objective.model_dump(),
        )
        return objective

    async def _fallback_objective(
        self,
        user_query: str,
        messages: list[Any],
    ) -> EngineeringObjective:
        notes = "\n".join(
            getattr(message, "content", "")
            for message in messages
            if isinstance(getattr(message, "content", None), str)
        )
        prompt = (
            f"User request:\n{user_query}\n\n"
            f"Planner reasoning and any clarification answers:\n{notes}\n\n"
            "Produce the engineering objective JSON."
        )
        response = await self._fallback_model.create(
            messages=[
                SystemMessage(content=FALLBACK_SYSTEM),
                UserMessage(content=prompt, source=AGENT),
            ],
            json_output=True,
        )
        raw = response.content if isinstance(response.content, str) else json.dumps(response.content)
        raw = strip_json_fences(raw)
        try:
            return EngineeringObjective.model_validate_json(raw)
        except ValidationError as exc:
            logger.error("Planner fallback produced invalid objective JSON: %s", raw)
            raise ValueError("Planner failed to produce a valid engineering objective") from exc
