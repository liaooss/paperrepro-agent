"""Autonomous orchestration loop driven by an injected runner.

The runner is injected (``callable(task, attempt)``) so the orchestrator does
not import experiment code and can be tested without network, Docker or real
experiments. Every decision is persisted as an event by :class:`Workflow`.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Callable

from ..agents import AgentContext, AgentRegistry
from ..agents.base import AgentResult
from .models import Task, TaskStatus, _coerce_status
from .store import TaskStore
from .workflow import Workflow

__all__ = ["Orchestrator"]

Runner = Callable[[Task, int], Any]

# Agents run at evidence boundaries. The runner itself remains the only source
# of execution truth; agents only summarise what is already recorded.
_PHASE_ROLES: dict[str, tuple[str, ...]] = {
    "ANALYZING": ("paper_analysis", "code_analysis", "consistency_audit"),
    "PLANNING": ("experiment_planner",),
    "PREPARING": ("environment",),
    "DIAGNOSING": ("environment",),
    "RETRYING": ("environment",),
    "COMPARING": ("result_analysis", "research_evaluation"),
}

_WARNING_STATUSES = frozenset(
    {"WARNING", "ERROR", "BLOCKED", "NEEDS_INPUT", "MISMATCH", "NOT_ASSESSED"}
)


def _plain(value: Any) -> Any:
    """Make a value safe to persist in an event's JSON data."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Enum):
        return _plain(value.value)
    if isinstance(value, dict):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_plain(item) for item in value]
    to_dict = getattr(value, "to_dict", None)
    if callable(to_dict):
        try:
            return _plain(to_dict())
        except Exception:  # pragma: no cover - evidence formatting must not fail
            pass
    return str(value)


def _state_name(state: Any) -> str:
    """Return a state's serialisable name."""
    return str(getattr(state, "value", state))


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
    if label in {"FAILED", "FAILURE", "ERROR", "NOT_REPRODUCED", "INSUFFICIENT_EVIDENCE"}:
        return TaskStatus.FAILED
    return TaskStatus.COMPLETED


