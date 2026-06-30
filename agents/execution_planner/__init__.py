__all__ = ["ClarificationMode", "ExecutionPlannerAgent", "ExecutionPlannerConfig"]


def __getattr__(name: str) -> object:
    if name in ("ExecutionPlannerConfig", "ClarificationMode"):
        from agents.execution_planner.config import ClarificationMode, ExecutionPlannerConfig

        return ExecutionPlannerConfig if name == "ExecutionPlannerConfig" else ClarificationMode
    if name == "ExecutionPlannerAgent":
        from agents.execution_planner.agent import ExecutionPlannerAgent

        return ExecutionPlannerAgent
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
