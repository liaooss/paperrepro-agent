"""Repeat an evaluation across seeds and report the spread.

A single number that matches the paper is weak evidence: the paper itself is one
sample from a distribution. Running the evaluation under several seeds turns
"91.06 vs 91.3" into "91.06 ± 0.04 vs 91.3", which is a claim a reviewer can
argue with.
"""

from __future__ import annotations

import json
import statistics
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .backends import BackendError, CommandResult, get_backend
from .parse import extract_metrics
from .recipe import Recipe
from .runner import RunResult, _disk_usage_gb, _write_commands, classify_failure

__all__ = ["SeedSummary", "run_seeds", "seed_command"]


@dataclass
class SeedSummary:
    seeds: list[int] = field(default_factory=list)
    per_seed: dict[int, dict[str, float]] = field(default_factory=dict)
    mean: dict[str, float] = field(default_factory=dict)
    std: dict[str, float] = field(default_factory=dict)
    ok: int = 0
    total: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "seeds": list(self.seeds),
            "per_seed": {str(k): v for k, v in self.per_seed.items()},
            "mean": {k: round(v, 4) for k, v in self.mean.items()},
            "std": {k: round(v, 4) for k, v in self.std.items()},
            "ok": self.ok,
            "total": self.total,
        }


def seed_command(recipe: Recipe, seed: int) -> str:
    """Append the seed flag to the evaluation command."""
    flag = recipe.seed_flag or "--seed"
    if "{seed}" in recipe.eval_cmd:
        return recipe.eval_cmd.replace("{seed}", str(seed))
    return f"{recipe.eval_cmd} {flag} {seed}"


