"""Planner agent tools."""

from __future__ import annotations

from typing import Any

from autogen_core.memory import ListMemory

from agents.objective import EngineeringObjective
from clarification.handler import ClarificationHandler
from events.bus import EventBus

from agents.planner.tools.ask_user import build_ask_user_tool
from agents.planner.tools.record_objective import build_record_objective_tool


def build_planner_tools(
    *,
    clarification_handler: ClarificationHandler,
    events: EventBus,
    memory: ListMemory,
    captured: dict[str, EngineeringObjective],
    agent: str = "planner",
) -> list[Any]:
    """Assemble all tools available to the Planner agent."""
    return [
        build_ask_user_tool(
            clarification_handler=clarification_handler,
            events=events,
            memory=memory,
            agent=agent,
        ),
        build_record_objective_tool(
            events=events,
            captured=captured,
            agent=agent,
        ),
    ]
