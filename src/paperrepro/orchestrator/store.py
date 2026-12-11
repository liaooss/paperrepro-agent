"""Durable, atomic task storage.

Layout::

    root/tasks/<task-id>/task.json
    root/tasks/<task-id>/events.jsonl

Every write goes through a temporary file followed by ``os.replace`` so a crash
never leaves a half-written task or event behind. Task ids are used as directory
names and are validated before touching the filesystem.
"""

from __future__ import annotations

import json
import os
import tempfile
import uuid
from pathlib import Path
from typing import Any

from .models import Event, Task, TaskStatus, _utc_now

__all__ = ["TaskStore"]


def _atomic_write_text(path: Path, text: str) -> None:
    """Write *text* to *path* atomically (same directory => atomic replace)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    _atomic_write_text(path, json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


class TaskStore:
    """File-backed store for tasks and their event history."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root).expanduser().resolve()

    # -- paths ---------------------------------------------------------
    def _task_dir(self, task_id: str) -> Path:
        """Resolve a task directory, rejecting ids that escape ``root``."""
        if (
            not isinstance(task_id, str)
            or not task_id
            or task_id in {".", ".."}
            or "/" in task_id
            or "\\" in task_id
            or Path(task_id).name != task_id
        ):
            raise ValueError(f"unsafe task id: {task_id!r}")
        base = (self.root / "tasks").resolve()
        path = (base / task_id).resolve()
        if path.parent != base:
            raise ValueError(f"task id escapes store root: {task_id!r}")
        return path

    def _task_path(self, task_id: str) -> Path:
        return self._task_dir(task_id) / "task.json"

    def _events_path(self, task_id: str) -> Path:
        return self._task_dir(task_id) / "events.jsonl"

    # -- tasks ---------------------------------------------------------
    def create(
        self,
        paper: str,
        repo: str,
        out_dir: str,
        metadata: dict[str, Any] | None = None,
    ) -> Task:
        """Create a new task with a fresh unique id and a creation event."""
        for _ in range(100):
            task_id = uuid.uuid4().hex[:12]
            if not self._task_dir(task_id).exists():
                break
        else:  # pragma: no cover - astronomically unlikely
            raise RuntimeError("could not allocate a unique task id")
        now = _utc_now()
        task = Task(
            id=task_id,
            paper=str(paper),
            repo=str(repo),
            out_dir=str(out_dir),
            status=TaskStatus.PENDING,
            attempts=0,
            created_at=now,
            updated_at=now,
            metadata=dict(metadata or {}),
        )
        self.save(task)
        self.append_event(
            task.id,
            TaskStatus.PENDING.value,
            "task created",
            paper=task.paper,
            repo=task.repo,
            out_dir=task.out_dir,
        )
        return task

    def save(self, task: Task) -> None:
        """Persist a task snapshot atomically."""
        if not isinstance(task, Task):
            raise TypeError("task must be a Task instance")
        if not task.id:
            raise ValueError("task id must not be empty")
        _write_json(self._task_path(task.id), task.to_dict())

    def load(self, task_id: str) -> Task:
        """Load a task by id; raises ``FileNotFoundError`` when absent."""
        path = self._task_path(task_id)
        if not path.is_file():
            raise FileNotFoundError(f"task not found: {task_id}")
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise ValueError(f"invalid task file: {path}") from exc
        task = Task.from_dict(payload)
        if task.id != task_id:
            raise ValueError(f"task id mismatch in {path}")
        return task

    def list(self) -> list[Task]:
        """List all stored tasks in deterministic (created_at, id) order."""
        base = self.root / "tasks"
        if not base.is_dir():
            return []
        tasks = [self.load(path.name) for path in base.iterdir() if path.is_dir()]
        tasks.sort(key=lambda item: (item.created_at, item.id))
        return tasks

    # -- events --------------------------------------------------------
    def append_event(
        self,
        task_id: str,
        state: str,
        message: str,
        level: str = "info",
        **data: Any,
    ) -> Event:
        """Append an evidence event, rewriting the JSONL file atomically."""
        event = Event(
            ts=_utc_now(),
            task_id=task_id,
            state=str(state),
            message=str(message),
            level=str(level),
            data=dict(data),
        )
        path = self._events_path(task_id)
        lines: list[str] = []
        if path.is_file():
            lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        lines.append(json.dumps(event.to_dict(), ensure_ascii=False, sort_keys=True))
        _atomic_write_text(path, "\n".join(lines) + "\n")
        return event

    def events(self, task_id: str) -> list[Event]:
        """Return all events for a task in write order (empty if none)."""
        path = self._events_path(task_id)
        if not path.is_file():
            return []
        result: list[Event] = []
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if not line.strip():
                continue
            try:
                payload = json.loads(line)
            except ValueError as exc:
                raise ValueError(f"invalid event at {path}:{lineno}") from exc
            result.append(Event.from_dict(payload))
        return result