def run_seeds(
    recipe: Recipe,
    workdir: Path,
    out_dir: Path,
    seeds: list[int],
    backend_name: str = "local",
    limit_minutes: int | None = None,
    gpu: bool = False,
) -> tuple[RunResult, SeedSummary]:
    """Prepare one environment, then run only the evaluation command per seed.

    Reusing a single prepared backend both avoids rebuilding the venv/image and
    re-downloading datasets N times, and guarantees every seed runs in the exact
    same dependency environment.
    """
    started = time.time()
    work = Path(workdir).resolve()
    out = Path(out_dir).resolve()
    artifacts = out / "artifacts"
    artifacts.mkdir(parents=True, exist_ok=True)

    summary = SeedSummary(seeds=list(seeds), total=len(seeds))
    combined = RunResult(
        recipe=recipe.name,
        backend=backend_name,
        artifacts=str(artifacts),
        workdir=str(work),
    )

    if not seeds:
        combined.status = "failed"
        combined.failure = "COMMAND_FAILED"
        combined.failure_detail = "no seeds specified"
        return combined, summary

    total_minutes = recipe.timeout_minutes
    if limit_minutes:
        total_minutes = min(total_minutes, limit_minutes)
    per_seed_deadline_s = max(1, total_minutes * 60)
    harness = recipe.harness_dir or "."

    def expand(cmd: str) -> str:
        return cmd.replace("{harness}", harness.replace("\\", "/"))

    try:
        backend = get_backend(backend_name, work, recipe, artifacts, gpu=gpu)
    except BackendError as exc:
        combined.status = "error"
        combined.failure = "BACKEND_UNAVAILABLE"
        combined.failure_detail = str(exc)
        return combined, summary

    setup_commands: list[CommandResult] = []
    seed_results: list[tuple[int, RunResult]] = []
    try:
        for r in backend.prepare():
            setup_commands.append(r)

        setup_ok = True
        if backend.name != "docker":
            for idx, cmd in enumerate(recipe.install, start=1):
                r = backend.run(expand(cmd), per_seed_deadline_s, f"{idx:02d}-install", env=recipe.env or None)
                setup_commands.append(r)
                if not r.ok:
                    setup_ok = False
                    break
        if setup_ok:
            for idx, cmd in enumerate(recipe.data, start=1):
                r = backend.run(expand(cmd), per_seed_deadline_s, f"{idx:02d}-data", env=recipe.env or None)
                setup_commands.append(r)
                if not r.ok:
                    setup_ok = False
                    break

        if not setup_ok:
            first_fail = next(c for c in setup_commands if not c.ok)
            kind, line = classify_failure(first_fail.tail(6000))
            if first_fail.timed_out:
                kind = "TIMEOUT"
                line = f"stopped after {total_minutes} min (limit)"
            combined.status = "timeout" if first_fail.timed_out else "failed"
            combined.failure = kind
            combined.failure_detail = line or first_fail.tail(600)
            combined.commands = setup_commands
            combined.duration_s = time.time() - started
            return combined, summary

        for seed in seeds:
            seed_dir = out / f"seed-{seed}"
            seed_dir.mkdir(parents=True, exist_ok=True)
            cmd = expand(seed_command(recipe, seed))
            eval_res = backend.run(cmd, per_seed_deadline_s, f"seed-{seed}", env=recipe.env or None)
            sr = RunResult(
                recipe=recipe.name,
                backend=backend_name,
                artifacts=str(artifacts),
                workdir=str(work),
                duration_s=eval_res.duration_s,
                commands=[eval_res],
            )
            if not eval_res.ok:
                kind, line = classify_failure(eval_res.tail(6000))
                if eval_res.timed_out:
                    kind = "TIMEOUT"
                    line = f"stopped after {total_minutes} min (limit)"
                sr.status = "timeout" if eval_res.timed_out else "failed"
                sr.failure = kind
                sr.failure_detail = line or eval_res.tail(600)
            else:
                sr.metrics = extract_metrics(eval_res.tail(200_000), recipe)
                sr.status = "ok" if sr.metrics else "failed"
                if not sr.metrics:
                    sr.failure = "NO_METRIC_PARSED"
                    sr.failure_detail = "the evaluation ran but printed no value matching the recipe"
            (seed_dir / "run.json").write_text(json.dumps(sr.to_dict(), indent=2), encoding="utf-8")
            seed_results.append((seed, sr))
    except BackendError as exc:
        combined.status = "error"
        combined.failure = "BACKEND_UNAVAILABLE"
        combined.failure_detail = str(exc)
        combined.commands = setup_commands
        combined.duration_s = time.time() - started
        (out / "run.json").write_text(json.dumps(combined.to_dict(), indent=2), encoding="utf-8")
        _write_commands(out, combined.commands)
        return combined, summary
    finally:
        backend.close()

    ok_runs = [(seed, run) for seed, run in seed_results if run.status == "ok" and run.metrics]
    for seed, run in ok_runs:
        summary.per_seed[seed] = dict(run.metrics)
    summary.ok = len(summary.per_seed)

    metric_names = sorted({name for _, m in summary.per_seed.items() for name in m})
    for name in metric_names:
        values = [m[name] for m in summary.per_seed.values() if name in m]
        if not values:
            continue
        summary.mean[name] = statistics.fmean(values)
        summary.std[name] = statistics.pstdev(values) if len(values) > 1 else 0.0

    all_commands = list(setup_commands) + [cmd for _, run in seed_results for cmd in run.commands]
    combined.duration_s = time.time() - started
    try:
        combined.disk_gb = _disk_usage_gb(work)
    except OSError:
        combined.disk_gb = 0.0
    combined.commands = all_commands

    if ok_runs:
        combined.status = "ok"
        combined.metrics = dict(summary.mean)
    elif seed_results:
        last = seed_results[-1][1]
        combined.status = last.status
        combined.failure = last.failure
        combined.failure_detail = last.failure_detail
    else:
        combined.status = "failed"
        combined.failure = "COMMAND_FAILED"

    (out / "run.json").write_text(json.dumps(combined.to_dict(), indent=2), encoding="utf-8")
    _write_commands(out, combined.commands)
    return combined, summary
