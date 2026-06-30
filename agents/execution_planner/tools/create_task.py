"""Task creation tool for the Execution Planner."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tasks.manager import TaskManager
from tasks.models import TaskType


def build_create_task_tool(
    *,
    tasks: TaskManager,
    agent_name: str,
) -> Callable[..., Any]:
    """Build the AutoGen-compatible create_task tool."""

    async def create_task(
        type: str,
        objective: str,
        requirements: list[str],
        target: str = "",
        path: str = "",
        suggested_imports: list[str] | None = None,
        depends_on: list[str] | None = None,
    ) -> str:
        """Record a single required repository change as a deterministic engineering task.

        Call once per required change. Each task must target exactly one symbol
        or file and carry everything a downstream engineer would need to execute
        it without re-reading the repo.

        type — one of:
          UPDATE_SYMBOL  Edit an existing symbol. Set target="path/to/file.ts::symbol_name".
          CREATE_FILE    Create a new file. Set path="path/to/new/file.ts".
          DELETE_SYMBOL  Remove a symbol. Set target="path/to/file.ts::symbol_name".
          DELETE_FILE    Delete a file. Set path="path/to/file.ts".
          RUN_COMMAND    Run a shell command. Put the exact command in objective.

        objective — specific to THIS task, not the global user goal. Bad:
          "add S3 support" for every task. Good: "Add S3Client initialisation
          and bucket config to src/services/storage.ts::initStorage".

        requirements — concrete, verifiable conditions the edit must satisfy.
          Must not be empty. Include: behavioural contract, error handling,
          compatibility constraints. Vague requirements produce wrong code.

        target — required for UPDATE_SYMBOL / DELETE_SYMBOL.
          Format: "path/to/file.ts::symbol_name". Use the exact symbol_id from
          a search_codebase or get_symbol result; do not construct from memory.

        path — required for CREATE_FILE / DELETE_FILE.

        suggested_imports — module specifiers the edit is likely to need.

        depends_on — IDs of tasks that must complete before this one.
          Use to express CREATE-before-MODIFY ordering. Example: if task
          "abc123" creates the S3 service, the wire-up task should set
          depends_on=["abc123"]. The IDs are returned by earlier create_task
          calls in the current session.

        Args:
            type:              Task type (see above).
            objective:         Specific, actionable goal for this task only.
            requirements:      Non-empty list of concrete conditions to satisfy.
            target:            Symbol reference for UPDATE/DELETE_SYMBOL tasks.
            path:              File path for CREATE/DELETE_FILE tasks.
            suggested_imports: Module specifiers likely needed by the edit.
            depends_on:        Task IDs that must finish before this task runs.
        """
        try:
            task_type = TaskType(type.strip().upper())
        except ValueError:
            valid = ", ".join(t.value for t in TaskType)
            return f"Invalid task type '{type}'. Valid types: {valid}."

        task = tasks.create_task(
            type=task_type,
            objective=objective,
            target=target,
            path=path,
            requirements=requirements,
            suggested_imports=suggested_imports,
            depends_on=depends_on,
            agent=agent_name,
        )
        return f"Created task {task.id} [{task.type.value}] for {task.reference}."

    return create_task
