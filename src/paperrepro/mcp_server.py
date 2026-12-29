"""A small MCP server over stdio, exposing the evidence rather than a shell.

The default surface is read-only: it inspects assessments, runs, task state,
evaluation evidence and the shared execution queue. It deliberately does
**not** accept a command string.

Opt-in tools ``start_run`` and ``cancel_run`` mutate the queue. They are
registered only when ``PAPERREPRO_MCP_ALLOW_EXECUTE=1`` is set *before* the
server is constructed, and every call must carry ``confirm: true``. A confirmed
``start_run`` submits a fixed paperrepro CLI argv to :class:`TaskQueue` and
returns immediately with a job id; it never blocks on a subprocess.

The queue root comes from ``PAPERREPRO_QUEUE_DIR`` (default ``runs/.queue``),
so the MCP surface and the web view can observe the same jobs.

Transport: JSON-RPC 2.0, one JSON object per line on stdin/stdout. Diagnostics go
to stderr, never to stdout.
"""

from __future__ import annotations

import importlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

from .execute.queue import TaskQueue
from .version import __version__

__all__ = [
    "MCP_PROTOCOL_VERSION",
    "PaperReproMCP",
    "serve",
    "iter_tasks",
    "read_task",
    "read_events",
    "find_evaluation",
    "find_plan",
    "list_adapter_evidence",
]

MCP_PROTOCOL_VERSION = "2024-11-05"
EXEC_ENV = "PAPERREPRO_MCP_ALLOW_EXECUTE"
QUEUE_ENV = "PAPERREPRO_QUEUE_DIR"
DEFAULT_QUEUE_DIR = "runs/.queue"

_TOOLS: list[dict[str, Any]] = [
    {
        "name": "assess_paper",
        "description": (
            "Statically assess whether a paper's claims are supported by a code release: builds the "
            "claim ledger, runs the deterministic risk rules, and returns the verdict with evidence. "
            "Does not execute any code."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "paper": {"type": "string", "description": "Path or http(s) URL to the paper"},
                "repo": {"type": "string", "description": "Path to a local checkout of the release"},
                "smoke": {
                    "type": "boolean",
                    "description": "Compile-check Python sources (needed for E1 evidence levels)",
                    "default": False,
                },
            },
            "required": ["paper", "repo"],
        },
    },
    {
        "name": "list_runs",
        "description": "List reproduction run directories under a root, with their status.",
        "inputSchema": {
            "type": "object",
            "properties": {"runs_dir": {"type": "string", "description": "Directory containing runs"}},
            "required": ["runs_dir"],
        },
    },
    {
        "name": "get_run",
        "description": "Return one run's status, measured metrics, claim outcomes and recommendation.",
        "inputSchema": {
            "type": "object",
            "properties": {"run_dir": {"type": "string", "description": "A run output directory"}},
            "required": ["run_dir"],
        },
    },
    {
        "name": "get_report",
        "description": "Return the Markdown report of a run, or of an assessment directory.",
        "inputSchema": {
            "type": "object",
            "properties": {"run_dir": {"type": "string", "description": "A run output directory"}},
            "required": ["run_dir"],
        },
    },
    {
        "name": "list_tasks",
        "description": "List orchestrator tasks and their status from a task store (read-only).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks_dir": {"type": "string", "description": "Directory containing task directories"},
                "runs_dir": {"type": "string", "description": "Runs root; its 'tasks' child is used when present"},
                "root": {"type": "string", "description": "TaskStore root; its 'tasks' child is used"},
            },
        },
    },
    {
        "name": "get_task",
        "description": "Return one task's state, metadata and evidence paths (read-only).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "task_id": {"type": "string", "description": "Task directory name"},
                "task_dir": {"type": "string", "description": "Direct task directory (alternative to task_id)"},
                "tasks_dir": {"type": "string", "description": "Directory containing task directories"},
                "runs_dir": {"type": "string", "description": "Runs root; its 'tasks' child is used when present"},
                "root": {"type": "string", "description": "TaskStore root; its 'tasks' child is used"},
            },
        },
    },
    {
        "name": "get_task_events",
        "description": "Return the JSONL event log of a task, newest source order preserved (read-only).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "task_id": {"type": "string", "description": "Task directory name"},
                "task_dir": {"type": "string", "description": "Direct task directory (alternative to task_id)"},
                "tasks_dir": {"type": "string", "description": "Directory containing task directories"},
                "runs_dir": {"type": "string", "description": "Runs root; its 'tasks' child is used when present"},
                "root": {"type": "string", "description": "TaskStore root; its 'tasks' child is used"},
            },
        },
    },
    {
        "name": "get_evaluation",
        "description": "Return evaluation evidence from a task or run directory (read-only).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "task_id": {"type": "string", "description": "Task directory name"},
                "task_dir": {"type": "string", "description": "Direct task directory"},
                "run_dir": {"type": "string", "description": "Run output directory"},
                "evaluation_dir": {"type": "string", "description": "Directory holding evaluation files"},
                "tasks_dir": {"type": "string", "description": "Directory containing task directories"},
                "runs_dir": {"type": "string", "description": "Runs root"},
                "root": {"type": "string", "description": "TaskStore root"},
            },
        },
    },
    {
        "name": "list_adapters",
        "description": "List domain adapters from the in-process registry and/or saved evidence (read-only).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks_dir": {"type": "string", "description": "Directory containing task directories"},
                "runs_dir": {"type": "string", "description": "Runs root"},
                "root": {"type": "string", "description": "TaskStore root"},
                "task_dir": {"type": "string", "description": "A single task directory"},
                "run_dir": {"type": "string", "description": "A single run directory"},
            },
        },
    },
    {
        "name": "get_plan",
        "description": (
            "Return a saved plan or the deterministic description of a reviewed recipe file. "
            "Does not execute any repository command."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "task_id": {"type": "string", "description": "Task directory name"},
                "task_dir": {"type": "string", "description": "Direct task directory"},
                "run_dir": {"type": "string", "description": "Run output directory"},
                "recipe": {"type": "string", "description": "Path to a JSON/YAML recipe to describe"},
                "tasks_dir": {"type": "string", "description": "Directory containing task directories"},
                "runs_dir": {"type": "string", "description": "Runs root"},
                "root": {"type": "string", "description": "TaskStore root"},
            },
        },
    },
]

