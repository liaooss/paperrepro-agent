"""Nine deterministic role agents for autonomous reproduction orchestration.

Every agent reads evidence from :class:`AgentContext` (or from the ``prior``
bag), never invokes a language model, and never invents an experiment command.
"""

from __future__ import annotations

from dataclasses import asdict, is_dataclass
from enum import Enum
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from ..audit import audit_parameters
from ..evaluation import evaluate
from ..execute.compare import compare_claims
from ..execute.status import BLOCKING_FAILURES
from ..extract.claims import extract_claims
from ..ingest.paper import load_paper
from ..ingest.repo import scan_repo
from ..config import Settings
from ..plan.autonomous import autonomous_plan
from ..plan.infer import PlanError, infer_recipe
from .base import AgentContext, AgentResult, BaseAgent

MANUAL_NOTE = "manual confirmation required"

_TASK_CUES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("classification", ("classif", "accuracy", "f1")),
    ("regression", ("regress", "rmse", "mae", "r2")),
    ("ranking/retrieval", ("ranking", "retrieval", "ndcg", "mrr", "recall@")),
    ("generation", ("generation", "summary", "summarization", "bleu", "rouge")),
)


# --------------------------------------------------------------------------- #
# Small, evidence-first helpers
# --------------------------------------------------------------------------- #
def _get(value: Any, key: str, default: Any = None) -> Any:
    if isinstance(value, dict):
        return value.get(key, default)
    return getattr(value, key, default)


def _context_value(context: AgentContext, key: str, default: Any = None) -> Any:
    """Read an artifact from a dynamic attribute or from ``prior``."""
    value = getattr(context, key, None)
    if isinstance(value, (list, dict, str)) and not value:
        value = None
    if value is not None:
        return value
    return context.get(key, default)


def _text(value: Any, default: str = "") -> str:
    if value is None:
        return default
    return str(value).strip() or default


def _status(value: Any, default: str = "") -> str:
    if isinstance(value, Enum):
        value = value.value
    return _text(value, default).upper()


def _seq(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, (str, bytes, dict)):
        return [value]
    try:
        return list(value)
    except TypeError:
        return [value]


