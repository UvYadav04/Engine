"""Pluggable clarification handlers.

The Planner asks for clarification through a handler abstraction so the policy
for *how* questions get answered is decoupled from the engine:

* :class:`AutoClarificationHandler` — non-interactive default (tests, CI, and
  "best judgement" autonomous runs).
* :class:`CLIClarificationHandler` — prompts on the terminal.
* :class:`CallbackClarificationHandler` — delegates to an async callback, which
  is how the server will plug in a real human-in-the-loop round trip.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable

from clarification.models import ClarificationRequest, ClarificationResponse


class ClarificationHandler(ABC):
    @abstractmethod
    async def request(self, request: ClarificationRequest) -> ClarificationResponse:
        """Resolve a clarification request into concrete answers via terminal input."""
        import asyncio

        if request.reason:
            print(f"\n[Planner needs clarification] {request.reason}")

        answers: dict[str, str] = {}
        for question in request.questions:
            prompt = f"  {question.question}"
            if question.options:
                prompt += f" (options: {', '.join(question.options)})"
            prompt += "\n  > "
            answer = await asyncio.to_thread(input, prompt)
            answers[question.id] = answer.strip()
        return ClarificationResponse(answers=answers)
   


class AutoClarificationHandler(ClarificationHandler):
    """Answers every question with a fixed default and no interaction."""

    def __init__(self, default_answer: str ="""
    Clarification unavailable.

    Assume:
    - preserve behavior 
    - continue planning

    No further clarification should be requested.
""") -> None:
        self._default_answer = default_answer

    async def request(self, request: ClarificationRequest) -> ClarificationResponse:
        answers = {question.id: self._default_answer for question in request.questions}
        return ClarificationResponse(answers=answers)


class CLIClarificationHandler(ClarificationHandler):
    """Prompts the user on stdin. Useful for local end-to-end testing."""

    async def request(self, request: ClarificationRequest) -> ClarificationResponse:
        import asyncio

        if request.reason:
            print(f"\n[Planner needs clarification] {request.reason}")

        answers: dict[str, str] = {}
        for question in request.questions:
            prompt = f"  {question.question}"
            if question.options:
                prompt += f" (options: {', '.join(question.options)})"
            prompt += "\n  > "
            answer = await asyncio.to_thread(input, prompt)
            answers[question.id] = answer.strip()
        return ClarificationResponse(answers=answers)


class CallbackClarificationHandler(ClarificationHandler):
    """Delegates to an async callback — the future server integration point."""

    def __init__(
        self,
        callback: Callable[[ClarificationRequest], Awaitable[ClarificationResponse]],
    ) -> None:
        self._callback = callback

    async def request(self, request: ClarificationRequest) -> ClarificationResponse:
        return await self._callback(request)
