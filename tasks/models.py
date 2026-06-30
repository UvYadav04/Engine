"""Task store data model.

Tasks are deterministic engineering instructions produced by the Execution
Planner — not free-form prompts. Each task targets exactly one symbol or file
and carries everything a downstream worker would need to execute it.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


class TaskType(str, Enum):
    UPDATE_SYMBOL = "UPDATE_SYMBOL"
    CREATE_FILE = "CREATE_FILE"
    DELETE_SYMBOL = "DELETE_SYMBOL"
    DELETE_FILE = "DELETE_FILE"
    RUN_COMMAND = "RUN_COMMAND"


class TaskStatus(str, Enum):
    PENDING = "PENDING"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class Task:
    type: TaskType
    objective: str
    target: str = ""  # symbol reference, e.g. src/services/ai.ts::generatePaper
    path: str = ""  # file path for CREATE_FILE / DELETE_FILE
    requirements: list[str] = field(default_factory=list)
    suggested_imports: list[str] = field(default_factory=list)
    # IDs of tasks that must complete before this one can start.
    # Use this to express CREATE-before-MODIFY ordering in compound requests.
    depends_on: list[str] = field(default_factory=list)
    status: TaskStatus = TaskStatus.PENDING
    execution_summary: str = ""
    artifacts: list[str] = field(default_factory=list)
    attempts: int = 0
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    created_at: datetime = field(default_factory=_now)
    updated_at: datetime = field(default_factory=_now)

    @property
    def reference(self) -> str:
        return self.target or self.path or "(unspecified)"

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "type": self.type.value,
            "objective": self.objective,
            "target": self.target,
            "path": self.path,
            "requirements": list(self.requirements),
            "suggested_imports": list(self.suggested_imports),
            "depends_on": list(self.depends_on),
            "status": self.status.value,
            "execution_summary": self.execution_summary,
            "artifacts": list(self.artifacts),
            "attempts": self.attempts,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }
