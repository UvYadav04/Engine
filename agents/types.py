"""Agent identities.

The :class:`AgentType` drives how the :class:`~engine.memory.manager.MemoryManager`
projects raw tool output: different agents are allowed to "see" different
amounts and shapes of repository knowledge.
"""

from __future__ import annotations

from enum import Enum


class AgentType(str, Enum):
    PLANNER = "planner"
    EXECUTION_PLANNER = "execution_planner"
    ENGINEERING_MANAGER = "engineering_manager"
