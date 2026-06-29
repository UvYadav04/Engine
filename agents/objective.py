"""The Planner's output contract.

The :class:`EngineeringObjective` is the hand-off artifact between the Planner
(understands the user) and the Execution Planner (understands the repository).
It is repository-agnostic by design.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class EngineeringObjective(BaseModel):
    goal: str
    requirements: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
    acceptance_criteria: list[str] = Field(default_factory=list)

    def as_prompt(self) -> str:
        def bullets(items: list[str]) -> str:
            return "\n".join(f"- {item}" for item in items) if items else "- (none specified)"

        return (
            f"Goal:\n{self.goal}\n\n"
            f"Requirements:\n{bullets(self.requirements)}\n\n"
            f"Constraints:\n{bullets(self.constraints)}\n\n"
            f"Acceptance Criteria:\n{bullets(self.acceptance_criteria)}"
        )