class Orchestrator:
    """Drive tasks through the state machine with bounded retries."""

    def __init__(
        self,
        store: TaskStore,
        runner: Runner | None = None,
        max_retries: int = 1,
        agents: AgentRegistry | None = None,
    ) -> None:
        if max_retries < 0:
            raise ValueError("max_retries must be non-negative")
        self.store = store
        self.runner = runner
        self.max_retries = int(max_retries)
        self.workflow = Workflow()
        self.agents = agents if agents is not None else AgentRegistry()
        self._agent_results: dict[str, dict[str, AgentResult]] = {}
        self._context_overrides: dict[str, dict[str, Any]] = {}
        self._summarised: set[str] = set()

    def run(self, task_id: str) -> Task:
        """Advance a task from its current state to a terminal state."""
        task = self.store.load(task_id)
        max_steps = 8 + 4 * self.max_retries
        for _ in range(max_steps):
            state = _coerce_status(task.status)
            if state in self.workflow.TERMINAL_STATES:
                return task
            self._run_agents_for(task, _state_name(state))
            if state == TaskStatus.PENDING:
                task = self._transition(
                    task, TaskStatus.ANALYZING, self.store, "paper analysis started"
                )
            elif state == TaskStatus.ANALYZING:
                task = self._transition(task, TaskStatus.PLANNING, self.store, "plan started")
            elif state == TaskStatus.PLANNING:
                task = self._transition(
                    task, TaskStatus.PREPARING, self.store, "environment preparation started"
                )
            elif state == TaskStatus.PREPARING:
                task = self._transition(task, TaskStatus.RUNNING, self.store, "runner starting")
            elif state == TaskStatus.DIAGNOSING:
                task = self._transition(
                    task, TaskStatus.RUNNING, self.store, "diagnosis complete; resuming run"
                )
            elif state == TaskStatus.RETRYING:
                task = self._transition(task, TaskStatus.RUNNING, self.store, "retrying run")
            elif state == TaskStatus.RUNNING:
                task = self._execute(task)
            elif state == TaskStatus.COMPARING:
                target = _terminal_status(task.metadata.get("runner_status"))
                task = self._transition(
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
            self._context_overrides[task.id] = {
                "run": {
                    "status": "error",
                    "failure": "ConfigurationError",
                    "failure_detail": "runner is None",
                    "metrics": {},
                },
                "runner_status": "FAILED",
                "failure_kind": "CONFIGURATION",
            }
            self._invoke_agent(task, "execution", self._context(task, "RUNNING"), "RUNNING")
            task = self._transition(
                task,
                TaskStatus.DIAGNOSING,
                self.store,
                "no runner configured",
                error_type="ConfigurationError",
                error="runner is None",
                attempt=attempt,
                level="warning",
            )
            return self._transition(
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
            self._context_overrides[task.id] = {
                "run": {
                    "status": "error",
                    "failure": kind,
                    "failure_detail": error,
                    "metrics": {},
                },
                "runner_status": "FAILED",
                "failure_kind": kind,
            }
            self._invoke_agent(task, "execution", self._context(task, "RUNNING"), "RUNNING")
            task = self._transition(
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
                return self._transition(
                    task,
                    TaskStatus.BLOCKED,
                    self.store,
                    f"external dependency unavailable ({kind})",
                    failure_kind=kind,
                    attempt=attempt,
                    level="warning",
                )
            if task.attempts < self.max_retries:
                return self._transition(
                    task,
                    TaskStatus.RETRYING,
                    self.store,
                    "retry scheduled",
                    attempts=task.attempts + 1,
                    attempt=attempt,
                    level="warning",
                )
            return self._transition(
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
        overrides: dict[str, Any] = {"runner_status": status}
        if hasattr(result, "run") and hasattr(result, "outcomes"):
            overrides["assessment"] = result
            overrides["run"] = result.run
            overrides["claims"] = list(getattr(result, "claims", []) or [])
            overrides["outcomes"] = list(getattr(result, "outcomes", []) or [])
        else:
            overrides["run"] = result
        self._context_overrides[task.id] = overrides
        self._invoke_agent(task, "execution", self._context(task, "RUNNING"), "RUNNING")
        return self._transition(
            task,
            TaskStatus.COMPARING,
            self.store,
            "runner finished",
            result_status=status,
            attempt=attempt,
        )

    # -- deterministic role agents ------------------------------------
    def _transition(
        self,
        task: Task,
        target: TaskStatus | str,
        store: TaskStore,
        message: str = "",
        **data: Any,
    ) -> Task:
        """Persist a transition, summarising roles before any terminal state."""
        if _coerce_status(target) in self.workflow.TERMINAL_STATES:
            self._summarise(task)
        return self.workflow.transition(task, target, store, message, **data)

    def _context(self, task: Task, phase: str, **extra: Any) -> AgentContext:
        """Build an evidence context from durable metadata and this run's data."""
        prior = {key: value for key, value in task.metadata.items() if key != "agents"}
        prior.update(self._context_overrides.get(task.id, {}))
        prior.update(extra)
        prior.setdefault("phase", phase)
        prior.setdefault("task_status", _state_name(task.status))
        prior.setdefault("runner_status", task.metadata.get("runner_status", ""))
        prior["agent_results"] = dict(self._agent_results.get(task.id, {}))
        return AgentContext(
            paper=task.paper,
            repo=task.repo,
            doc=prior.get("doc"),
            scan=prior.get("scan"),
            claims=list(prior.get("claims") or []),
            recipe=prior.get("recipe"),
            run=prior.get("run"),
            outcomes=list(prior.get("outcomes") or []),
            prior=prior,
        )

    def _run_agents_for(self, task: Task, phase: str) -> None:
        """Invoke the agents attached to a state before its transition."""
        for role in _PHASE_ROLES.get(phase, ()):
            self._invoke_agent(task, role, self._context(task, phase), phase)

    def _invoke_agent(self, task: Task, role: str, context: AgentContext, phase: str) -> AgentResult:
        """Run one role without ever letting it break the state machine."""
        try:
            result = self.agents.run_role(role, context)
            if not isinstance(result, AgentResult):
                raise TypeError(f"agent {role} returned {type(result).__name__}, not AgentResult")
        except Exception as exc:  # noqa: BLE001 - agents are advisory only
            error_type = type(exc).__name__
            error = str(exc)
            result = AgentResult(
                role=role,
                status="WARNING",
                summary=f"agent {role} failed: {error_type}: {error}",
                findings=[f"{error_type}: {error}"],
                evidence=[],
                data={"error_type": error_type, "error": error},
            )
            level = "warning"
        else:
            level = (
                "warning"
                if str(result.status).strip().upper() in _WARNING_STATUSES
                else "info"
            )

        self._agent_results.setdefault(task.id, {})[role] = result
        summaries = task.metadata.get("agents")
        if not isinstance(summaries, dict):
            summaries = {}
            task.metadata["agents"] = summaries
        summaries[role] = result.summary
        # A planned recipe is durable output, not just prose: let the runner
        # execute exactly what the planning agent decided.
        if role == "experiment_planner" and isinstance(result.data, dict):
            recipe_data = result.data.get("recipe_dict")
            if isinstance(recipe_data, dict) and recipe_data.get("eval_cmd"):
                task.metadata["planned_recipe"] = recipe_data

        self.store.append_event(
            task.id,
            "AGENT",
            f"{role} agent ({phase}): {result.summary}",
            level=level,
            role=role,
            result=_plain(result.to_dict()),
            phase=phase,
        )
        self.store.save(task)
        return result

    def _summarise(self, task: Task) -> None:
        """Let the orchestrator role summarise all roles just before stopping."""
        if task.id in self._summarised:
            return
        self._summarised.add(task.id)
        self._invoke_agent(task, "orchestrator", self._context(task, "TERMINAL"), "TERMINAL")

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
