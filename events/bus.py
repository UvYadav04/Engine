"""A tiny synchronous event bus with in-memory history.

Subscribers (loggers, the test runner, or eventually a server-side streamer)
register callbacks. The bus keeps an ordered history so a completed run can be
inspected or replayed.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from events.types import Event, EventType

logger = logging.getLogger("engine.events")

Subscriber = Callable[[Event], None]


class EventBus:
    def __init__(self) -> None:
        self._subscribers: list[Subscriber] = []
        self._history: list[Event] = []

    def subscribe(self, subscriber: Subscriber) -> None:
        self._subscribers.append(subscriber)

    @property
    def history(self) -> list[Event]:
        return list(self._history)

    def emit(self, event: Event) -> Event:
        self._history.append(event)
        # logger.info("[%s] %s :: %s", event.agent, event.type.value, event.message)
        for subscriber in self._subscribers:
            try:
                subscriber(event)
            except Exception:  # subscribers must never break the run
                logger.exception("Event subscriber failed for %s", event.type.value)
        return event

    def emit_event(
        self,
        event_type: EventType,
        *,
        agent: str,
        message: str,
        **payload: Any,
    ) -> Event:
        return self.emit(Event(type=event_type, agent=agent, message=message, payload=payload))
