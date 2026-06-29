"""ask_user tool for the Planner agent."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from autogen_core.memory import ListMemory

from agents.planner.tools.clarification import run_clarification_round
from clarification.handler import ClarificationHandler
from events.bus import EventBus


def build_ask_user_tool(
    *,
    clarification_handler: ClarificationHandler,
    events: EventBus,
    memory: ListMemory,
    agent: str = "planner",
) -> Callable[..., Any]:

    async def ask_user(questions: list[str], reason: str = "") -> str:
        return await run_clarification_round(
            questions=questions,
            reason=reason,
            handler=clarification_handler,
            events=events,
            memory=memory,
            agent=agent,
        )

    return ask_user
