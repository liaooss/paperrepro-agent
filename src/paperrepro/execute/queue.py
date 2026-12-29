"""A small durable task queue shared by MCP and the web view.

Jobs are fixed argument vectors, never shell strings. A worker claims a queued
job with an exclusive file, runs it as a subprocess, streams its output into a
log file, and records every state change as an event. Multiple processes may
run workers against the same directory; the claim file prevents double runs.
"""

from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

__all__ = ["QueueJob", "TaskQueue", "TERMINAL_STATES"]

TERMINAL_STATES = {"succeeded", "failed", "cancelled"}
_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,40}$")
_PACKAGE_SRC = Path(__file__).resolve().parents[2]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    token = f"{os.getpid()}.{threading.get_ident()}.{uuid.uuid4().hex[:6]}"
    tmp = path.with_name(f"{path.name}.{token}.tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        last_exc: OSError | None = None
        for attempt in range(5):
            try:
                os.replace(tmp, path)
                return
            except PermissionError as exc:
                last_exc = exc
                if attempt < 4:
                    time.sleep(0.01 * (attempt + 1))
        if last_exc is not None:
            raise last_exc
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def _kill_process_tree(pid: int) -> None:
    """Terminate a spawned job and its child processes."""
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            capture_output=True,
            text=True,
            errors="replace",
        )
        return
    try:
        os.killpg(pid, signal.SIGTERM)
    except OSError:
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass


def _append_jsonl(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False, default=str) + "\n")


@dataclass
class QueueJob:
    id: str
    kind: str
    argv: list[str]
    state: str = "queued"
    created_at: str = field(default_factory=_now)
    updated_at: str = field(default_factory=_now)
    metadata: dict[str, Any] = field(default_factory=dict)
    owner: str = ""
    pid: int | None = None
    returncode: int | None = None
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "argv": list(self.argv),
            "state": self.state,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "metadata": dict(self.metadata),
            "owner": self.owner,
            "pid": self.pid,
            "returncode": self.returncode,
            "error": self.error,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "QueueJob":
        return cls(
            id=str(data["id"]),
            kind=str(data.get("kind") or "run"),
            argv=[str(item) for item in data.get("argv") or []],
            state=str(data.get("state") or "queued"),
            created_at=str(data.get("created_at") or _now()),
            updated_at=str(data.get("updated_at") or _now()),
            metadata=dict(data.get("metadata") or {}),
            owner=str(data.get("owner") or ""),
            pid=data.get("pid"),
            returncode=data.get("returncode"),
            error=str(data.get("error") or ""),
        )


