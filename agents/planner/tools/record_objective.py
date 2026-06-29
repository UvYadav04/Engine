
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from agents.objective import EngineeringObjective
from events.bus import EventBus
from events.types import EventType


def build_record_objective_tool(
    *,
    events: EventBus,
    captured: dict[str, EngineeringObjective],
    agent: str = "planner",
) -> Callable[..., Any]:

    async def record_objective(
            goal: str,
            assumptions: list[str],
            acceptance_criteria: list[str],
            constraints: list[str] = [],
            repo_investigation: list[str] = [],
        ) -> str:
            objective = EngineeringObjective(
                goal=goal.strip(),
                assumptions=[a.strip() for a in (assumptions or []) if a.strip()],
                acceptance_criteria=[a.strip() for a in (acceptance_criteria or []) if a.strip()],
                constraints=[c.strip() for c in (constraints or []) if c.strip()],
                repo_investigation=[r.strip() for r in (repo_investigation or []) if r.strip()],
            )
            captured["objective"] = objective
            events.emit_event(
                EventType.AGENT_DECISION,
                agent=agent,
                message="Recorded engineering objective",
                objective=objective.model_dump(),
            )
            return "Objective recorded."

    return record_objective
