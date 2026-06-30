"""TaskManager: the persistent task store.

Exposes the operations from the architecture (createTask, nextTask,
markCompleted, markFailed, retryTask, updateSummary) plus read helpers. The
Execution Planner only ever *creates* tasks; consumption (nextTask/mark*) is
here so the Engineering Manager can drive it later without changes.

Every mutation emits an event so the full decision trail is observable.
"""

from __future__ import annotations

from datetime import datetime, timezone

from events.bus import EventBus
from events.types import EventType
from tasks.models import Task, TaskStatus, TaskType


class TaskManager:
    def __init__(self, *, event_bus: EventBus) -> None:
        self._tasks: dict[str, Task] = {}
        self._order: list[str] = []
        self._events = event_bus

    def create_task(
        self,
        *,
        type: TaskType | str,
        objective: str,
        target: str = "",
        path: str = "",
        requirements: list[str] | None = None,
        suggested_imports: list[str] | None = None,
        depends_on: list[str] | None = None,
        agent: str = "execution_planner",
    ) -> Task:
        task = Task(
            type=TaskType(type) if not isinstance(type, TaskType) else type,
            objective=objective.strip(),
            target=target.strip(),
            path=path.strip(),
            requirements=[r.strip() for r in (requirements or []) if r.strip()],
            suggested_imports=[i.strip() for i in (suggested_imports or []) if i.strip()],
            depends_on=[d.strip() for d in (depends_on or []) if d.strip()],
        )
        self._tasks[task.id] = task
        self._order.append(task.id)
        self._events.emit_event(
            EventType.TASK_CREATED,
            agent=agent,
            message=f"Created {task.type.value} task for {task.reference}",
            task=task.to_dict(),
        )
        return task

    def next_task(self) -> Task | None:
        for task_id in self._order:
            task = self._tasks[task_id]
            if task.status is TaskStatus.PENDING:
                self._transition(task, TaskStatus.IN_PROGRESS, agent="engineering_manager")
                return task
        return None

    def mark_completed(self, task_id: str, *, summary: str = "", artifacts: list[str] | None = None) -> Task:
        task = self._require(task_id)
        if artifacts:
            task.artifacts.extend(artifacts)
        if summary:
            task.execution_summary = summary
        return self._transition(task, TaskStatus.COMPLETED, agent="engineering_manager")

    def mark_failed(self, task_id: str, *, summary: str = "") -> Task:
        task = self._require(task_id)
        if summary:
            task.execution_summary = summary
        return self._transition(task, TaskStatus.FAILED, agent="engineering_manager")

    def retry_task(self, task_id: str) -> Task:
        task = self._require(task_id)
        task.attempts += 1
        return self._transition(task, TaskStatus.PENDING, agent="engineering_manager")

    def update_summary(self, task_id: str, summary: str) -> Task:
        task = self._require(task_id)
        task.execution_summary = summary
        task.updated_at = datetime.now(timezone.utc)
        self._events.emit_event(
            EventType.TASK_UPDATED,
            agent="engineering_manager",
            message=f"Updated summary for task {task_id}",
            task=task.to_dict(),
        )
        return task

    def get_task(self, task_id: str) -> Task | None:
        return self._tasks.get(task_id)

    def all_tasks(self) -> list[Task]:
        return [self._tasks[task_id] for task_id in self._order]

    def pending_tasks(self) -> list[Task]:
        return [task for task in self.all_tasks() if task.status is TaskStatus.PENDING]

    def __len__(self) -> int:
        return len(self._tasks)

    def _require(self, task_id: str) -> Task:
        task = self._tasks.get(task_id)
        if task is None:
            raise KeyError(f"Unknown task id: {task_id}")
        return task

    def _transition(self, task: Task, status: TaskStatus, *, agent: str) -> Task:
        task.status = status
        task.updated_at = datetime.now(timezone.utc)
        self._events.emit_event(
            EventType.TASK_UPDATED,
            agent=agent,
            message=f"Task {task.id} -> {status.value}",
            task=task.to_dict(),
        )
        return task