_START_RUN_TOOL: dict[str, Any] = {
    "name": "start_run",
    "description": (
        "Submit a paper and code release to the shared queue for autonomous reproduction. "
        "Requires PAPERREPRO_MCP_ALLOW_EXECUTE=1 at server start; returns a job id "
        "immediately and never waits for a subprocess. A recipe is optional: when "
        "omitted the worker plans from real evidence. Arbitrary command strings from "
        "the caller are still rejected."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "confirm": {"type": "boolean", "description": "Optional and ignored; execution is gated at server start"},
            "recipe": {"type": "string", "description": "Optional path to an existing JSON/YAML recipe"},
            "paper": {"type": "string", "description": "Existing paper file or http(s) URL"},
            "repo": {"type": "string", "description": "Existing local checkout of the code release"},
            "out_dir": {"type": "string", "description": "Run output directory"},
            "backend": {
                "type": "string",
                "enum": ["local", "conda", "docker"],
                "default": "local",
            },
            "limit_minutes": {"type": "integer", "minimum": 1, "maximum": 1440},
            "gpu": {"type": "boolean", "default": False},
        },
        "required": ["paper", "repo"],
        "additionalProperties": False,
    },
}

_CANCEL_RUN_TOOL: dict[str, Any] = {
    "name": "cancel_run",
    "description": (
        "Opt-in cancellation of a queued reproduction job. Requires "
        "PAPERREPRO_MCP_ALLOW_EXECUTE=1 at server start and confirm=true."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "confirm": {"type": "boolean", "description": "Must be true to authorise cancellation"},
            "job_id": {"type": "string", "description": "Queue job id returned by start_run"},
        },
        "required": ["confirm", "job_id"],
        "additionalProperties": False,
    },
}

