__all__ = ["ClarificationMode", "PlannerAgent", "PlannerConfig"]


def __getattr__(name: str) -> object:
    if name in ("PlannerConfig", "ClarificationMode"):
        from agents.planner.config import ClarificationMode, PlannerConfig

        return PlannerConfig if name == "PlannerConfig" else ClarificationMode
    if name == "PlannerAgent":
        from agents.planner.agent import PlannerAgent

        return PlannerAgent
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