class TaskQueue:
    """Persist, claim and execute jobs under ``root/jobs``."""

    def __init__(self, root: str | Path, poll_interval: float = 0.2, autostart: bool = False) -> None:
        self.root = Path(root).expanduser().resolve()
        self.jobs_dir = self.root / "jobs"
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        self.poll_interval = max(0.05, float(poll_interval))
        self._cv = threading.Condition()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._owner = f"{os.getpid()}-{threading.get_ident()}"
        if autostart:
            self.start()

    # -- public API ------------------------------------------------------ #
    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="paperrepro-queue", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 2.0) -> None:
        self._stop.set()
        with self._cv:
            self._cv.notify_all()
        if self._thread is not None:
            self._thread.join(timeout=timeout)

    def submit(
        self,
        argv: list[str],
        kind: str = "run",
        metadata: dict[str, Any] | None = None,
        job_id: str | None = None,
    ) -> QueueJob:
        if not isinstance(argv, list) or not argv or not all(isinstance(item, str) for item in argv):
            raise ValueError("argv must be a non-empty list of strings")
        job_id = job_id or uuid.uuid4().hex[:12]
        if not _ID_RE.match(job_id):
            raise ValueError("invalid job id")
        directory = self._job_dir(job_id)
        directory.mkdir(parents=True, exist_ok=False)
        job = QueueJob(id=job_id, kind=kind, argv=list(argv), metadata=dict(metadata or {}))
        self._save(job)
        self._append(job.id, "queued", "job submitted", metadata={"argv": job.argv})
        with self._cv:
            self._cv.notify_all()
        return job

    def submit_run(
        self,
        paper: str,
        repo: str,
        recipe: str | None = None,
        out_dir: str | Path | None = None,
        backend: str = "local",
        limit_minutes: int | None = None,
        gpu: bool = False,
        domain: str = "auto",
        auto: bool = False,
        reuse_host_env: bool = False,
    ) -> QueueJob:
        """Validate inputs and enqueue a fixed `paperrepro run` argv."""
        if backend not in {"local", "conda", "docker"}:
            raise ValueError(f"unsupported backend: {backend}")
        if reuse_host_env and backend == "docker":
            raise ValueError("--reuse-host-env is not supported with --backend docker")
        if limit_minutes is not None and (
            isinstance(limit_minutes, bool) or not isinstance(limit_minutes, int) or not 1 <= limit_minutes <= 1440
        ):
            raise ValueError("limit_minutes must be an integer between 1 and 1440")
        if not isinstance(gpu, bool):
            raise ValueError("gpu must be a boolean")
        recipe_path = Path(recipe).expanduser().resolve() if recipe else None
        if recipe_path is not None and not recipe_path.is_file():
            raise ValueError(f"recipe file not found: {recipe_path}")
        repo_path = Path(repo).expanduser().resolve()
        if not repo_path.is_dir():
            raise ValueError(f"repo directory not found: {repo_path}")
        if not paper.strip():
            raise ValueError("paper must be a non-empty path or URL")
        if not str(paper).lower().startswith(("http://", "https://")):
            paper_path = Path(paper).expanduser()
            if not paper_path.is_file():
                raise ValueError(f"paper file not found: {paper_path}")
            paper = str(paper_path.resolve())

        job_id = uuid.uuid4().hex[:12]
        default_out = self.root.parent / "queue-runs" / job_id
        target = Path(out_dir).expanduser().resolve() if out_dir else default_out
        if not self._under_root(target):
            raise ValueError("out_dir must be inside the queue workspace")
        target.mkdir(parents=True, exist_ok=True)

        argv = [
            sys.executable,
            "-m",
            "paperrepro",
            "run",
            str(paper),
            "--repo",
            str(repo_path),
        ]
        if recipe_path is not None:
            argv.extend(["--recipe", str(recipe_path)])
        if auto:
            argv.append("--auto")
        argv.extend(
            [
                "--out",
                str(target),
                "--json",
                "--quiet",
                "--orchestrated",
                "--domain",
                domain,
                "--task-store",
                str(self.root.parent / ".paperrepro-tasks"),
            ]
        )
        if backend != "local":
            argv.extend(["--backend", backend])
        if limit_minutes is not None:
            argv.extend(["--limit-minutes", str(limit_minutes)])
        if gpu:
            argv.append("--gpu")
        if reuse_host_env:
            argv.append("--reuse-host-env")
        return self.submit(
            argv,
            kind="run",
            metadata={
                "paper": str(paper),
                "repo": str(repo_path),
                "recipe": str(recipe_path) if recipe_path else "",
                "out_dir": str(target),
                "backend": backend,
                "domain": domain,
                "reuse_host_env": reuse_host_env,
            },
            job_id=job_id,
        )

    def get(self, job_id: str) -> QueueJob:
        path = self._job_dir(job_id) / "job.json"
        if not path.is_file():
            raise KeyError(job_id)
        return QueueJob.from_dict(json.loads(path.read_text(encoding="utf-8")))

    def list(self) -> list[QueueJob]:
        jobs = []
        for path in self.jobs_dir.glob("*/job.json"):
            try:
                jobs.append(QueueJob.from_dict(json.loads(path.read_text(encoding="utf-8"))))
            except (OSError, ValueError, KeyError):
                continue
        return sorted(jobs, key=lambda job: job.created_at, reverse=True)

    def events(self, job_id: str) -> list[dict[str, Any]]:
        path = self._job_dir(job_id) / "events.jsonl"
        if not path.is_file():
            return []
        out = []
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
        return out

    def logs(self, job_id: str, tail: int = 200) -> str:
        path = self._job_dir(job_id) / "output.log"
        if not path.is_file():
            return ""
        if not tail or tail <= 0:
            return path.read_text(encoding="utf-8", errors="replace")
        # Read backwards in bounded chunks so polling large logs stays fast.
        chunk_size = 8192
        data = b""
        with path.open("rb") as handle:
            handle.seek(0, os.SEEK_END)
            pos = handle.tell()
            while pos > 0 and data.count(b"\n") <= tail:
                read_size = min(chunk_size, pos)
                pos -= read_size
                handle.seek(pos)
                data = handle.read(read_size) + data
        lines = data.decode("utf-8", errors="replace").splitlines()
        return "\n".join(lines[-tail:])

    def cancel(self, job_id: str) -> QueueJob:
        job = self.get(job_id)
        if job.state in TERMINAL_STATES:
            return job
        was_queued = job.state == "queued"
        job.state = "cancelled"
        job.updated_at = _now()
        job.error = "cancelled by user"
        self._save(job)
        if was_queued:
            claim = self._job_dir(job.id) / "claim"
            try:
                fd = os.open(claim, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    handle.write("cancelled")
            except FileExistsError:
                pass
        self._append(job.id, "cancelled", "job cancelled")
        if job.pid:
            try:
                _kill_process_tree(int(job.pid))
            except (OSError, ValueError):
                pass
        with self._cv:
            self._cv.notify_all()
        return job

    def wait(self, job_id: str, timeout: float | None = None) -> QueueJob:
        deadline = time.time() + timeout if timeout is not None else None
        while True:
            job = self.get(job_id)
            if job.state in TERMINAL_STATES:
                return job
            if deadline is not None and time.time() >= deadline:
                return job
            time.sleep(0.05)

    # -- internals ------------------------------------------------------- #
    def _under_root(self, target: Path) -> bool:
        try:
            resolved = target.resolve()
            resolved.relative_to(self.root.parent.resolve())
        except ValueError:
            return False
        # Never allow job output to overwrite the queue's own state directory.
        try:
            resolved.relative_to(self.root.resolve())
            return False
        except ValueError:
            return True

    def _job_dir(self, job_id: str) -> Path:
        if not _ID_RE.match(job_id):
            raise ValueError("invalid job id")
        return self.jobs_dir / job_id

    def _save(self, job: QueueJob) -> None:
        _atomic_write(self._job_dir(job.id) / "job.json", json.dumps(job.to_dict(), indent=2) + "\n")

    def _append(self, job_id: str, state: str, message: str, **data: Any) -> None:
        _append_jsonl(
            self._job_dir(job_id) / "events.jsonl",
            {"ts": _now(), "state": state, "message": message, "data": data},
        )

    def _claim(self, job: QueueJob) -> bool:
        claim = self._job_dir(job.id) / "claim"
        try:
            fd = os.open(claim, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(self._owner)
        try:
            fresh = self.get(job.id)
        except (KeyError, OSError, ValueError):
            return False
        if fresh.state != "queued":
            return False
        fresh.state = "running"
        fresh.owner = self._owner
        fresh.updated_at = _now()
        self._save(fresh)
        job.state = fresh.state
        job.owner = fresh.owner
        job.updated_at = fresh.updated_at
        self._append(job.id, "running", "worker claimed job", owner=self._owner)
        return True

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                job = self._next_queued()
                if job is None:
                    with self._cv:
                        self._cv.wait(timeout=self.poll_interval)
                    continue
                if self._claim(job):
                    self._run(job)
            except Exception:  # noqa: BLE001 - worker loop must survive transient errors
                time.sleep(self.poll_interval)
        # Reap running jobs on shutdown is deliberately not attempted: killing
        # the server must not kill a long-running experiment silently.

    def _next_queued(self) -> QueueJob | None:
        # list() is newest-first for humans; workers consume oldest-first.
        for job in reversed(self.list()):
            if job.state == "queued":
                return job
        return None

    def _run(self, job: QueueJob) -> None:
        log_path = self._job_dir(job.id) / "output.log"
        env = dict(os.environ)
        existing = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = str(_PACKAGE_SRC) + (os.pathsep + existing if existing else "")
        proc: subprocess.Popen[str] | None = None
        popen_kwargs: dict[str, Any] = {}
        if os.name != "nt":
            popen_kwargs["start_new_session"] = True
        try:
            proc = subprocess.Popen(
                job.argv,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                cwd=str(self.root.parent),
                env=env,
                **popen_kwargs,
            )
            current = self.get(job.id)
            if current.state == "cancelled":
                _kill_process_tree(proc.pid)
                return
            current.pid = proc.pid
            current.updated_at = _now()
            self._save(current)
            with log_path.open("w", encoding="utf-8") as handle:
                assert proc.stdout is not None
                for line in proc.stdout:
                    handle.write(line)
                    handle.flush()
            code = proc.wait()
            latest = self.get(job.id)
            if latest.state == "cancelled":
                return
            latest.returncode = code
            latest.pid = None
            latest.state = "succeeded" if code == 0 else "failed"
            latest.error = "" if code == 0 else f"exit code {code}"
            latest.updated_at = _now()
            self._save(latest)
            self._append(latest.id, latest.state, f"job finished with exit code {code}")
        except Exception as exc:  # noqa: BLE001 - the queue must not die on one job
            try:
                latest = self.get(job.id)
                latest.pid = None
                latest.state = "failed"
                latest.error = f"{type(exc).__name__}: {exc}"
                latest.updated_at = _now()
                self._save(latest)
                self._append(latest.id, "failed", latest.error)
            except (KeyError, OSError, ValueError):
                pass
        finally:
            if proc is not None:
                if proc.stdout is not None:
                    proc.stdout.close()
                if proc.poll() is None:
                    _kill_process_tree(proc.pid)
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()