def _unique(values: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for value in values:
        text = _text(value)
        if text and text not in seen:
            seen.add(text)
            out.append(text)
    return out


def _json_value(value: Any) -> Any:
    """Coerce a value into something that can go into a JSON event."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Enum):
        return _json_value(value.value)
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_value(item) for item in value]
    to_dict = getattr(value, "to_dict", None)
    if callable(to_dict):
        try:
            return _json_value(to_dict())
        except Exception:  # pragma: no cover - never let evidence formatting fail
            pass
    if is_dataclass(value) and not isinstance(value, type):
        return _json_value(asdict(value))
    return str(value)


def _plain(value: Any) -> dict[str, Any]:
    """Snapshot one artifact as a plain dictionary."""
    converted = _json_value(value)
    return converted if isinstance(converted, dict) else {"value": converted}


def _load_doc(context: AgentContext) -> Any:
    doc = _context_value(context, "doc")
    if doc is None and _text(context.paper):
        try:
            doc = load_paper(context.paper)
        except Exception:  # noqa: BLE001 - ingest failures become a finding
            doc = None
    return doc


def _load_scan(context: AgentContext) -> Any:
    scan = _context_value(context, "scan")
    if scan is None and _text(context.repo):
        try:
            scan = scan_repo(context.repo)
        except Exception:  # noqa: BLE001 - scan failures become a finding
            scan = None
    return scan


def _load_claims(context: AgentContext, doc: Any) -> list[Any]:
    claims = list(_context_value(context, "claims") or [])
    if not claims and doc is not None:
        try:
            claims = extract_claims(doc)
        except Exception:  # noqa: BLE001 - malformed documents are reported, not fatal
            claims = []
    return claims


def _claim_objects(claims: list[Any]) -> list[Any]:
    """Allow dict-shaped claims to be consumed by existing comparison code."""
    out: list[Any] = []
    for claim in claims:
        if isinstance(claim, dict):
            try:
                out.append(SimpleNamespace(**claim))
            except TypeError:  # pragma: no cover - non-string keys are unlikely
                out.append(claim)
        else:
            out.append(claim)
    return out


def _claim_refs(claim: Any) -> list[str]:
    refs = [
        _text(_get(item, "ref", ""))
        for item in _seq(_get(claim, "evidence", []) or [])
        if _get(item, "ref", "")
    ]
    if not refs:
        claim_id = _text(_get(claim, "id", ""))
        if claim_id:
            refs.append(f"claim {claim_id}")
    return refs


def _task_label(doc: Any, claims: list[Any]) -> str:
    text = " ".join(
        [_text(_get(doc, "title", "")), _text(_get(doc, "text", ""))]
        + [_text(key) for key in (_get(doc, "sections", {}) or {})]
        + [_text(_get(claim, "metric", "")) for claim in claims]
    ).lower()
    for label, cues in _TASK_CUES:
        if any(cue in text for cue in cues):
            return label
    return "reproduction task" if claims else "unknown task"


def _metric_sample(metrics: Any, limit: int = 3) -> str:
    if isinstance(metrics, dict):
        return ", ".join(f"{key}={value}" for key, value in list(metrics.items())[:limit])
    return ", ".join(str(value) for value in list(metrics)[:limit])


# --------------------------------------------------------------------------- #
# Paper analysis
# --------------------------------------------------------------------------- #
class PaperAnalysisAgent(BaseAgent):
    role = "paper_analysis"

    def run(self, context: AgentContext) -> AgentResult:
        doc = _load_doc(context)
        claims = _load_claims(context, doc)
        if doc is None and not claims:
            return self.result(
                "NEEDS_INPUT",
                f"{MANUAL_NOTE}: no paper document or claims were provided",
                findings=[f"{MANUAL_NOTE}: load the paper before analysis"],
                evidence=[f"paper: {_text(context.paper, '<none>')}"],
                data={"claim_count": 0, "metrics": {}, "datasets": []},
            )

        paper_claims = [c for c in claims if _status(_get(c, "role", "paper")) == "PAPER"] or claims
        metrics: dict[str, dict[str, Any]] = {}
        datasets: set[str] = set()
        for claim in claims:
            metric = _text(_get(claim, "metric", "unknown"), "unknown")
            entry = metrics.setdefault(metric, {"count": 0, "values": [], "claim_ids": []})
            entry["count"] += 1
            value = _text(_get(claim, "value", ""))
            if value and value not in entry["values"]:
                entry["values"].append(value)
            claim_id = _text(_get(claim, "id", ""))
            if claim_id and claim_id not in entry["claim_ids"]:
                entry["claim_ids"].append(claim_id)
            dataset = _text(_get(claim, "dataset", ""))
            if dataset:
                datasets.add(dataset)

        sections = sorted(_text(key) for key in (_get(doc, "sections", {}) or {}) if _text(key))
        task = _task_label(doc, claims)
        evidence = _unique(
            [f"paper section: {name}" for name in sections[:5]]
            + [ref for claim in claims[:8] for ref in _claim_refs(claim)]
        )
        sample = {name: item["values"] for name, item in list(metrics.items())[:5]}
        summary = (
            f"{task}: {len(paper_claims)} paper claim(s); "
            f"datasets={sorted(datasets) or ['none']}; metrics={sample or 'none'}"
        )
        findings: list[str] = []
        if datasets:
            findings.append("datasets: " + ", ".join(sorted(datasets)))
        for name, item in list(metrics.items())[:5]:
            findings.append(f"metric {name}: {_metric_sample(item['values'], 3)}")
        if not paper_claims:
            findings.append(f"{MANUAL_NOTE}: no claim was marked as the paper's own result")
        status = "OK" if claims else "NEEDS_INPUT"
        return self.result(
            status,
            summary,
            findings=findings,
            evidence=evidence[:12],
            data={
                "title": _text(_get(doc, "title", "")),
                "task": task,
                "claim_count": len(claims),
                "paper_claim_count": len(paper_claims),
                "datasets": sorted(datasets),
                "metrics": metrics,
                "sections": sections[:10],
            },
        )


# --------------------------------------------------------------------------- #
# Code analysis
# --------------------------------------------------------------------------- #
class CodeAnalysisAgent(BaseAgent):
    role = "code_analysis"

    def run(self, context: AgentContext) -> AgentResult:
        scan = _load_scan(context)
        if scan is None:
            return self.result(
                "NEEDS_INPUT",
                f"{MANUAL_NOTE}: no repository scan was provided",
                findings=[f"{MANUAL_NOTE}: scan the repository before code analysis"],
                evidence=[f"repo: {_text(context.repo, '<none>')}"],
                data={"entry_points": [], "dependencies": [], "config_files": []},
            )

        entry_points = _unique(_text(item) for item in _seq(_get(scan, "entry_points", [])))
        config_files = _unique(_text(item) for item in _seq(_get(scan, "config_files", [])))
        manifests = _get(scan, "manifests", {}) or {}
        dependencies: list[str] = []
        if isinstance(manifests, dict):
            for path in sorted(manifests):
                for line in _text(manifests[path]).splitlines():
                    stripped = line.strip()
                    if stripped and not stripped.startswith("#"):
                        dependencies.append(f"{path}: {stripped}")
                    if len(dependencies) >= 20:
                        break
                if len(dependencies) >= 20:
                    break
        warnings = _unique(_text(item) for item in _seq(_get(scan, "warnings", [])))
        evidence = _unique(
            [f"code: {item}" for item in entry_points]
            + [f"config: {item}" for item in config_files]
            + [f"manifest: {item}" for item in sorted(manifests) if _text(item)]
        )
        summary = (
            f"scan: {len(entry_points)} entry point(s), "
            f"{len(dependencies)} dependency line(s), {len(config_files)} config file(s)"
        )
        findings = [
            f"entry points: {', '.join(entry_points)}" if entry_points else "no entry point found",
            f"config files: {', '.join(config_files)}" if config_files else "no config file found",
        ]
        findings.extend(warnings[:3])
        status = "OK" if entry_points or config_files else "NEEDS_INPUT"
        if status == "NEEDS_INPUT":
            findings.append(f"{MANUAL_NOTE}: identify the evaluation entry point manually")
        return self.result(
            status,
            summary,
            findings=findings,
            evidence=evidence[:12],
            data={
                "root": _text(_get(scan, "root", context.repo)),
                "entry_points": entry_points,
                "dependencies": dependencies,
                "config_files": config_files,
                "manifests": sorted(str(key) for key in manifests),
                "warnings": warnings,
            },
        )


# --------------------------------------------------------------------------- #
# Consistency audit
# --------------------------------------------------------------------------- #
class ConsistencyAuditAgent(BaseAgent):
    role = "consistency_audit"

    def run(self, context: AgentContext) -> AgentResult:
        audit = _context_value(context, "audit")
        audit_error = ""
        if audit is None:
            doc = _load_doc(context)
            scan = _load_scan(context)
            if doc is not None and scan is not None:
                try:
                    audit = audit_parameters(doc, scan)
                except Exception as exc:  # noqa: BLE001 - audit failure is reported
                    audit = None
                    audit_error = str(exc)
            else:
                audit_error = "paper document or repository scan is missing"
        else:
            audit_error = ""

        rows = _seq(audit)
        counts: dict[str, int] = {}
        checks: list[dict[str, Any]] = []
        evidence: list[str] = []
        findings: list[str] = []
        for row in rows:
            state = _status(_get(row, "status", "UNKNOWN"), "UNKNOWN")
            counts[state] = counts.get(state, 0) + 1
            param = _text(_get(row, "param", "?"), "?")
            paper_value = _text(_get(row, "paper_value", ""))
            code_value = _text(_get(row, "code_value", ""))
            paper_ref = _text(_get(row, "paper_ref", ""))
            code_ref = _text(_get(row, "code_ref", ""))
            checks.append(
                {
                    "param": param,
                    "paper_value": paper_value,
                    "code_value": code_value,
                    "status": state,
                    "paper_ref": paper_ref,
                    "code_ref": code_ref,
                    "note": _text(_get(row, "note", "")),
                }
            )
            if paper_ref:
                evidence.append(f"paper: {paper_ref}")
            if code_ref:
                evidence.append(f"code: {code_ref}")
            if state == "MISMATCH":
                findings.append(
                    f"{param} MISMATCH: paper={paper_value or '?'} code={code_value or '?'}"
                    + (f" at {code_ref}" if code_ref else "")
                )

        if not rows:
            overall = "NOT_ASSESSED"
            findings.append(
                f"{MANUAL_NOTE}: no parameter audit was available"
                + (f" ({audit_error})" if audit_error else "")
            )
        elif counts.get("MISMATCH"):
            overall = "MISMATCH"
        elif counts.get("MATCH"):
            overall = "PARTIAL" if len(counts) > 1 else "MATCH"
        else:
            overall = "PARTIAL"
        if rows and not findings:
            findings.append("all comparable parameters match the paper")
        summary = f"{overall}: " + ", ".join(
            f"{name}={count}" for name, count in sorted(counts.items())
        )
        return self.result(
            overall,
            summary,
            findings=findings[:8],
            evidence=_unique(evidence)[:12],
            data={"status": overall, "counts": counts, "checks": checks},
        )


# --------------------------------------------------------------------------- #
# Experiment planning
# --------------------------------------------------------------------------- #
class ExperimentPlannerAgent(BaseAgent):
    role = "experiment_planner"

    def run(self, context: AgentContext) -> AgentResult:
        recipe = _context_value(context, "recipe")
        if isinstance(recipe, str):
            recipe_path = Path(recipe)
            if recipe_path.is_file():
                try:
                    from ..execute.recipe import load_recipe

                    recipe = load_recipe(recipe_path)
                except Exception:  # noqa: BLE001 - fall back to planning
                    recipe = None
            else:
                recipe = None
        plan_error = ""
        plan_source = "curated" if recipe is not None else ""
        plan_rationale = ""
        if recipe is None:
            doc = _load_doc(context)
            scan = _load_scan(context)
            if doc is not None and scan is not None:
                try:
                    if context.get("autonomous", True):
                        result = autonomous_plan(
                            doc,
                            scan,
                            list(context.claims or []),
                            name=_text(_get(context.prior, "name"), "auto"),
                            settings=Settings.from_env(),
                        )
                        recipe = result.recipe
                        plan_source = result.source
                        plan_rationale = result.rationale
                    else:
                        recipe = infer_recipe(doc, scan)
                        plan_source = "inferred"
                except PlanError as exc:
                    plan_error = str(exc)
                    recipe = None
                except Exception as exc:  # noqa: BLE001 - conservative planning
                    plan_error = str(exc)
                    recipe = None
            else:
                plan_error = "paper document or repository scan is missing"

        if recipe is None:
            return self.result(
                "NEEDS_INPUT",
                f"{MANUAL_NOTE}: no executable recipe could be derived",
                findings=[f"{MANUAL_NOTE}: {plan_error or 'provide a reviewed recipe'}"],
                evidence=["plan: no recipe was inferred"],
                data={"recipe": "", "eval_cmd": "", "source": "", "missing": ["recipe"]},
            )

        name = _text(_get(recipe, "name", "recipe"), "recipe")
        command = _text(_get(recipe, "eval_cmd", ""))
        source = plan_source or _text(_get(recipe, "source", "unknown"), "unknown")
        metric = _text(_get(recipe, "metric", ""))
        notes = _text(_get(recipe, "notes", ""))
        missing: list[str] = []
        if not command:
            missing.append("eval_cmd")
        if not metric:
            missing.append("metric")

        findings: list[str] = []
        autonomous = bool(context.get("autonomous", True))
        needs_confirmation = (not autonomous and source.lower() != "curated") or (
            MANUAL_NOTE in notes.lower() and not autonomous
        )
        if needs_confirmation:
            findings.append(f"{MANUAL_NOTE}: recipe source is '{source}'")
        if notes:
            findings.append(f"plan notes: {notes[:200]}")
        if missing:
            findings.append(f"{MANUAL_NOTE}: missing {' and '.join(missing)}")
        if not missing:
            findings.append(f"evaluation command is taken from recipe '{name}' ({source})")

        status = "NEEDS_INPUT" if missing or needs_confirmation else "OK"
        evidence = _unique(
            [
                f"recipe: {name}",
                f"recipe eval_cmd: {command}" if command else "recipe eval_cmd: absent",
                f"recipe source: {source}",
            ]
        )
        summary = (
            f"recipe '{name}' ({source}): {command or 'no eval command'}"
            + (f" [{MANUAL_NOTE}]" if needs_confirmation or missing else "")
        )
        return self.result(
            status,
            summary,
            findings=findings,
            evidence=evidence,
            data={
                "name": name,
                "eval_cmd": command,
                "source": source,
                "metric": metric,
                "install": [_text(item) for item in _seq(_get(recipe, "install", []))],
                "data_steps": [_text(item) for item in _seq(_get(recipe, "data", []))],
                "missing": missing,
                "manual_confirmation": needs_confirmation or bool(missing),
                "plan_source": source,
                "plan_rationale": plan_rationale,
                "recipe_dict": asdict(recipe) if is_dataclass(recipe) else {},
            },
        )


# --------------------------------------------------------------------------- #
# Environment advice
# --------------------------------------------------------------------------- #
def _environment_advice(status: str, failure: str, runner_status: str) -> tuple[str, list[str]]:
    kind = _status(failure)
    if kind in BLOCKING_FAILURES or runner_status == "BLOCKED":
        return "BLOCKED", [
            f"external dependency {kind or runner_status} is unavailable",
            f"{MANUAL_NOTE}: provide the missing asset; do not patch the repository code",
        ]
    if kind == "ENV_CONFLICT":
        return "NEEDS_INPUT", [
            "dependency versions conflict in this environment",
            f"{MANUAL_NOTE}: pin versions or use an isolated environment; do not change code",
        ]
    if kind == "OOM":
        return "NEEDS_INPUT", [
            "the run exhausted available memory",
            f"{MANUAL_NOTE}: choose a smaller preset or more memory; do not change code",
        ]
    if kind == "NETWORK":
        return "NEEDS_INPUT", [
            "the run could not reach a required network resource",
            f"{MANUAL_NOTE}: pre-fetch artifacts or allow network access; do not change code",
        ]
    if status == "timeout":
        return "NEEDS_INPUT", [
            "the run timed out",
            f"{MANUAL_NOTE}: raise the time budget or pre-fetch data; do not change code",
        ]
    if status == "ok":
        return "OK", ["run completed; environment needs no change"]
    if status in {"failed", "error"} or runner_status in {"FAILED", "ERROR"}:
        return "NEEDS_INPUT", [
            f"{MANUAL_NOTE}: inspect the recorded failure before changing the environment",
        ]
    if status or runner_status:
        return "NEEDS_INPUT", [
            f"{MANUAL_NOTE}: runner state '{status or runner_status}' is not yet conclusive",
        ]
    return "NOT_ASSESSED", [f"{MANUAL_NOTE}: no runner result is available"]


class EnvironmentAgent(BaseAgent):
    role = "environment"

    def run(self, context: AgentContext) -> AgentResult:
        run = _context_value(context, "run")
        status = _text(_get(run, "status", "")).lower()
        failure = _text(_get(run, "failure", ""))
        detail = _text(_get(run, "failure_detail", ""))
        runner_status = _status(_context_value(context, "runner_status", ""))
        advice_status, advice = _environment_advice(status, failure, runner_status)
        evidence = _unique(
            [
                f"runner: status={status or runner_status or 'unknown'}",
                f"runner: failure={failure}" if failure else "",
                f"runner detail: {detail[:200]}" if detail else "",
            ]
        )
        summary = f"environment {advice_status}: {advice[0] if advice else 'no advice'}"
        return self.result(
            advice_status,
            summary,
            findings=advice,
            evidence=evidence,
            data={
                "status": status,
                "runner_status": runner_status,
                "failure": failure,
                "recommendations": advice,
                "code_changes": False,
            },
        )


# --------------------------------------------------------------------------- #
# Execution summary
# --------------------------------------------------------------------------- #
class ExecutionAgent(BaseAgent):
    role = "execution"

    def run(self, context: AgentContext) -> AgentResult:
        run = _context_value(context, "run")
        if run is None:
            return self.result(
                "NOT_ASSESSED",
                "no runner result was recorded",
                findings=[f"{MANUAL_NOTE}: execution result is unavailable"],
                evidence=["runner: no result"],
                data={"status": "", "failure": "", "metrics": {}},
            )

        status = _text(_get(run, "status", "unknown"), "unknown")
        failure = _text(_get(run, "failure", ""))
        detail = _text(_get(run, "failure_detail", ""))
        raw_metrics = _get(run, "metrics", {}) or {}
        metrics: dict[str, Any] = {}
        if isinstance(raw_metrics, dict):
            for key, value in raw_metrics.items():
                try:
                    metrics[str(key)] = float(value)
                except (TypeError, ValueError):
                    metrics[str(key)] = str(value)

        evidence = _unique(
            [
                f"runner: status={status}",
                f"runner: failure={failure}" if failure else "",
                f"runner detail: {detail[:200]}" if detail else "",
            ]
            + [f"runner: {key}={value}" for key, value in list(metrics.items())[:5]]
        )
        summary = f"run {status}: {len(metrics)} metric(s)"
        if failure:
            summary += f", failure={failure}"
        if metrics:
            summary += f" ({_metric_sample(metrics)})"

        findings: list[str] = []
        if failure:
            findings.append(f"failure={failure}" + (f": {detail[:160]}" if detail else ""))
        if metrics:
            findings.append("metrics: " + _metric_sample(metrics, 5))
        if status.lower() == "ok" and not metrics:
            findings.append("run reported success but no metric was parsed")

        if _status(failure) in BLOCKING_FAILURES:
            result_status = "BLOCKED"
        elif status.lower() == "ok" and metrics:
            result_status = "OK"
        elif status.lower() in {"failed", "error", "timeout"} or failure:
            result_status = "FAILED"
        else:
            result_status = "NOT_ASSESSED"
        return self.result(
            result_status,
            summary,
            findings=findings,
            evidence=evidence[:12],
            data={
                "status": status,
                "failure": failure,
                "failure_detail": detail,
                "metrics": metrics,
                "recipe": _text(_get(run, "recipe", "")),
                "backend": _text(_get(run, "backend", "")),
            },
        )


# --------------------------------------------------------------------------- #
# Result analysis
# --------------------------------------------------------------------------- #
class ResultAnalysisAgent(BaseAgent):
    role = "result_analysis"

    def run(self, context: AgentContext) -> AgentResult:
        outcomes = list(_context_value(context, "outcomes") or [])
        claims = list(_context_value(context, "claims") or [])
        computed = False
        if not outcomes and claims:
            run = _context_value(context, "run")
            metrics = _get(run, "metrics", {}) or {} if run is not None else {}
            recipe = _context_value(context, "recipe")
            try:
                outcomes = compare_claims(
                    _claim_objects(claims),
                    metrics if isinstance(metrics, dict) else {},
                    tolerance_abs=float(_get(recipe, "tolerance_abs", 0.5) or 0.5),
                    tolerance_rel=float(_get(recipe, "tolerance_rel", 0.01) or 0.01),
                )
                computed = True
            except Exception:  # noqa: BLE001 - malformed outcomes are reported
                outcomes = []

        if not outcomes:
            return self.result(
                "NOT_ASSESSED",
                "no claim outcomes were available for comparison",
                findings=[f"{MANUAL_NOTE}: no run outcome or measurable claim was provided"],
                evidence=["outcomes: none recorded"],
                data={"counts": {}, "outcomes": [], "computed": False},
            )

        counts: dict[str, int] = {}
        snapshots: list[dict[str, Any]] = []
        findings: list[str] = []
        evidence: list[str] = []
        for outcome in outcomes:
            state = _status(_get(outcome, "status", "UNKNOWN"), "UNKNOWN")
            counts[state] = counts.get(state, 0) + 1
            snapshot = _plain(outcome)
            snapshots.append(snapshot)
            if state in {"MISMATCH", "CLOSE"}:
                findings.append(
                    f"{_text(_get(outcome, 'claim_id', '?'), '?')}: {state} "
                    f"paper={_text(_get(outcome, 'paper_value', '?'), '?')} "
                    f"measured={_text(_get(outcome, 'measured', '?'), '?')} "
                    f"delta={_text(_get(outcome, 'delta', '?'), '?')}"
                )
            if len(evidence) < 12:
                evidence.append(
                    f"outcome: {_text(_get(outcome, 'claim_id', '?'), '?')} {state}"
                    + (f" delta={_get(outcome, 'delta')}" if _get(outcome, "delta", None) else "")
                )
        scored = sum(count for state, count in counts.items() if state != "NOT_RUN")
        if counts.get("MISMATCH"):
            status = "MISMATCH"
        elif scored and counts.get("MATCH") == scored:
            status = "MATCH"
        elif scored:
            status = "PARTIAL"
        else:
            status = "NOT_ASSESSED"
        if not findings:
            findings.append("all comparable outcomes match within tolerance" if scored else "no outcome was comparable")

        summary = ", ".join(f"{name}={count}" for name, count in sorted(counts.items()))
        return self.result(
            status,
            f"{len(outcomes)} outcome(s): {summary}",
            findings=findings[:8],
            evidence=_unique(evidence),
            data={
                "counts": counts,
                "outcomes": snapshots,
                "computed": computed,
                "scored": scored,
            },
        )


# --------------------------------------------------------------------------- #
# Research evaluation
# --------------------------------------------------------------------------- #
class ResearchEvaluationAgent(BaseAgent):
    role = "research_evaluation"

    def run(self, context: AgentContext) -> AgentResult:
        assessment = _context_value(context, "assessment")
        if assessment is None:
            return self.result(
                "NOT_ASSESSED",
                f"{MANUAL_NOTE}: no assessment was supplied for research evaluation",
                findings=[
                    "an assessment with claims, outcomes and run evidence is required",
                    "reproduction status and research value are judged separately",
                ],
                evidence=["evaluation: no assessment available"],
                data={"recommendation": "CANNOT_ASSESS", "evaluation": None},
            )
        try:
            evaluation = evaluate(assessment, _context_value(context, "scorecard"))
        except Exception as exc:  # noqa: BLE001 - keep the orchestration alive
            return self.result(
                "NOT_ASSESSED",
                f"evaluation was not available: {exc}",
                findings=[f"{MANUAL_NOTE}: check the assessment artifacts"],
                evidence=["evaluation: failed"],
                data={"recommendation": "CANNOT_ASSESS", "evaluation": None},
            )

        payload = _json_value(evaluation.to_dict())
        recommendation = _status(payload.get("recommendation"), "CANNOT_ASSESS")
        evidence = _unique([f"evaluation: {item}" for item in payload.get("evidence", [])[:10]])
        summary = (
            f"{payload.get('reproducibility_status', 'INSUFFICIENT_EVIDENCE')}: "
            f"{recommendation}"
        )
        return self.result(
            "NOT_ASSESSED" if recommendation == "CANNOT_ASSESS" else "OK",
            summary,
            findings=[
                f"recommendation={recommendation}",
                f"reproducibility={payload.get('reproducibility_status', 'unknown')}",
            ],
            evidence=evidence,
            data={"recommendation": recommendation, "evaluation": payload},
        )


# --------------------------------------------------------------------------- #
# Orchestrator summary (must never override the real runner result)
# --------------------------------------------------------------------------- #
class OrchestratorAgent(BaseAgent):
    role = "orchestrator"

    def run(self, context: AgentContext) -> AgentResult:
        results = _context_value(context, "agent_results", {}) or {}
        if not isinstance(results, dict):
            results = {}
        summaries: dict[str, str] = {}
        statuses: dict[str, str] = {}
        findings: list[str] = []
        evidence: list[str] = []
        for role in sorted(results):
            payload = results[role]
            if isinstance(payload, AgentResult):
                payload = payload.to_dict()
            elif not isinstance(payload, dict):
                payload = {"summary": _text(payload)}
            summary = _text(payload.get("summary", ""))
            state = _status(payload.get("status", "UNKNOWN"), "UNKNOWN")
            summaries[str(role)] = summary
            statuses[str(role)] = state
            findings.append(f"{role}: {state} - {summary}")
            for item in _seq(payload.get("evidence", []) or [])[:2]:
                evidence.append(f"{role}: {_text(item)}")

        runner_status = _status(_context_value(context, "runner_status", ""))
        failure_kind = _status(_context_value(context, "failure_kind", ""))
        task_status = _status(_context_value(context, "task_status", ""))
        if runner_status == "BLOCKED" or failure_kind in BLOCKING_FAILURES or task_status == "BLOCKED":
            next_step = "BLOCKED"
        elif (
            runner_status in {"COMPLETED", "PARTIAL", "FAILED", "NOT_REPRODUCED", "ERROR"}
            or task_status in {"COMPLETED", "PARTIAL", "FAILED"}
        ):
            next_step = "STOP"
        else:
            next_step = "CONTINUE"

        missing = [role for role in ("paper_analysis", "code_analysis", "execution") if role not in results]
        if missing:
            findings.append(f"{MANUAL_NOTE}: no agent result from {', '.join(missing)}")
        findings.append("the runner result remains authoritative for execution status")

        summary = (
            f"next={next_step}; runner_status={runner_status or 'pending'}; "
            f"agents={len(results)}"
        )
        return self.result(
            next_step,
            summary,
            findings=findings,
            evidence=_unique(evidence)[:12],
            data={
                "next_step": next_step,
                "runner_status": runner_status,
                "failure_kind": failure_kind,
                "task_status": task_status,
                "agent_statuses": statuses,
                "agent_summaries": summaries,
                "missing_roles": missing,
            },
        )


__all__ = [
    "MANUAL_NOTE",
    "OrchestratorAgent",
    "PaperAnalysisAgent",
    "CodeAnalysisAgent",
    "ConsistencyAuditAgent",
    "ExperimentPlannerAgent",
    "EnvironmentAgent",
    "ExecutionAgent",
    "ResultAnalysisAgent",
    "ResearchEvaluationAgent",
]