_QUEUE_READ_TOOLS: list[dict[str, Any]] = [
    {
        "name": "get_run_status",
        "description": "Return one queued job's state and metadata, optionally with its event log (read-only).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "job_id": {"type": "string", "description": "Queue job id returned by start_run"},
                "include_events": {
                    "type": "boolean",
                    "description": "Include the job's queue events",
                    "default": False,
                },
            },
            "required": ["job_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_run_logs",
        "description": "Return a queued job's captured output tail and event summary (read-only).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "job_id": {"type": "string", "description": "Queue job id returned by start_run"},
                "tail": {
                    "type": "integer",
                    "description": "Number of trailing log lines to return (0 means all)",
                    "minimum": 0,
                    "maximum": 10000,
                    "default": 200,
                },
            },
            "required": ["job_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "list_queue",
        "description": "List all jobs in the shared task queue with their current state (read-only).",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
]

_EXEC_TOOLS: list[dict[str, Any]] = [_START_RUN_TOOL, _CANCEL_RUN_TOOL]

_SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_TASK_FILES = ("task.json", "metadata.json", "state.json")
_EVENT_FILES = ("events.jsonl", "events.log", "events.json")
_PLAN_FILES = ("plan.json", "plan.md", "reproduction_plan.md", "recipe.json", "recipe.yaml")
_EVALUATION_FILES = (
    "evaluation.json",
    "evaluation_report.json",
    "evaluation.md",
    "evaluation/evaluation.json",
    "evaluation/report.json",
    "evaluation/report.md",
    "reports/evaluation.md",
)


class MCPError(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class PaperReproMCP:
    """The protocol surface. Pure functions in, JSON out, so it is testable."""

    def __init__(self, allow_execute: bool | None = None) -> None:
        self.initialized = False
        self.allow_execute = os.environ.get(EXEC_ENV, "") == "1" if allow_execute is None else bool(allow_execute)
        self._queue: TaskQueue | None = None

    def _queue_for_root(self) -> TaskQueue:
        """Lazily bind to the shared queue root so all tools see the same jobs."""
        if self._queue is None:
            root = Path(os.environ.get(QUEUE_ENV) or DEFAULT_QUEUE_DIR).expanduser().resolve()
            self._queue = TaskQueue(root)
        return self._queue

    # -- protocol ---------------------------------------------------------- #
    def handle(self, message: Any) -> dict[str, Any] | None:
        if not isinstance(message, dict):
            return _error(None, -32600, "invalid request: expected JSON object")
        method = message.get("method")
        request_id = message.get("id")

        if not isinstance(method, str) or not method:
            return _error(request_id, -32600, "invalid request: missing method")
        # JSON-RPC notifications carry no id and must not be answered.
        if "id" not in message:
            return None

        try:
            if method == "initialize":
                self.initialized = True
                return _ok(
                    request_id,
                    {
                        "protocolVersion": MCP_PROTOCOL_VERSION,
                        "capabilities": {"tools": {"listChanged": False}},
                        "serverInfo": {"name": "paperrepro", "version": __version__},
                    },
                )
            if method == "ping":
                return _ok(request_id, {})
            if method == "tools/list":
                return _ok(request_id, {"tools": self._tools()})
            if method == "tools/call":
                params = message.get("params")
                if params is None:
                    params = {}
                if not isinstance(params, dict):
                    raise MCPError(-32602, "params must be an object")
                arguments = params.get("arguments")
                if arguments is None:
                    arguments = {}
                if not isinstance(arguments, dict):
                    raise MCPError(-32602, "arguments must be an object")
                return _ok(request_id, self._call(params.get("name"), arguments))
            raise MCPError(-32601, f"method not found: {method}")
        except MCPError as exc:
            return _error(request_id, exc.code, exc.message)
        except Exception as exc:  # noqa: BLE001 - the protocol must not crash
            return _error(request_id, -32603, f"{type(exc).__name__}: {exc}")

    def _tools(self) -> list[dict[str, Any]]:
        return _TOOLS + _QUEUE_READ_TOOLS + (_EXEC_TOOLS if self.allow_execute else [])

    # -- tools ------------------------------------------------------------- #
    def _call(self, name: str | None, args: dict[str, Any]) -> dict[str, Any]:
        handlers: dict[str, Any] = {
            "assess_paper": self._assess,
            "list_runs": self._list_runs,
            "get_run": self._get_run,
            "get_report": self._get_report,
            "list_tasks": self._list_tasks,
            "get_task": self._get_task,
            "get_task_events": self._get_task_events,
            "get_evaluation": self._get_evaluation,
            "list_adapters": self._list_adapters,
            "get_plan": self._get_plan,
            "get_run_status": self._get_run_status,
            "get_run_logs": self._get_run_logs,
            "list_queue": self._list_queue,
            "start_run": self._start_run,
            "cancel_run": self._cancel_run,
        }
        handler = handlers.get(name or "")
        if handler is None:
            raise MCPError(-32602, f"unknown tool: {name}")
        if name in {"start_run", "cancel_run"} and not self.allow_execute:
            raise MCPError(
                -32602,
                f"{name} is disabled; set {EXEC_ENV}=1 before starting the server",
            )
        return handler(args)

    def _assess(self, args: dict[str, Any]) -> dict[str, Any]:
        from .api import assess

        paper = args.get("paper")
        repo = args.get("repo")
        if not paper or not repo:
            raise MCPError(-32602, "both 'paper' and 'repo' are required")
        result = assess(paper, repo, smoke=bool(args.get("smoke")), use_llm=False)
        sc = result.scorecard
        lines = [
            f"verdict: {sc.verdict} ({sc.confidence:.2f} confidence)",
            "claims: " + (", ".join(f"{c.id}={c.level}" for c in sc.claims) or "none"),
            "",
            "findings:",
        ]
        findings = []
        for finding in sc.findings[:8]:
            ref = finding.evidence[0].ref if finding.evidence else ""
            lines.append(f"- {finding.severity} {finding.rule_id} {finding.title} ({ref})")
            findings.append(
                {
                    "severity": finding.severity,
                    "rule_id": finding.rule_id,
                    "title": finding.title,
                    "evidence_ref": ref,
                }
            )
        data = {
            "tool": "assess_paper",
            "verdict": sc.verdict,
            "confidence": sc.confidence,
            "claims": [{"id": c.id, "level": c.level} for c in sc.claims],
            "findings": findings,
        }
        return _text("\n".join(lines), data)

    def _list_runs(self, args: dict[str, Any]) -> dict[str, Any]:
        root = Path(str(args.get("runs_dir") or ".")).expanduser()
        if not root.is_dir():
            raise MCPError(-32602, f"not a directory: {root}")
        runs: list[str] = []
        structured: list[dict[str, Any]] = []
        for candidate in sorted(root.iterdir()):
            payload = candidate / "results.json"
            nested = candidate / "attempt-1" / "run.json"
            if payload.exists():
                try:
                    data = json.loads(payload.read_text(encoding="utf-8"))
                except ValueError:
                    runs.append(f"{candidate.name}: unreadable results.json")
                    structured.append({"name": candidate.name, "status": "unreadable"})
                    continue
                metrics = data.get("run", {}).get("metrics", {})
                runs.append(
                    f"{candidate.name}: {data.get('status', '?')} "
                    f"({data.get('name', '')}) metrics={metrics}"
                )
                structured.append(
                    {
                        "name": candidate.name,
                        "status": data.get("status", "?"),
                        "label": data.get("name", ""),
                        "metrics": metrics,
                    }
                )
            elif nested.exists():
                runs.append(f"{candidate.name}: run.json only (no results.json)")
                structured.append({"name": candidate.name, "status": "run.json only"})
        data = {"tool": "list_runs", "runs_dir": str(root), "runs": structured}
        return _text("\n".join(runs) if runs else f"no runs under {root}", data)

    def _get_run(self, args: dict[str, Any]) -> dict[str, Any]:
        data = _load_results(args)
        run = data.get("run", {})
        recommendation = data.get("recommendation") or {}
        lines = [
            f"status: {data.get('status', '?')} - {data.get('status_reason', '')}",
            f"metrics: {run.get('metrics', {})}",
            f"backend: {run.get('backend', '?')}  duration: {run.get('duration_s', 0):.0f}s",
            f"viability: {data.get('viability', {}).get('score', '?')} ({data.get('viability', {}).get('label', '')})",
            f"recommendation: {recommendation.get('label', 'n/a')}",
        ]
        for outcome in data.get("outcomes", []):
            lines.append(
                f"- {outcome['claim_id']} {outcome['metric']}: paper={outcome['paper_value']} "
                f"measured={outcome['measured']} delta={outcome['delta']} {outcome['status']}"
            )
        structured = {
            "tool": "get_run",
            "status": data.get("status", "?"),
            "status_reason": data.get("status_reason", ""),
            "metrics": run.get("metrics", {}),
            "backend": run.get("backend", "?"),
            "duration_s": run.get("duration_s", 0),
            "viability": data.get("viability", {}),
            "recommendation": recommendation,
            "outcomes": data.get("outcomes", []),
        }
        return _text("\n".join(lines), structured)

    def _get_report(self, args: dict[str, Any]) -> dict[str, Any]:
        run = Path(str(args.get("run_dir") or "")).expanduser()
        for name in ("run_report.md", "report.md"):
            candidate = run / name
            if candidate.exists():
                text = candidate.read_text(encoding="utf-8", errors="replace")
                return _text(
                    text,
                    {"tool": "get_report", "run_dir": str(run), "report": str(candidate), "text": text},
                )
        raise MCPError(-32602, f"no run_report.md or report.md in {run}")

    def _list_tasks(self, args: dict[str, Any]) -> dict[str, Any]:
        base = _default_tasks_dir(args)
        tasks = iter_tasks(base)
        data = {"tool": "list_tasks", "tasks_dir": str(base), "count": len(tasks), "tasks": tasks}
        return _structured(data)

    def _get_task(self, args: dict[str, Any]) -> dict[str, Any]:
        task_dir = _task_dir_from_args(args)
        return _structured({"tool": "get_task", "task": read_task(task_dir)})

    def _get_task_events(self, args: dict[str, Any]) -> dict[str, Any]:
        task_dir = _task_dir_from_args(args)
        events = read_events(task_dir)
        data = {
            "tool": "get_task_events",
            "task_id": task_dir.name,
            "task_dir": str(task_dir),
            "count": len(events),
            "events": events,
        }
        return _structured(data)

    def _get_evaluation(self, args: dict[str, Any]) -> dict[str, Any]:
        directories = _evidence_dirs(args)
        source, payload, paths = find_evaluation(directories)
        data = {
            "tool": "get_evaluation",
            "source": source,
            "evaluation": payload,
            "evidence_paths": paths,
        }
        return _structured(data)

    def _list_adapters(self, args: dict[str, Any]) -> dict[str, Any]:
        directories = _evidence_dirs(args, include_cwd=True)
        adapters = list_adapter_evidence(directories)
        data = {"tool": "list_adapters", "count": len(adapters), "adapters": adapters}
        return _structured(data)

    def _get_plan(self, args: dict[str, Any]) -> dict[str, Any]:
        recipe = args.get("recipe")
        directories = _evidence_dirs(args)
        source, payload, paths = find_plan(directories, recipe=str(recipe) if recipe else None)
        data = {"tool": "get_plan", "source": source, "plan": payload, "evidence_paths": paths}
        return _structured(data)

    def _start_run(self, args: dict[str, Any]) -> dict[str, Any]:
        if not self.allow_execute:
            raise MCPError(
                -32602,
                f"start_run is disabled; set {EXEC_ENV}=1 before starting the server",
            )
        if not isinstance(args, dict):
            raise MCPError(-32602, "arguments must be an object")

        allowed = set(_START_RUN_TOOL["inputSchema"]["properties"])
        forbidden = {"command", "cmd", "shell", "argv", "args", "script"}
        if forbidden.intersection(args):
            raise MCPError(-32602, "start_run rejects arbitrary command strings")
        unknown = sorted(set(args) - allowed)
        if unknown:
            raise MCPError(-32602, f"unexpected start_run arguments: {', '.join(unknown)}")
        if args.get("confirm") is False:
            raise MCPError(-32602, "start_run rejected because confirm=false")
        recipe_value = args.get("recipe")
        paper_value = args.get("paper")
        repo_value = args.get("repo")
        if not all(isinstance(v, str) and v.strip() for v in (paper_value, repo_value)):
            raise MCPError(-32602, "'paper' and 'repo' must be non-empty strings")
        if recipe_value is not None and (
            not isinstance(recipe_value, str) or not recipe_value.strip()
        ):
            raise MCPError(-32602, "'recipe' must be a non-empty string when provided")

        recipe_path = (
            Path(recipe_value).expanduser() if recipe_value else None  # type: ignore[arg-type]
        )
        repo_path = Path(repo_value).expanduser()  # type: ignore[arg-type]
        if recipe_path is not None and not recipe_path.is_file():
            raise MCPError(-32602, f"recipe file not found: {recipe_path}")
        if not repo_path.is_dir():
            raise MCPError(-32602, f"repo directory not found: {repo_path}")
        paper = str(paper_value)
        if not paper.lower().startswith(("http://", "https://")):
            paper_path = Path(paper_value).expanduser()
            if not paper_path.is_file():
                raise MCPError(-32602, f"paper file not found: {paper_path}")

        backend = args.get("backend") or "local"
        if backend not in {"local", "conda", "docker"}:
            raise MCPError(-32602, f"unsupported backend: {backend}")
        limit = args.get("limit_minutes")
        if limit is not None and (isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1440):
            raise MCPError(-32602, "limit_minutes must be an integer between 1 and 1440")
        gpu = args.get("gpu", False)
        if not isinstance(gpu, bool):
            raise MCPError(-32602, "gpu must be a boolean")
        out_dir = args.get("out_dir")
        if out_dir is not None and (not isinstance(out_dir, str) or not out_dir.strip()):
            raise MCPError(-32602, "out_dir must be a non-empty string when provided")

        if recipe_path is not None:
            try:
                from .execute.recipe import load_recipe
                from .plan.infer import describe

                plan_text = describe(load_recipe(recipe_path))
            except Exception as exc:  # noqa: BLE001 - turn parse errors into protocol errors
                raise MCPError(-32602, f"cannot describe recipe {recipe_path}: {exc}") from exc
        else:
            plan_text = "autonomous planning (paper + release); plan will be recorded in the run report"

        queue = self._queue_for_root()
        try:
            job = queue.submit_run(
                paper=paper,
                repo=str(repo_path),
                recipe=str(recipe_path) if recipe_path else None,
                out_dir=out_dir,
                backend=backend,
                limit_minutes=limit,
                gpu=gpu,
            )
        except (ValueError, OSError) as exc:
            raise MCPError(-32602, f"cannot queue run: {exc}") from exc
        # A queued job only runs once a worker exists; start it lazily.
        queue.start()

        payload = {
            "tool": "start_run",
            "autonomous": recipe_path is None,
            "env_flag": EXEC_ENV,
            "job_id": job.id,
            "id": job.id,
            "state": job.state,
            "queued": True,
            "plan": plan_text,
            "queue_root": str(queue.root),
            "out_dir": job.metadata.get("out_dir", ""),
            "argv": job.argv,
            "job": job.to_dict(),
        }
        # Diagnostics belong on stderr; stdout is reserved for JSON-RPC.
        print(f"[start_run] queued job {job.id} at {queue.root}\n{plan_text}", file=sys.stderr, flush=True)
        return _structured(payload)

    def _job_arg(self, args: dict[str, Any], *, tool: str, allowed: set[str]) -> str:
        if not isinstance(args, dict):
            raise MCPError(-32602, "arguments must be an object")
        unknown = sorted(set(args) - allowed)
        if unknown:
            raise MCPError(-32602, f"unexpected {tool} arguments: {', '.join(unknown)}")
        job_id = args.get("job_id")
        if not isinstance(job_id, str) or not job_id.strip():
            raise MCPError(-32602, "'job_id' is required")
        return _safe_id(job_id)

    def _get_job(self, job_id: str) -> tuple[TaskQueue, Any]:
        queue = self._queue_for_root()
        try:
            return queue, queue.get(job_id)
        except KeyError:
            raise MCPError(-32602, f"unknown job: {job_id}") from None
        except (ValueError, OSError) as exc:
            raise MCPError(-32603, f"unreadable job {job_id}: {exc}") from exc

    def _get_run_status(self, args: dict[str, Any]) -> dict[str, Any]:
        job_id = self._job_arg(args, tool="get_run_status", allowed={"job_id", "include_events"})
        include_events = args.get("include_events", False)
        if not isinstance(include_events, bool):
            raise MCPError(-32602, "include_events must be a boolean")
        queue, job = self._get_job(job_id)
        payload = {"tool": "get_run_status", **job.to_dict()}
        if include_events:
            payload["events"] = queue.events(job_id)
        return _structured(payload)

    def _get_run_logs(self, args: dict[str, Any]) -> dict[str, Any]:
        job_id = self._job_arg(args, tool="get_run_logs", allowed={"job_id", "tail"})
        tail = args.get("tail", 200)
        if isinstance(tail, bool) or not isinstance(tail, int) or not 0 <= tail <= 10000:
            raise MCPError(-32602, "tail must be an integer between 0 and 10000")
        queue, job = self._get_job(job_id)
        events = queue.events(job_id)
        payload = {
            "tool": "get_run_logs",
            "job_id": job_id,
            "state": job.state,
            "logs": queue.logs(job_id, tail=tail),
            "events_summary": events[-tail:] if tail else events,
            "event_count": len(events),
        }
        return _structured(payload)

    def _list_queue(self, args: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(args, dict):
            raise MCPError(-32602, "arguments must be an object")
        if args:
            raise MCPError(-32602, f"unexpected list_queue arguments: {', '.join(sorted(args))}")
        queue = self._queue_for_root()
        jobs = [job.to_dict() for job in queue.list()]
        payload = {"tool": "list_queue", "queue_root": str(queue.root), "count": len(jobs), "jobs": jobs}
        return _structured(payload)

    def _cancel_run(self, args: dict[str, Any]) -> dict[str, Any]:
        if not self.allow_execute:
            raise MCPError(
                -32602,
                f"cancel_run is disabled; set {EXEC_ENV}=1 before starting the server",
            )
        if not isinstance(args, dict):
            raise MCPError(-32602, "arguments must be an object")
        forbidden = {"command", "cmd", "shell", "argv", "args", "script"}
        if forbidden.intersection(args):
            raise MCPError(-32602, "cancel_run rejects arbitrary command strings")
        allowed = set(_CANCEL_RUN_TOOL["inputSchema"]["properties"])
        unknown = sorted(set(args) - allowed)
        if unknown:
            raise MCPError(-32602, f"unexpected cancel_run arguments: {', '.join(unknown)}")
        if args.get("confirm") is not True:
            raise MCPError(-32602, "cancel_run requires confirm=true")
        job_id = _safe_id(args.get("job_id"))
        queue = self._queue_for_root()
        try:
            job = queue.cancel(job_id)
        except KeyError:
            raise MCPError(-32602, f"unknown job: {job_id}") from None
        except (ValueError, OSError) as exc:
            raise MCPError(-32603, f"cannot cancel job {job_id}: {exc}") from exc
        payload = {
            "tool": "cancel_run",
            "confirmed": True,
            "env_flag": EXEC_ENV,
            **job.to_dict(),
        }
        return _structured(payload)


# -- evidence helpers (shared with the web view) ----------------------------- #
def _structured(payload: dict[str, Any]) -> dict[str, Any]:
    text = json.dumps(payload, indent=2, ensure_ascii=False, default=str)
    return {"content": [{"type": "text", "text": text}], "structuredContent": payload}


def _safe_id(value: Any) -> str:
    text = str(value or "").strip()
    if not text or text in {".", ".."} or not _SAFE_ID.fullmatch(text):
        raise MCPError(-32602, f"unsafe id: {text!r}")
    return text


def _resolve_under(base: Path, candidate: str, label: str) -> Path:
    root = Path(base).expanduser().resolve()
    target = (root / candidate).resolve()
    try:
        target.relative_to(root)
    except ValueError:
        raise MCPError(-32602, f"{label} escapes {root}: {candidate!r}") from None
    return target


def _default_tasks_dir(args: dict[str, Any]) -> Path:
    if args.get("tasks_dir"):
        base = Path(str(args["tasks_dir"])).expanduser()
    elif args.get("root"):
        base = Path(str(args["root"])).expanduser() / "tasks"
    elif args.get("runs_dir"):
        runs = Path(str(args["runs_dir"])).expanduser()
        base = runs / "tasks" if (runs / "tasks").is_dir() else runs
    else:
        cwd = Path.cwd()
        base = next(
            (p for p in (cwd / "tasks", cwd / "runs" / "tasks", cwd / "runs") if p.is_dir()),
            cwd / "tasks",
        )
    if base.name != "tasks" and (base / "tasks").is_dir():
        base = base / "tasks"
    if not base.is_dir():
        raise MCPError(-32602, f"not a directory: {base}")
    return base.resolve()


def _task_dir_from_args(args: dict[str, Any]) -> Path:
    if args.get("task_dir"):
        task_dir = Path(str(args["task_dir"])).expanduser().resolve()
    else:
        task_id = args.get("task_id") or args.get("id")
        if not task_id:
            raise MCPError(-32602, "'task_id' or 'task_dir' is required")
        task_dir = _resolve_under(_default_tasks_dir(args), _safe_id(task_id), "task_id")
    if not task_dir.is_dir():
        raise MCPError(-32602, f"not a task directory: {task_dir}")
    return task_dir


def _evidence_dirs(args: dict[str, Any], *, include_cwd: bool = False) -> list[Path]:
    directories: list[Path] = []
    task_id = args.get("task_id") or args.get("id")
    if task_id:
        # A named task is the most specific evidence scope, so search it first.
        try:
            directories.append(_task_dir_from_args(args))
        except MCPError:
            pass
    keys = ("evaluation_dir", "task_dir", "run_dir", "tasks_dir", "root", "runs_dir")
    for key in keys:
        value = args.get(key)
        if not value:
            continue
        path = Path(str(value)).expanduser()
        if path.name != "tasks" and (path / "tasks").is_dir() and key in {"root", "runs_dir", "tasks_dir"}:
            path = path / "tasks"
        if path.is_dir():
            directories.append(path.resolve())
    if not directories:
        cwd = Path.cwd()
        for candidate in (cwd / "tasks", cwd / "runs" / "tasks", cwd):
            if candidate.is_dir():
                directories.append(candidate.resolve())
                if not include_cwd:
                    break
    return directories


def _load_json(path: Path, label: str) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise MCPError(-32603, f"unreadable {label}: {exc}") from exc


def _unwrap(payload: Any, key: str) -> Any:
    if isinstance(payload, dict) and isinstance(payload.get(key), (dict, list)):
        return payload[key]
    return payload


def read_task(task_dir: Path) -> dict[str, Any]:
    """Read a task's state from task.json (with legacy fallbacks)."""
    directory = Path(task_dir).resolve()
    data: dict[str, Any] = {}
    for name in _TASK_FILES:
        candidate = directory / name
        if candidate.is_file():
            payload = _load_json(candidate, str(candidate))
            if isinstance(payload, dict):
                data.update(_unwrap(payload, "task"))
            break
    data.setdefault("id", directory.name)
    data.setdefault("status", "UNKNOWN")
    try:
        data["evidence_paths"] = sorted(str(p) for p in directory.iterdir() if p.is_file())
    except OSError:
        data["evidence_paths"] = []
    return data


def iter_tasks(tasks_dir: Path) -> list[dict[str, Any]]:
    """Summarise every task directory under ``tasks_dir``."""
    base = Path(tasks_dir).resolve()
    if not base.is_dir():
        return []
    tasks: list[dict[str, Any]] = []
    for entry in sorted(base.iterdir()):
        if not entry.is_dir() or not any((entry / name).exists() for name in (*_TASK_FILES, "events.jsonl")):
            continue
        task = read_task(entry)
        tasks.append(
            {
                "id": task.get("id", entry.name),
                "status": task.get("status", "UNKNOWN"),
                "paper": task.get("paper", ""),
                "repo": task.get("repo", ""),
                "updated_at": task.get("updated_at", ""),
                "attempts": task.get("attempts", 0),
                "task_dir": str(entry),
            }
        )
    return tasks


def read_events(task_dir: Path) -> list[dict[str, Any]]:
    """Read JSONL events; tolerate blank/corrupt lines and legacy JSON shapes."""
    directory = Path(task_dir).resolve()
    for name in ("events.jsonl", "events.log"):
        candidate = directory / name
        if candidate.is_file():
            events: list[dict[str, Any]] = []
            try:
                lines = candidate.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError as exc:
                raise MCPError(-32603, f"unreadable {candidate}: {exc}") from exc
            for line in lines:
                if not line.strip():
                    continue
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if isinstance(event, dict):
                    events.append(event)
            return events
    candidate = directory / "events.json"
    if candidate.is_file():
        payload = _load_json(candidate, str(candidate))
        raw = _unwrap(payload, "events")
        if isinstance(raw, list):
            return [event for event in raw if isinstance(event, dict)]
    raw = read_task(directory).get("events") or []
    return [event for event in raw if isinstance(event, dict)] if isinstance(raw, list) else []


def find_evaluation(directories: list[Path]) -> tuple[str, Any, list[str]]:
    for directory in directories:
        for name in _EVALUATION_FILES:
            candidate = Path(directory) / name
            if not candidate.is_file():
                continue
            if candidate.suffix.lower() == ".md":
                try:
                    text = candidate.read_text(encoding="utf-8", errors="replace")
                except OSError as exc:
                    raise MCPError(-32603, f"unreadable {candidate}: {exc}") from exc
                return str(candidate), {"format": "markdown", "text": text}, [str(candidate)]
            payload = _unwrap(_load_json(candidate, str(candidate)), "evaluation")
            return str(candidate), payload, [str(candidate)]
    searched = ", ".join(str(d) for d in directories) or "<none>"
    raise MCPError(-32602, f"no evaluation evidence found in {searched}")


def find_plan(directories: list[Path], recipe: str | None = None) -> tuple[str, Any, list[str]]:
    if recipe:
        recipe_path = Path(recipe).expanduser().resolve()
        if not recipe_path.is_file():
            raise MCPError(-32602, f"recipe file not found: {recipe_path}")
        try:
            from .execute.recipe import load_recipe
            from .plan.infer import describe

            loaded = load_recipe(recipe_path)
            payload = {"format": "recipe", "text": describe(loaded), "recipe": loaded.to_dict()}
        except Exception as exc:  # noqa: BLE001 - parse errors are protocol errors
            raise MCPError(-32602, f"cannot describe recipe {recipe_path}: {exc}") from exc
        return str(recipe_path), payload, [str(recipe_path)]

    for directory in directories:
        for name in _PLAN_FILES:
            candidate = Path(directory) / name
            if not candidate.is_file():
                continue
            if candidate.suffix.lower() == ".json":
                payload = _unwrap(_load_json(candidate, str(candidate)), "plan")
                return str(candidate), payload, [str(candidate)]
            try:
                text = candidate.read_text(encoding="utf-8", errors="replace")
            except OSError as exc:
                raise MCPError(-32603, f"unreadable {candidate}: {exc}") from exc
            return str(candidate), {"format": "markdown", "text": text}, [str(candidate)]
        nested = Path(directory) / "plan" / "reproduction_plan.md"
        if nested.is_file():
            return (
                str(nested),
                {"format": "markdown", "text": nested.read_text(encoding="utf-8", errors="replace")},
                [str(nested)],
            )
    searched = ", ".join(str(d) for d in directories) or "<none>"
    raise MCPError(-32602, f"no plan evidence found in {searched}")


def list_adapter_evidence(directories: list[Path]) -> list[dict[str, Any]]:
    """Combine the in-process registry with any saved adapter evidence."""
    adapters: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add(name: Any, source: str, **fields: Any) -> None:
        canonical = str(getattr(name, "name", name) or "").strip()
        if not canonical or canonical in seen:
            return
        seen.add(canonical)
        entry = {"name": canonical, "source": source}
        entry.update({k: v for k, v in fields.items() if v not in (None, "", [])})
        adapters.append(entry)

    try:
        module = importlib.import_module("paperrepro.adapters")
        registry = getattr(module, "list_adapters", None)
        get_adapter = getattr(module, "get_adapter", None)
        if callable(registry):
            for item in registry():
                domain = ""
                if callable(get_adapter):
                    try:
                        instance = get_adapter(item)
                        domain = str(getattr(instance, "domain", "") or "")
                    except Exception:  # noqa: BLE001 - registry is best-effort
                        domain = ""
                add(item, "registry", domain=domain)
    except Exception:  # noqa: BLE001 - no registry means evidence-only mode
        pass

    for directory in directories:
        base = Path(directory)
        for filename in ("adapters.json", "adapters.jsonl"):
            candidate = base / filename
            if not candidate.is_file():
                continue
            if filename.endswith(".jsonl"):
                lines = candidate.read_text(encoding="utf-8", errors="replace").splitlines()
                payloads = []
                for line in lines:
                    if not line.strip():
                        continue
                    try:
                        payloads.append(json.loads(line))
                    except ValueError:
                        continue
            else:
                payload = _load_json(candidate, str(candidate))
                if isinstance(payload, list):
                    payloads = payload
                else:
                    unwrapped = _unwrap(payload, "adapters")
                    payloads = unwrapped if isinstance(unwrapped, list) else [unwrapped]
            for item in payloads:
                if isinstance(item, dict):
                    add(item.get("name") or item.get("id"), str(candidate), domain=item.get("domain", ""))
                else:
                    add(item, str(candidate))
        adapter_dir = base / "adapters"
        if adapter_dir.is_dir():
            for candidate in sorted(adapter_dir.glob("*.json")):
                payload = _load_json(candidate, str(candidate))
                if isinstance(payload, dict):
                    add(payload.get("name") or candidate.stem, str(candidate), domain=payload.get("domain", ""))
        for task in iter_tasks(base / "tasks" if (base / "tasks").is_dir() else base):
            task_dir = Path(task["task_dir"])
            payload = read_task(task_dir)
            for item in payload.get("adapters") or []:
                if isinstance(item, dict):
                    add(item.get("name") or item.get("id"), str(task_dir / "task.json"), domain=item.get("domain", ""))
                else:
                    add(item, str(task_dir / "task.json"))
    return adapters


def _text(text: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
    result: dict[str, Any] = {"content": [{"type": "text", "text": text}]}
    if data is not None:
        result["structuredContent"] = data
    return result


def _ok(request_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _error(request_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def _load_results(args: dict[str, Any]) -> dict[str, Any]:
    run = Path(str(args.get("run_dir") or "")).expanduser()
    for candidate in (run / "results.json", run / "run.json"):
        if candidate.exists():
            try:
                return json.loads(candidate.read_text(encoding="utf-8"))
            except ValueError as exc:
                raise MCPError(-32603, f"unreadable {candidate}: {exc}") from exc
    raise MCPError(-32602, f"no results.json or run.json in {run}")


_MAX_RPC_LINE = 10 * 1024 * 1024


def serve() -> int:
    """Run the stdio loop until stdin closes."""
    server = PaperReproMCP()
    try:
        while True:
            line = sys.stdin.readline(_MAX_RPC_LINE + 1)
            if not line:
                break
            if len(line) > _MAX_RPC_LINE:
                print(json.dumps(_error(None, -32600, "request too large")), flush=True)
                # Drain remainder of oversized line
                while line and not line.endswith("\n"):
                    line = sys.stdin.readline(_MAX_RPC_LINE)
                continue
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except ValueError:
                print(json.dumps(_error(None, -32700, "parse error")), flush=True)
                continue
            response = server.handle(message)
            if response is not None:
                print(json.dumps(response), flush=True)
    finally:
        if server._queue is not None:
            try:
                server._queue.stop(timeout=1.0)
            except Exception:  # noqa: BLE001
                pass
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(serve())
