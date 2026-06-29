"""Event vocabulary for the engine.

Every meaningful decision an agent makes is recorded as an :class:`Event`. The
event stream is the single source of truth for "what happened" during a run and
is designed to be serialised and streamed to the server (and ultimately the UI)
once the engine is integrated.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


class EventType(str, Enum):
    ENGINE_STARTED = "engine.started"
    ENGINE_COMPLETED = "engine.completed"
    ENGINE_FAILED = "engine.failed"

    REPOSITORY_ATTACHED = "repository.attached"
    REPOSITORY_INDEXED = "repository.indexed"

    PLANNER_STARTED = "planner.started"
    PLANNER_CLARIFICATION_REQUESTED = "planner.clarification_requested"
    PLANNER_CLARIFICATION_ANSWERED = "planner.clarification_answered"
    PLANNER_OBJECTIVE_READY = "planner.objective_ready"

    EXECUTION_PLANNER_STARTED = "execution_planner.started"
    EXECUTION_PLANNER_COMPLETED = "execution_planner.completed"

    TOOL_CALLED = "tool.called"
    TOOL_RESULT = "tool.result"

    MEMORY_NODE_ADDED = "memory.node_added"
    MEMORY_RECALLED = "memory.recalled"

    TASK_CREATED = "task.created"
    TASK_UPDATED = "task.updated"

    AGENT_DECISION = "agent.decision"


@dataclass(frozen=True)
class Event:
    """An immutable record of something an agent decided or did."""

    type: EventType
    agent: str
    message: str
    payload: dict[str, Any] = field(default_factory=dict)
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "timestamp": self.timestamp.isoformat(),
            "type": self.type.value,
            "agent": self.agent,
            "message": self.message,
            "payload": self.payload,
        }
