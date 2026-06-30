"""Agent package exports (lazy-loaded to avoid heavy import chains)."""

from __future__ import annotations

from typing import TYPE_CHECKING

__all__ = [
    "AgentType",
    "EngineeringObjective",
    "PlannerAgent",
    "PlannerConfig",
    "ExecutionPlannerAgent",
    "ExecutionPlannerConfig",
]

if TYPE_CHECKING:
    from agents.execution_planner import ExecutionPlannerAgent
    from agents.objective import EngineeringObjective
    from agents.planner import PlannerAgent, PlannerConfig
    from agents.types import AgentType


def __getattr__(name: str) -> object:
    if name == "AgentType":
        from agents.types import AgentType

        return AgentType
    if name == "EngineeringObjective":
        from agents.objective import EngineeringObjective

        return EngineeringObjective
    if name in ("PlannerAgent", "PlannerConfig"):
        from agents.planner import PlannerAgent, PlannerConfig

        return PlannerAgent if name == "PlannerAgent" else PlannerConfig
    if name == "ExecutionPlannerAgent":
        from agents.execution_planner import ExecutionPlannerAgent

        return ExecutionPlannerAgent
    if name == "ExecutionPlannerConfig":
        from agents.execution_planner import ExecutionPlannerConfig

        return ExecutionPlannerConfig
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
