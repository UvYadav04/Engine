"""Clarification message contracts.

These are intentionally plain pydantic models so they can be serialised
straight onto an HTTP boundary later: the server will receive a
``ClarificationRequest``, surface it to the user, and post back a
``ClarificationResponse`` without the engine caring how that happened.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class ClarificationQuestion(BaseModel):
    id: str
    question: str
    options: list[str] = Field(default_factory=list)


class ClarificationRequest(BaseModel):
    reason: str = ""
    questions: list[ClarificationQuestion] = Field(default_factory=list)

    @property
    def is_empty(self) -> bool:
        return not self.questions


class ClarificationResponse(BaseModel):
    answers: dict[str, str] = Field(default_factory=dict)

    def formatted(self) -> str:
        if not self.answers:
            return "(no answers provided)"
        return "\n".join(f"- {qid}: {answer}" for qid, answer in self.answers.items())
