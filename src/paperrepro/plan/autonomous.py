"""Autonomous planning: turn a paper and a code release into an executable plan.

The deterministic planner (:mod:`paperrepro.plan.infer`) stays the safety net.
This module adds an LLM pass that can rank candidate entry points, attach the
paper's target value and explain the choice. Every command it returns is
validated against the repository before it can be executed; an ungrounded or
malformed proposal falls back to the deterministic plan, so a hallucinating
model can change *which* real command runs, never invent a file or a number.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from ..config import Settings
from ..execute.recipe import Recipe
from ..llm.client import LLMClient
from ..models import Claim, PaperDoc, RepoScan
from ..textutil import METRIC_SYNONYMS
from .infer import PlanError, infer_recipe

__all__ = ["PlanResult", "autonomous_plan"]

# Shell metacharacters that must never come from a model-generated command:
# the planner proposes a single experiment command, not a shell program.
# Includes Windows cmd.exe expansion/escape characters (%, ^, !).
_UNSAFE = re.compile(r"[;&|`$<>\\^%!]|\n|\r")
_MODULE = re.compile(r"^[A-Za-z_][\w.]*$")
_PYTHON_CMD = re.compile(r"^\{python\}\s+(?P<rest>.+)$")
_PIP_INSTALL_CMD = re.compile(r"^\{pip\}\s+install\s+(?P<rest>.+)$")
_SAFE_PIP_SPEC = re.compile(r"^[A-Za-z0-9._\[\]<>=!~,+-]+$")

_SUPPORTED = set(METRIC_SYNONYMS) | {"mae", "rmse", "mse", "r2", "auroc", "loss"}


@dataclass
class PlanResult:
    """A planning outcome with its provenance, safe to persist and audit."""

    recipe: Recipe
    source: str = "inferred"  # "llm" | "inferred" | "curated"
    rationale: str = ""
    evidence: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    llm_used: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "rationale": self.rationale,
            "evidence": list(self.evidence),
            "warnings": list(self.warnings),
            "llm_used": self.llm_used,
            "recipe": self.recipe.to_dict(),
        }


def _evidence_text(doc: PaperDoc, scan: RepoScan, claims: list[Claim]) -> tuple[str, str]:
    """Build the compact evidence bundle handed to the model."""
    paths = [f.path for f in scan.files if f.lang in {"python", "r", "shell"}][:80]
    lines = [
        f"repository: {scan.root}",
        "repository files: " + ", ".join(paths),
        "manifests: " + ", ".join(sorted(scan.manifests)),
        "entry points: " + ", ".join(scan.entry_points[:30]),
        "config files: " + ", ".join(scan.config_files[:20]),
        "metric references: " + ", ".join(sorted(scan.metric_refs)[:20]),
        "dataset references: " + ", ".join(sorted(scan.dataset_refs)[:20]),
    ]
    readme_commands = [
        line.strip()
        for line in scan.readme.splitlines()
        if re.match(r"^\s*(python3?|pip3?|\$)\s", line)
    ][:12]
    if readme_commands:
        lines.append("README commands: " + " | ".join(readme_commands))
    if doc.title:
        lines.append("paper title: " + doc.title[:200])

    claim_lines = []
    for claim in [c for c in claims if c.role == "paper"][:12]:
        refs = "; ".join(f"{e.kind}:{e.ref}" for e in claim.evidence[:2])
        claim_lines.append(
            f"{claim.id}: {claim.raw_metric or claim.metric}={claim.value} "
            f"dataset={claim.dataset or '-'} evidence={refs or '-'}"
        )
    return "\n".join(lines), "\n".join(claim_lines)


def _repo_module_exists(module: str, scan: RepoScan) -> bool:
    if not _MODULE.match(module):
        return False
    rel = module.replace(".", "/")
    candidates = {f"{rel}.py", f"{rel}/__init__.py", f"{rel}/__main__.py"}
    return any(f.path in candidates for f in scan.files)


def _grounded(command: str, scan: RepoScan, kind: str = "eval") -> bool:
    """Require a command to follow a strict, repository-grounded schema."""
    if not command or _UNSAFE.search(command):
        return False
    if kind == "install":
        pip_match = _PIP_INSTALL_CMD.match(command)
        if not pip_match:
            return False
        tokens = [t.strip("'\"") for t in pip_match.group("rest").split()]
        if not tokens:
            return False
        if tokens == ["-e", "."]:
            return any(p in scan.manifests for p in ("pyproject.toml", "setup.py", "setup.cfg"))
        if len(tokens) == 2 and tokens[0] == "-r":
            return tokens[1] in scan.manifests
        return all(_SAFE_PIP_SPEC.fullmatch(tok) and "://" not in tok for tok in tokens)

    match = _PYTHON_CMD.match(command)
    if not match:
        return False
    rest = match.group("rest").strip()
    tokens = [t.strip("'\"") for t in rest.split()]
    if not tokens:
        return False
    if tokens[0] == "-c":
        return False
    if tokens[0] == "-m":
        return len(tokens) >= 2 and _repo_module_exists(tokens[1], scan)
    target = tokens[0]
    if target.startswith("-"):
        return False
    code_paths = {f.path for f in scan.files if f.lang in {"python", "r", "shell"}}
    if target in code_paths:
        return True
    if target.endswith(".py"):
        return target in code_paths
    return _repo_module_exists(target, scan)


def _validate_list(values: Any, scan: RepoScan, kind: str) -> list[str]:
    if not isinstance(values, list):
        return []
    return [str(v).strip() for v in values if isinstance(v, str) and _grounded(str(v), scan, kind=kind)][:8]


def _proposal_to_recipe(data: dict[str, Any], name: str, scan: RepoScan) -> Recipe | None:
    eval_cmd = str(data.get("eval_cmd") or "").strip()
    if not _grounded(eval_cmd, scan, kind="eval"):
        return None
    metric = str(data.get("metric") or "").strip().lower()
    if metric not in _SUPPORTED:
        return None
    target = data.get("target")
    if not isinstance(target, dict):
        target = {}

    metric_regex = str(data.get("metric_regex") or "").strip()
    if metric_regex:
        try:
            re.compile(metric_regex)
        except re.error:
            metric_regex = ""

    def number(key: str, default: float) -> float:
        try:
            value = float(data.get(key, default))
        except (TypeError, ValueError):
            return default
        return value

    try:
        timeout = int(data.get("timeout_minutes", 90))
    except (TypeError, ValueError):
        timeout = 90
    return Recipe(
        name=name,
        eval_cmd=eval_cmd,
        install=_validate_list(data.get("install"), scan, kind="install"),
        data=_validate_list(data.get("data"), scan, kind="data"),
        metric=metric,
        metric_regex=metric_regex,
        tolerance_abs=max(0.0, number("tolerance_abs", 0.5)),
        timeout_minutes=max(1, min(timeout, 1440)),
        source="llm",
        target={k: str(v) for k, v in target.items() if k in {"metric", "raw_metric", "value", "dataset", "source"}},
    )


def autonomous_plan(
    doc: PaperDoc,
    scan: RepoScan,
    claims: list[Claim],
    name: str = "auto",
    settings: Settings | None = None,
    llm: LLMClient | None = None,
    data_root: str = "",
) -> PlanResult:
    """Produce an executable plan from real evidence, with a deterministic fallback.

    The LLM is optional: when it is absent, unavailable, or proposes something
    that is not grounded in the repository, the deterministic planner decides.
    ``settings.autonomy_llm_required`` turns an LLM failure into a PlanError
    instead of a silent fallback.
    """
    settings = settings or Settings.from_env()
    client = llm or LLMClient(settings)
    evidence, claim_text = _evidence_text(doc, scan, claims)
    warnings: list[str] = []

    proposal = client.plan_recipe(evidence, claim_text) if client.available else None
    if proposal is not None:
        recipe = _proposal_to_recipe(proposal, name, scan)
        if recipe is not None:
            rationale = str(proposal.get("rationale") or "").strip()
            evidence_items = proposal.get("evidence")
            items = (
                [str(e).strip() for e in evidence_items if isinstance(e, str) and e.strip()]
                if isinstance(evidence_items, list)
                else []
            )
            return PlanResult(
                recipe=recipe,
                source="llm",
                rationale=rationale,
                evidence=items[:10],
                warnings=warnings,
                llm_used=True,
            )
        if settings.autonomy_llm_required:
            raise PlanError("autonomous LLM planning is required but proposal was not grounded")
        warnings.append("LLM plan was not grounded in repository evidence; using deterministic planner")
    elif settings.autonomy_llm_required:
        raise PlanError("autonomous LLM planning is required but no model is available")
    elif not client.available:
        warnings.append("no LLM configured; using deterministic planner")

    recipe = infer_recipe(doc, scan, name=name, data_root=data_root)
    return PlanResult(
        recipe=recipe,
        source="inferred",
        rationale="derived from repository entry points, manifests and paper metrics",
        evidence=[f"eval: {recipe.eval_cmd}"],
        warnings=warnings,
        llm_used=False,
    )
