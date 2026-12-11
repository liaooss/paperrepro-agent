"""The legal task state machine.

All state changes go through :meth:`Workflow.transition`, which validates the
edge, refreshes timestamps, persists the task and records an event in one place.
That keeps the on-disk history consistent with the current state.
"""

from __future__ import annotations

from typing import Any

from .models import Task, TaskStatus, _coerce_status, _utc_now
from .store import TaskStore

__all__ = ["Workflow"]


class Workflow:
    """Explicit transitions plus a single audited state-change entry point."""

    TRANSITIONS: dict[TaskStatus, frozenset[TaskStatus]] = {
        TaskStatus.PENDING: frozenset({TaskStatus.ANALYZING, TaskStatus.BLOCKED, TaskStatus.FAILED}),
        TaskStatus.ANALYZING: frozenset({TaskStatus.PLANNING, TaskStatus.BLOCKED, TaskStatus.FAILED}),
        TaskStatus.PLANNING: frozenset({TaskStatus.PREPARING, TaskStatus.BLOCKED, TaskStatus.FAILED}),
        TaskStatus.PREPARING: frozenset({TaskStatus.RUNNING, TaskStatus.BLOCKED, TaskStatus.FAILED}),
        TaskStatus.RUNNING: frozenset(
            {TaskStatus.COMPARING, TaskStatus.DIAGNOSING, TaskStatus.BLOCKED, TaskStatus.FAILED}
        ),
        TaskStatus.DIAGNOSING: frozenset(
            {TaskStatus.RETRYING, TaskStatus.RUNNING, TaskStatus.BLOCKED, TaskStatus.FAILED}
        ),
        TaskStatus.RETRYING: frozenset({TaskStatus.RUNNING, TaskStatus.BLOCKED, TaskStatus.FAILED}),
        TaskStatus.COMPARING: frozenset(
            {TaskStatus.COMPLETED, TaskStatus.PARTIAL, TaskStatus.BLOCKED, TaskStatus.FAILED}
        ),
        TaskStatus.COMPLETED: frozenset(),
        TaskStatus.PARTIAL: frozenset(),
        TaskStatus.BLOCKED: frozenset(),
        TaskStatus.FAILED: frozenset(),
    }

    TERMINAL_STATES = frozenset(
        {TaskStatus.COMPLETED, TaskStatus.PARTIAL, TaskStatus.BLOCKED, TaskStatus.FAILED}
    )

    def transition(
        self,
        task: Task,
        target: TaskStatus | str,
        store: TaskStore,
        message: str = "",
        **data: Any,
    ) -> Task:
        """Move *task* to *target* or raise ``ValueError`` for an illegal edge.

        ``data`` is attached to the event as evidence. Passing ``attempts``
        updates the task's counter in the same atomic write; passing ``level``
        overrides the event level.
        """
        source = _coerce_status(task.status)
        destination = _coerce_status(target)
        allowed = self.TRANSITIONS.get(source, frozenset())
        if destination not in allowed:
            raise ValueError(f"illegal transition: {source.value} -> {destination.value}")

        event_data = dict(data)
        level = str(event_data.pop("level", "info"))
        for reserved in ("task_id", "state", "message"):
            event_data.pop(reserved, None)
        if "attempts" in event_data:
            attempts = int(event_data["attempts"])
            if attempts < 0:
                raise ValueError("attempts must be non-negative")
            task.attempts = attempts

        task.status = destination
        task.updated_at = _utc_now()
        store.save(task)
        store.append_event(
            task.id,
            destination.value,
            message or f"{source.value} -> {destination.value}",
            level=level,
            **event_data,
        )
        return task

    def is_terminal(self, task: Task) -> bool:
        """Return whether no further transition is legal from this task."""
        return _coerce_status(task.status) in self.TERMINAL_STATES
