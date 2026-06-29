"""Clarification helpers for the Planner agent."""

from __future__ import annotations

from autogen_core.memory import ListMemory, MemoryContent, MemoryMimeType

from clarification.handler import ClarificationHandler
from clarification.models import ClarificationQuestion, ClarificationRequest
from events.bus import EventBus
from events.types import EventType


async def run_clarification_round(
    *,
    questions: list[str],
    reason: str,
    handler: ClarificationHandler,
    events: EventBus,
    memory: ListMemory,
    agent: str = "planner",
) -> str:
    request = ClarificationRequest(
        reason=reason,
        questions=[
            ClarificationQuestion(id=f"q{i + 1}", question=q)
            for i, q in enumerate(questions)
            if q.strip()
        ],
    )
    if request.is_empty:
        return "No valid questions were provided."

    events.emit_event(
        EventType.PLANNER_CLARIFICATION_REQUESTED,
        agent=agent,
        message=f"Requesting {len(request.questions)} clarification(s)",
        reason=reason,
        questions=[q.model_dump() for q in request.questions],
    )
    response = await handler.request(request)
    events.emit_event(
        EventType.PLANNER_CLARIFICATION_ANSWERED,
        agent=agent,
        message="Received clarification answers",
        answers=response.answers,
    )

    lines: list[str] = []
    for question in request.questions:
        answer = response.answers.get(question.id, "(no answer)")
        lines.append(f"Q: {question.question}\nA: {answer}")
        await memory.add(
            MemoryContent(
                content=f"Clarification — Q: {question.question} A: {answer}",
                mime_type=MemoryMimeType.TEXT,
            )
        )
    return "\n\n".join(lines)
