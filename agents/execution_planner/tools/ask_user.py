"""ask_user tool for the Execution Planner agent."""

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
    agent: str = "execution_planner",
) -> Callable[..., Any]:
    async def ask_user(questions: list[str], reason: str) -> str:
        """Ask the user clarifying questions — use sparingly and only as a last resort.

        Before calling, classify each uncertainty:
          • Resolvable by reading the repo → resolve it yourself first.
          • An edge case that doesn't change the plan → assume a safe default
            and proceed.
          • A genuine intent/scope fork that code cannot resolve → ask here.

        For corrective ("fix X") or unbounded-scope ("integrate everywhere")
        requests, asking AFTER investigation is legitimate — but ground each
        question in what you found:
          Good: "I read the auth middleware; the likely issues are A or B — which one?"
          Bad:  "What do you mean by 'fix auth'?"

        Never ask blindly before exploring the repository.
        Keep the list short (1–3 questions maximum).

        Args:
            questions: Specific, self-contained questions grounded in repo findings.
            reason:    Why the repo alone cannot resolve this ambiguity (required).
        """
        return await run_clarification_round(
            questions=questions,
            reason=reason,
            handler=clarification_handler,
            events=events,
            memory=memory,
            agent=agent,
        )

    return ask_user
