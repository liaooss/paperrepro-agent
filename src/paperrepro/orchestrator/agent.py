"""Autonomous orchestration loop driven by an injected runner.

The runner is injected (``callable(task, attempt)``) so the orchestrator does
not import experiment code and can be tested without network, Docker or real
experiments. Every decision is persisted as an event by :class:`Workflow`.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Callable

from .models import Task, TaskStatus, _coerce_status
from .store import TaskStore
from .workflow import Workflow

__all__ = ["Orchestrator"]

Runner = Callable[[Task, int], Any]


def _result_status(result: Any) -> str:
    """Extract a normalised status label from an arbitrary runner result."""
    if isinstance(result, dict):
        raw = result.get("status")
    else:
        raw = getattr(result, "status", None)
    if isinstance(raw, Enum):
        raw = raw.value
    return str(raw or TaskStatus.COMPLETED.value).strip().upper()


def _terminal_status(raw: Any) -> TaskStatus:
    """Map a runner status label to a terminal task state."""
    if isinstance(raw, TaskStatus) and raw in Workflow.TERMINAL_STATES:
        return raw
    label = _result_status({"status": raw}) if raw is not None else TaskStatus.COMPLETED.value
    if label in {"PARTIAL", "PARTIALLY_REPRODUCED"}:
        return TaskStatus.PARTIAL
    if label == "BLOCKED":
        return TaskStatus.BLOCKED
    if label in {"FAILED", "FAILURE", "ERROR", "NOT_REPRODUCED"}:
        return TaskStatus.FAILED
    return TaskStatus.COMPLETED


class Orchestrator:
    """Drive tasks through the state machine with bounded retries."""

    def __init__(self, store: TaskStore, runner: Runner | None = None, max_retries: int = 1) -> None:
        if max_retries < 0:
            raise ValueError("max_retries must be non-negative")
        self.store = store
        self.runner = runner
        self.max_retries = int(max_retries)
        self.workflow = Workflow()

    def run(self, task_id: str) -> Task:
        """Advance a task from its current state to a terminal state."""
        task = self.store.load(task_id)
        max_steps = 8 + 4 * self.max_retries
        for _ in range(max_steps):
            state = _coerce_status(task.status)
            if state in self.workflow.TERMINAL_STATES:
                return task
            if state == TaskStatus.PENDING:
                task = self.workflow.transition(
                    task, TaskStatus.ANALYZING, self.store, "paper analysis started"
                )
            elif state == TaskStatus.ANALYZING:
                task = self.workflow.transition(task, TaskStatus.PLANNING, self.store, "plan started")
            elif state == TaskStatus.PLANNING:
                task = self.workflow.transition(
                    task, TaskStatus.PREPARING, self.store, "environment preparation started"
                )
            elif state == TaskStatus.PREPARING:
                task = self.workflow.transition(task, TaskStatus.RUNNING, self.store, "runner starting")
            elif state == TaskStatus.DIAGNOSING:
                task = self.workflow.transition(
                    task, TaskStatus.RUNNING, self.store, "diagnosis complete; resuming run"
                )
            elif state == TaskStatus.RETRYING:
                task = self.workflow.transition(task, TaskStatus.RUNNING, self.store, "retrying run")
            elif state == TaskStatus.RUNNING:
                task = self._execute(task)
            elif state == TaskStatus.COMPARING:
                target = _terminal_status(task.metadata.get("runner_status"))
                task = self.workflow.transition(
                    task, target, self.store, f"comparison finished: {target.value}"
                )
            else:  # pragma: no cover - all enum members handled above
                raise ValueError(f"unhandled task state: {state.value}")
        raise RuntimeError(f"orchestration did not converge for task {task_id}")

    def _execute(self, task: Task) -> Task:
        """Invoke the runner once and route success/failure through the machine."""
        attempt = task.attempts + 1
        self.store.append_event(task.id, TaskStatus.RUNNING.value, "runner invoked", attempt=attempt)
        if self.runner is None:
            task = self.workflow.transition(
                task,
                TaskStatus.DIAGNOSING,
                self.store,
                "no runner configured",
                error_type="ConfigurationError",
                error="runner is None",
                attempt=attempt,
                level="warning",
            )
            return self.workflow.transition(
                task, TaskStatus.FAILED, self.store, "runner unavailable", level="error"
            )

        try:
            result = self.runner(task, attempt)
        except Exception as exc:
            error_type = type(exc).__name__
            error = str(exc)
            try:
                from ..diagnosis import classify

                diagnosis = classify(f"{error_type}: {error}")
                kind = diagnosis.kind
                strategy = diagnosis.suggested_strategy
                evidence = diagnosis.evidence
            except Exception:  # noqa: BLE001 - diagnosis must never mask the original failure
                kind, strategy, evidence = error_type, "", ""
            task = self.workflow.transition(
                task,
                TaskStatus.DIAGNOSING,
                self.store,
                f"runner failed: {kind}: {error}",
                error_type=error_type,
                failure_kind=kind,
                suggested_strategy=strategy,
                evidence=evidence,
                error=error,
                attempt=attempt,
                level="warning",
            )
            if kind in {"MISSING_WEIGHTS", "DATA_UNAVAILABLE", "BACKEND_UNAVAILABLE"}:
                return self.workflow.transition(
                    task,
                    TaskStatus.BLOCKED,
                    self.store,
                    f"external dependency unavailable ({kind})",
                    failure_kind=kind,
                    attempt=attempt,
                    level="warning",
                )
            if task.attempts < self.max_retries:
                return self.workflow.transition(
                    task,
                    TaskStatus.RETRYING,
                    self.store,
                    "retry scheduled",
                    attempts=task.attempts + 1,
                    attempt=attempt,
                    level="warning",
                )
            return self.workflow.transition(
                task,
                TaskStatus.FAILED,
                self.store,
                "retry budget exhausted",
                error_type=error_type,
                attempt=attempt,
                level="error",
            )

        status = _result_status(result)
        # Only the status label and result type are persisted: enough evidence
        # to resume a COMPARING task without re-running the experiment.
        task.metadata["runner_status"] = status
        task.metadata["runner_type"] = type(result).__name__
        return self.workflow.transition(
            task,
            TaskStatus.COMPARING,
            self.store,
            "runner finished",
            result_status=status,
            attempt=attempt,
        )

    def pause(self, task_id: str, message: str = "") -> Task:
        """Record a pause event without changing the task's state.

        ``PAUSED`` is an event state, not a TaskStatus member, so a paused task
        simply resumes from exactly where it stopped when :meth:`resume` runs.
        """
        task = self.store.load(task_id)
        self.store.append_event(
            task.id, "PAUSED", message or "task paused", status=task.status.value
        )
        return task

    def resume(self, task_id: str) -> Task:
        """Log a resume event and continue from the task's current state."""
        task = self.store.load(task_id)
        self.store.append_event(
            task.id, "RESUMED", "task resumed", status=task.status.value
        )
        return self.run(task_id)
