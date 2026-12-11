"""Persistent data models for autonomous orchestration.

A task is the unit of work; an event is an immutable evidence record of what
happened to that task. Both serialise to plain JSON so the on-disk state can be
inspected without importing this package.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any

__all__ = ["TaskStatus", "Task", "Event"]


class TaskStatus(str, Enum):
    """The complete set of states a reproduction task may occupy."""

    PENDING = "PENDING"
    ANALYZING = "ANALYZING"
    PLANNING = "PLANNING"
    PREPARING = "PREPARING"
    RUNNING = "RUNNING"
    DIAGNOSING = "DIAGNOSING"
    RETRYING = "RETRYING"
    COMPARING = "COMPARING"
    COMPLETED = "COMPLETED"
    PARTIAL = "PARTIAL"
    BLOCKED = "BLOCKED"
    FAILED = "FAILED"


def _utc_now() -> str:
    """Return a timezone-aware ISO-8601 timestamp (evidence-friendly)."""
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _coerce_status(value: Any) -> TaskStatus:
    """Accept a TaskStatus or a case-insensitive state name."""
    if isinstance(value, TaskStatus):
        return value
    name = str(value or TaskStatus.PENDING.value).strip().upper()
    try:
        return TaskStatus[name]
    except KeyError:
        raise ValueError(f"unknown task status: {value!r}") from None


@dataclass
class Task:
    """A single reproduction job and its durable bookkeeping."""

    id: str
    paper: str
    repo: str
    out_dir: str
    status: TaskStatus = TaskStatus.PENDING
    attempts: int = 0
    created_at: str = field(default_factory=_utc_now)
    updated_at: str = field(default_factory=_utc_now)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable snapshot."""
        return {
            "id": self.id,
            "paper": self.paper,
            "repo": self.repo,
            "out_dir": self.out_dir,
            "status": _coerce_status(self.status).value,
            "attempts": int(self.attempts),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "metadata": dict(self.metadata or {}),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Task":
        """Restore a task from :meth:`to_dict` output."""
        if not isinstance(data, dict):
            raise ValueError("task must be a JSON object")
        metadata = data.get("metadata") or {}
        if not isinstance(metadata, dict):
            raise ValueError("task metadata must be a JSON object")
        return cls(
            id=str(data.get("id") or ""),
            paper=str(data.get("paper") or ""),
            repo=str(data.get("repo") or ""),
            out_dir=str(data.get("out_dir") or ""),
            status=_coerce_status(data.get("status")),
            attempts=int(data.get("attempts") or 0),
            created_at=str(data.get("created_at") or _utc_now()),
            updated_at=str(data.get("updated_at") or _utc_now()),
            metadata=dict(metadata),
        )


@dataclass
class Event:
    """One append-only evidence line in a task's history."""

    ts: str
    task_id: str
    state: str
    message: str
    level: str = "info"
    data: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable snapshot."""
        return {
            "ts": self.ts,
            "task_id": self.task_id,
            "state": self.state,
            "message": self.message,
            "level": self.level,
            "data": dict(self.data or {}),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Event":
        """Restore an event from :meth:`to_dict` output."""
        if not isinstance(data, dict):
            raise ValueError("event must be a JSON object")
        payload = data.get("data") or {}
        if not isinstance(payload, dict):
            raise ValueError("event data must be a JSON object")
        return cls(
            ts=str(data.get("ts") or ""),
            task_id=str(data.get("task_id") or ""),
            state=str(data.get("state") or ""),
            message=str(data.get("message") or ""),
            level=str(data.get("level") or "info"),
            data=dict(payload),
        )
