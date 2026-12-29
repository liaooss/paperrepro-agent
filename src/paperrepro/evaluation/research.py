"""Deterministic evaluation of a paper's value as a research reference.

This layer reads an existing :class:`~paperrepro.execute.case.RunAssessment` and
turns its recorded evidence into six explainable dimensions. It deliberately
does not call a language model and it does not invent evidence: every score is
derived from claims, outcomes, findings, audit rows, run metadata and the seed
summary that are already present on the assessment.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from ..execute.status import STATUS_LABELS, reproduction_status

__all__ = [
    "Dimension",
    "ResearchEvaluation",
    "evaluate",
    "DIMENSION_NAMES",
    "REPRODUCTION_STATUSES",
    "RECOMMENDATIONS",
    "RECOMMENDATION_LABELS",
    "PRINCIPLES",
    "MAX_SCORE",
]

MAX_SCORE = 5.0

DIMENSION_NAMES: tuple[str, ...] = (
    "reproducibility",
    "paper_code_consistency",
    "experiment_completeness",
    "result_stability",
    "method_clarity",
    "research_value",
)

REPRODUCTION_STATUSES: tuple[str, ...] = tuple(STATUS_LABELS)

RECOMMENDATIONS: tuple[str, ...] = (
    "HIGHLY_RECOMMENDED",
    "CONDITIONAL_RECOMMENDED",
    "CAUTIOUS",
    "CANNOT_ASSESS",
)

RECOMMENDATION_LABELS: dict[str, str] = {
    "HIGHLY_RECOMMENDED": "highly recommended as a research reference",
    "CONDITIONAL_RECOMMENDED": "recommended with stated conditions",
    "CAUTIOUS": "use with caution",
    "CANNOT_ASSESS": "cannot assess from the available evidence",
}

PRINCIPLES = (
    "原则：复现成功不等于学术价值高；无法复现不等于无价值；"
    "没有标准差或多 seeds 时不能声称统计显著。"
    "Reproduction success is not academic value; failure to reproduce is not evidence of no value; "
    "without standard deviation or multiple seeds we make no claim of statistical significance."
)

_LEVEL_SCORE: dict[str, float] = {"E1": 5.0, "E2": 4.0, "E3": 2.5, "X": 0.5}
_VERDICT_SCORE: dict[str, float] = {"R3": 5.0, "R2": 4.0, "R1": 2.5, "R0": 1.0}
_STATUS_BASE: dict[str, float] = {
    "REPRODUCED": 5.0,
    "PARTIALLY_REPRODUCED": 3.0,
    "NOT_REPRODUCED": 1.0,
    "BLOCKED": 1.0,
    "INSUFFICIENT_EVIDENCE": 0.5,
}
_AUDIT_STATUS_SCORE: dict[str, float] = {
    "MATCH": 5.0,
    "MISMATCH": 0.0,
    "PAPER_ONLY": 2.5,
    "CODE_ONLY": 2.5,
}


@dataclass
class Dimension:
    """One explainable evaluation dimension, scored from 0 to ``max_score``."""

    name: str
    score: float
    max_score: float
    rationale: str
    evidence: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "score": round(self.score, 2),
            "max_score": self.max_score,
            "rationale": self.rationale,
            "evidence": list(self.evidence),
        }


@dataclass
class ResearchEvaluation:
    """The complete research-reference judgement for one assessment."""

    reproducibility_status: str
    recommendation: str
    dimensions: list[Dimension]
    rationale: str
    uncertainty: str
    evidence: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "reproducibility_status": self.reproducibility_status,
            "recommendation": self.recommendation,
            "recommendation_label": RECOMMENDATION_LABELS.get(self.recommendation, self.recommendation),
            "max_score": MAX_SCORE,
            "scores": {d.name: round(d.score, 2) for d in self.dimensions},
            "dimensions": [d.to_dict() for d in self.dimensions],
            "rationale": self.rationale,
            "uncertainty": self.uncertainty,
            "evidence": list(self.evidence),
            "principles": PRINCIPLES,
        }


def _seq(value: Any) -> list[Any]:
    return list(value or [])


def _clamp(value: float) -> float:
    return round(max(0.0, min(MAX_SCORE, float(value))), 2)


def _fmt(value: Any) -> str:
    if value is None:
        return "n/a"
    try:
        return f"{float(value):.4g}"
    except (TypeError, ValueError):
        return str(value)


def _unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        text = str(item).strip()
        if text and text not in seen:
            seen.add(text)
            out.append(text)
    return out


def _paper_claims(claims: list[Any]) -> list[Any]:
    paper = [c for c in claims if getattr(c, "role", "paper") == "paper"]
    return paper or claims


def _outcome_stats(outcomes: list[Any]) -> dict[str, Any]:
    counts = Counter(getattr(o, "status", "") or "UNKNOWN" for o in outcomes)
    scored = [o for o in outcomes if getattr(o, "status", "") != "NOT_RUN"]
    return {
        "counts": counts,
        "scored": scored,
        "matches": counts.get("MATCH", 0),
        "close": counts.get("CLOSE", 0),
        "mismatches": counts.get("MISMATCH", 0),
        "not_run": counts.get("NOT_RUN", 0),
    }


def _finding_counts(findings: list[Any]) -> dict[str, int]:
    counts = Counter(getattr(f, "severity", "") for f in findings)
    return {name: counts.get(name, 0) for name in ("blocker", "major", "minor", "info")}


def _quality_penalty(findings: list[Any], *, ignore_author_dependent: bool = False) -> float:
    penalty = 0.0
    for finding in findings:
        if ignore_author_dependent and getattr(finding, "author_dependent", False):
            continue
        severity = getattr(finding, "severity", "")
        if severity == "blocker":
            penalty += 1.0
        elif severity == "major":
            penalty += 0.5
        elif severity == "minor":
            penalty += 0.1
    return min(2.0, penalty)


def _scorecard_score(scorecard: Any) -> float | None:
    if scorecard is None:
        return None
    verdict = getattr(scorecard, "verdict", None)
    if verdict is None and isinstance(scorecard, dict):
        verdict = scorecard.get("verdict")
    if not verdict:
        return None
    return _VERDICT_SCORE.get(str(verdict).upper(), 2.5)


def _scorecard_evidence(scorecard: Any) -> list[str]:
    score = _scorecard_score(scorecard)
    if score is None:
        return []
    verdict = getattr(scorecard, "verdict", None)
    if verdict is None and isinstance(scorecard, dict):
        verdict = scorecard.get("verdict")
    return [f"scorecard: static verdict {verdict} mapped to {_fmt(score)}/5"]


def _claim_evidence(claims: list[Any]) -> list[str]:
    paper = _paper_claims(claims)
    if not paper:
        return ["claims: no paper claim was extracted"]
    levels = ", ".join(f"{getattr(c, 'id', '?')}={getattr(c, 'level', 'X')}" for c in paper[:5])
    refs = [
        ref
        for c in paper[:3]
        for ref in [getattr(e, "ref", "") for e in _seq(getattr(c, "evidence", []))]
        if ref
    ]
    lines = [f"claims: {len(paper)} paper claim(s), evidence levels {levels}"]
    if refs:
        lines.append("claims: paper refs " + ", ".join(refs[:4]))
    gaps = [g for c in paper for g in _seq(getattr(c, "gaps", []))]
    if gaps:
        lines.append(f"claims: {len(gaps)} gap(s), e.g. {gaps[0][:100]}")
    return lines


def _outcome_evidence(outcomes: list[Any]) -> list[str]:
    if not outcomes:
        return ["outcomes: no claim outcome was recorded"]
    stats = _outcome_stats(outcomes)
    lines = [
        "outcomes: "
        + ", ".join(f"{status}={count}" for status, count in sorted(stats["counts"].items()))
    ]
    details = []
    for outcome in outcomes[:4]:
        cid = getattr(outcome, "claim_id", "?")
        status = getattr(outcome, "status", "UNKNOWN")
        delta = getattr(outcome, "delta", None)
        if delta is not None:
            details.append(f"{cid}:{status}(delta={_fmt(delta)})")
        else:
            details.append(f"{cid}:{status}")
    lines.append("outcomes: " + ", ".join(details))
    return lines


def _finding_evidence(findings: list[Any]) -> list[str]:
    if not findings:
        return ["findings: none reported"]
    counts = _finding_counts(findings)
    lines = [
        "findings: "
        + ", ".join(f"{name}={count}" for name, count in counts.items() if count)
    ]
    for finding in findings[:3]:
        title = getattr(finding, "title", "") or getattr(finding, "detail", "")
        lines.append(
            f"findings: {getattr(finding, 'rule_id', '?')}/{getattr(finding, 'severity', '?')} "
            f"{str(title)[:90]}"
        )
    return lines


def _audit_evidence(audit: list[Any]) -> list[str]:
    if not audit:
        return ["audit: no parameter consistency check was available"]
    counts = Counter(getattr(c, "status", "UNKNOWN") for c in audit)
    lines = [
        "audit: " + ", ".join(f"{status}={count}" for status, count in sorted(counts.items()))
    ]
    mismatches = [c for c in audit if getattr(c, "status", "") == "MISMATCH"]
    for check in mismatches[:3]:
        ref = getattr(check, "code_ref", "") or getattr(check, "paper_ref", "")
        lines.append(
            f"audit: {getattr(check, 'param', '?')} paper={getattr(check, 'paper_value', '?')} "
            f"code={getattr(check, 'code_value', '?')}" + (f" at {ref}" if ref else "")
        )
    return lines


def _seed_stats(seed_summary: Any) -> dict[str, Any]:
    if seed_summary is None:
        return {
            "present": False,
            "seeds": [],
            "total": 0,
            "ok": 0,
            "mean": {},
            "std": {},
        }
    seeds = _seq(getattr(seed_summary, "seeds", []))
    total = getattr(seed_summary, "total", len(seeds)) or 0
    ok = getattr(seed_summary, "ok", 0) or 0
    mean = getattr(seed_summary, "mean", {}) or {}
    std = getattr(seed_summary, "std", {}) or {}
    return {
        "present": True,
        "seeds": seeds,
        "total": int(total),
        "ok": int(ok),
        "mean": mean,
        "std": std,
    }


def _seed_evidence(seed_summary: Any) -> list[str]:
    stats = _seed_stats(seed_summary)
    if not stats["present"]:
        return [
            "seed_summary: absent; no standard deviation or multi-seed spread is available; "
            "cannot claim statistical significance"
        ]
    lines = [f"seed_summary: {stats['ok']}/{stats['total']} seed run(s) OK"]
    std = stats["std"]
    if std:
        for metric, value in list(std.items())[:3]:
            mean = stats["mean"].get(metric)
            if mean is None:
                lines.append(f"seed_summary: {metric} std={_fmt(value)}")
            else:
                lines.append(f"seed_summary: {metric} mean={_fmt(mean)} std={_fmt(value)}")
    else:
        lines.append("seed_summary: no standard deviation was recorded")
    if stats["total"] >= 2 and len(stats["seeds"]) >= 2 and std:
        lines.append("seed_summary: spread is descriptive only; no statistical significance claim")
    else:
        lines.append(
            "seed_summary: no standard deviation or multi-seed spread is sufficient for a "
            "statistical significance claim"
        )
    return lines


def _run_evidence(run: Any) -> list[str]:
    if run is None:
        return ["run: no execution result was recorded"]
    status = getattr(run, "status", "")
    metrics = getattr(run, "metrics", {}) or {}
    failure = getattr(run, "failure", "")
    detail = getattr(run, "failure_detail", "")
    line = f"run: status={status or 'unknown'}, metrics={len(metrics)} parsed"
    if failure:
        line += f", failure={failure}" + (f" ({detail[:90]})" if detail else "")
    lines = [line]
    if metrics:
        sample = ", ".join(f"{k}={_fmt(v)}" for k, v in list(metrics.items())[:3])
        lines.append(f"run: measured {sample}")
    return lines


def _run_quality(run: Any) -> tuple[float, str]:
    if run is None:
        return 0.5, "no execution result was recorded"
    status = getattr(run, "status", "")
    metrics = getattr(run, "metrics", {}) or {}
    if status == "ok" and metrics:
        return 5.0, f"run completed with {len(metrics)} metric(s)"
    if status == "ok":
        return 3.0, "run reported success but parsed no metric"
    if status == "timeout":
        score = 2.0
    elif status == "error":
        score = 0.5
    else:
        score = 1.0
    failure = getattr(run, "failure", "")
    return (min(score, 1.0) if failure else score), (
        f"run status {status}" + (f" ({failure})" if failure else "")
    )


def _claim_level_score(claims: list[Any]) -> tuple[float, str]:
    paper = _paper_claims(claims)
    if not paper:
        return 1.0, "no paper claim was available for static evidence scoring"
    total = sum(_LEVEL_SCORE.get(str(getattr(c, "level", "X")).upper(), 0.5) for c in paper)
    score = total / len(paper)
    counts = Counter(str(getattr(c, "level", "X")).upper() for c in paper)
    detail = ", ".join(f"{level}={count}" for level, count in sorted(counts.items()))
    return score, f"{len(paper)} paper claim(s): {detail}"


def _audit_score(audit: list[Any]) -> tuple[float, str]:
    if not audit:
        return 2.5, "no parameter audit rows were available; consistency is unknown"
    total = sum(_AUDIT_STATUS_SCORE.get(str(getattr(c, "status", "")).upper(), 2.5) for c in audit)
    counts = Counter(str(getattr(c, "status", "")).upper() for c in audit)
    detail = ", ".join(f"{status}={count}" for status, count in sorted(counts.items()))
    return total / len(audit), f"{len(audit)} audit row(s): {detail}"


def _resolve_status(assessment: Any) -> str:
    status = str(getattr(assessment, "status", "") or "")
    if status in STATUS_LABELS:
        return status
    run = getattr(assessment, "run", None)
    if run is not None:
        derived, _ = reproduction_status(run, _seq(getattr(assessment, "outcomes", [])))
        if derived in STATUS_LABELS:
            return derived
    return "INSUFFICIENT_EVIDENCE"


def _reproducibility_dimension(
    status: str, assessment: Any, outcomes: list[Any], claims: list[Any]
) -> Dimension:
    stats = _outcome_stats(outcomes)
    base = _STATUS_BASE[status]
    if stats["scored"]:
        fidelity = 5.0 * (stats["matches"] + 0.5 * stats["close"]) / len(stats["scored"])
        score = _clamp(0.5 * base + 0.5 * fidelity)
        rationale = (
            f"Status {STATUS_LABELS[status]} is the primary signal. "
            f"{stats['matches']}/{len(stats['scored'])} comparable outcome(s) match, "
            f"{stats['close']} close, {stats['mismatches']} mismatch; "
            "outcome fidelity supplies the second half of the score."
        )
    else:
        score = _clamp(base)
        rationale = (
            f"Status {STATUS_LABELS[status]} is based on no comparable outcome; "
            "the score reflects the absence of measurement rather than a claim about paper quality."
        )
    reason = str(getattr(assessment, "status_reason", "") or "").strip()
    evidence = _outcome_evidence(outcomes)
    if reason:
        evidence.insert(0, f"status_reason: {reason[:180]}")
    evidence.extend(_run_evidence(getattr(assessment, "run", None)))
    evidence.append(f"claims: {len(_paper_claims(claims))} paper claim(s) available for comparison")
    return Dimension("reproducibility", score, MAX_SCORE, rationale, evidence)


def _consistency_dimension(
    claims: list[Any], audit: list[Any], findings: list[Any], scorecard: Any
) -> Dimension:
    claim_score, claim_note = _claim_level_score(claims)
    audit_score, audit_note = _audit_score(audit)
    static_score = _scorecard_score(scorecard)
    if static_score is None:
        score = 0.65 * claim_score + 0.35 * audit_score
    else:
        score = 0.55 * claim_score + 0.30 * audit_score + 0.15 * static_score
    gaps = sum(len(_seq(getattr(c, "gaps", []))) for c in _paper_claims(claims))
    score -= min(1.0, 0.25 * gaps)
    score -= _quality_penalty(findings)
    rationale = (
        f"Claim evidence and parameter audit are combined deterministically: {claim_note}; {audit_note}. "
        f"{gaps} explicit claim gap(s) and blocker/major findings are deducted."
    )
    if static_score is not None:
        rationale += " The supplied static scorecard contributes 15% of this dimension."
    evidence = _claim_evidence(claims) + _audit_evidence(audit) + _finding_evidence(findings)
    evidence.extend(_scorecard_evidence(scorecard))
    return Dimension("paper_code_consistency", _clamp(score), MAX_SCORE, rationale, evidence)


def _completeness_dimension(assessment: Any, outcomes: list[Any], claims: list[Any]) -> Dimension:
    stats = _outcome_stats(outcomes)
    paper = _paper_claims(claims)
    coverage = len(stats["scored"]) / len(paper) if paper else (1.0 if stats["scored"] else 0.0)
    coverage = min(1.0, coverage)
    audit = _seq(getattr(assessment, "audit", []))
    audit_present = min(1.0, len(audit) / 3.0)
    run_score, run_note = _run_quality(getattr(assessment, "run", None))
    seed = _seed_stats(getattr(assessment, "seed_summary", None))
    seed_ok_ratio = seed["ok"] / seed["total"] if seed["total"] else 0.0
    score = (
        0.35 * (5.0 * coverage)
        + 0.25 * run_score
        + 0.20 * (5.0 * audit_present)
        + 0.20 * (5.0 * seed_ok_ratio)
    )
    rationale = (
        f"Experiment completeness weights claim coverage ({len(stats['scored'])}/"
        f"{len(paper) if paper else 0} comparable), {run_note}, {len(audit)} audit row(s) and "
        f"{seed['ok']}/{seed['total']} successful seed run(s)."
    )
    evidence = _outcome_evidence(outcomes) + _audit_evidence(audit) + _seed_evidence(
        getattr(assessment, "seed_summary", None)
    )
    evidence.extend(_run_evidence(getattr(assessment, "run", None)))
    return Dimension("experiment_completeness", _clamp(score), MAX_SCORE, rationale, evidence)


def _stability_dimension(assessment: Any, outcomes: list[Any]) -> Dimension:
    seed = _seed_stats(getattr(assessment, "seed_summary", None))
    multi_seed = seed["present"] and seed["ok"] >= 2 and seed["total"] >= 2 and len(seed["seeds"]) >= 2
    ok_ratio = seed["ok"] / seed["total"] if seed["total"] else 0.0
    if multi_seed and ok_ratio > 0 and seed["std"]:
        base = 2.5 + 1.5 * ok_ratio + 1.0
        relative = []
        for metric, std in seed["std"].items():
            if std is None:
                continue
            std_val = abs(float(std))
            mean = seed["mean"].get(metric)
            if mean is not None and abs(float(mean)) > 1e-12:
                relative.append(std_val / abs(float(mean)))
            elif std_val > 0:
                relative.append(min(1.0, std_val))
        spread = max(relative) if relative else 0.0
        score = _clamp(base - min(1.0, 5.0 * spread))
        rationale = (
            f"{seed['ok']}/{seed['total']} seed run(s) succeeded and {len(seed['std'])} "
            "standard deviation value(s) are recorded. Spread is reported descriptively; "
            "no statistical significance claim is made."
        )
    else:
        run_score, run_note = _run_quality(getattr(assessment, "run", None))
        score = _clamp(1.0 + 0.5 * (run_score / MAX_SCORE))
        rationale = (
            "No standard deviation from at least two successful seeds is available "
            f"({run_note}); a single result cannot support a statistical significance claim."
        )
    evidence = _seed_evidence(getattr(assessment, "seed_summary", None))
    evidence.extend(_outcome_evidence(outcomes))
    return Dimension("result_stability", score, MAX_SCORE, rationale, evidence)


def _clarity_dimension(
    claims: list[Any], audit: list[Any], findings: list[Any], scorecard: Any
) -> Dimension:
    if not audit and not claims:
        score = 2.0
        audit_note = "neither paper claims nor audit rows were available"
    else:
        if audit:
            parts = []
            for row in audit:
                status = str(getattr(row, "status", "")).upper()
                parts.append(
                    {"MATCH": 5.0, "PAPER_ONLY": 4.0, "CODE_ONLY": 2.5, "MISMATCH": 1.0}.get(status, 2.5)
                )
            clarity = sum(parts) / len(parts)
            audit_note = f"{len(audit)} audit row(s) describe stated versus configured method"
        else:
            clarity = 3.0
            audit_note = "no audit rows were available, so method description is only partially checked"
        gaps = sum(len(_seq(getattr(c, "gaps", []))) for c in _paper_claims(claims))
        clarity -= min(1.5, 0.5 * gaps)
        clarity -= min(1.5, 0.25 * _quality_penalty(findings) * 4)
        score = clarity
    static_score = _scorecard_score(scorecard)
    if static_score is not None:
        score = 0.85 * score + 0.15 * static_score
    rationale = (
        f"Method clarity uses paper/code parameter rows and claim gaps ({audit_note}). "
        "It measures whether the method is described and implemented coherently, not whether the "
        "reported number was matched."
    )
    evidence = _claim_evidence(claims) + _audit_evidence(audit) + _finding_evidence(findings)
    evidence.extend(_scorecard_evidence(scorecard))
    return Dimension("method_clarity", _clamp(score), MAX_SCORE, rationale, evidence)


def _research_value_dimension(
    claims: list[Any], audit: list[Any], findings: list[Any], scorecard: Any
) -> Dimension:
    paper = _paper_claims(claims)
    claim_score, claim_note = _claim_level_score(claims)
    breadth = min(MAX_SCORE, 1.5 + 0.75 * len(paper))
    audit_score, audit_note = _audit_score(audit)
    static_score = _scorecard_score(scorecard)
    value_part = static_score if static_score is not None else claim_score
    score = (
        0.30 * breadth
        + 0.40 * claim_score
        + 0.15 * audit_score
        + 0.15 * value_part
        - _quality_penalty(findings, ignore_author_dependent=True)
    )
    rationale = (
        "Research value is scored only from the paper's quantitative claims, static evidence and "
        "non-author-dependent quality findings; reproduction outcomes, run status and seed spread "
        f"never enter this dimension. {claim_note}; {audit_note}. "
        "A reproduced number does not prove academic value, and a failed reproduction does not erase it."
    )
    evidence = _claim_evidence(claims) + _audit_evidence(audit) + _finding_evidence(findings)
    evidence.extend(_scorecard_evidence(scorecard))
    evidence.append(
        "research_value: intentionally independent of outcomes, run status and seed_summary"
    )
    return Dimension("research_value", _clamp(score), MAX_SCORE, rationale, evidence)


def _severe_inconsistency(assessment: Any, dimensions: dict[str, Dimension]) -> bool:
    audit = _seq(getattr(assessment, "audit", []))
    if any(str(getattr(row, "status", "")).upper() == "MISMATCH" for row in audit):
        return True
    paper = _paper_claims(_seq(getattr(assessment, "claims", [])))
    if paper and sum(str(getattr(c, "level", "X")).upper() == "X" for c in paper) > len(paper) / 2:
        return True
    if dimensions["paper_code_consistency"].score < 3.0:
        return True
    return any(
        getattr(f, "severity", "") in {"blocker", "major"}
        and not getattr(f, "author_dependent", False)
        for f in _seq(getattr(assessment, "findings", []))
    )


def _recommendation_for(
    status: str, assessment: Any, dimensions: dict[str, Dimension]
) -> str:
    if status in {"BLOCKED", "INSUFFICIENT_EVIDENCE"}:
        return "CANNOT_ASSESS"
    if status == "PARTIALLY_REPRODUCED":
        return "CONDITIONAL_RECOMMENDED"
    if status == "NOT_REPRODUCED":
        return "CAUTIOUS"
    if _severe_inconsistency(assessment, dimensions):
        return "CAUTIOUS"
    value = dimensions["research_value"].score
    clarity = dimensions["method_clarity"].score
    completeness = dimensions["experiment_completeness"].score
    if value < 3.0 or clarity < 3.0 or completeness < 2.0:
        return "CONDITIONAL_RECOMMENDED"
    return "HIGHLY_RECOMMENDED"


_RECOMMENDATION_REASON: dict[str, str] = {
    "HIGHLY_RECOMMENDED": (
        "the number reproduces, no hard paper/code contradiction was found, and static evidence "
        "supports reference use"
    ),
    "CONDITIONAL_RECOMMENDED": (
        "the evidence is useful but partial or uneven; state exactly which claim and configuration "
        "you relied on"
    ),
    "CAUTIOUS": (
        "the run disagreed with the paper or the release contradicts it; value remains a separate "
        "question"
    ),
    "CANNOT_ASSESS": (
        "the run was blocked or produced no comparable evidence, so this report makes no "
        "reproducibility verdict"
    ),
}


def _rationale_for(
    status: str,
    recommendation: str,
    dimensions: dict[str, Dimension],
    assessment: Any,
) -> str:
    reason = str(getattr(assessment, "status_reason", "") or "").strip()
    status_part = f"复现结论为 {STATUS_LABELS[status]}（{status}）"
    if reason:
        status_part += f"：{reason[:160]}"
    reproducibility = dimensions["reproducibility"].score
    value = dimensions["research_value"].score
    return (
        f"{status_part}. 可复现性 {reproducibility:.2f}/{MAX_SCORE:g}，"
        f"科研参考价值 {value:.2f}/{MAX_SCORE:g}，两者按不同证据独立评分。 "
        f"{PRINCIPLES} 建议 {recommendation}：{_RECOMMENDATION_REASON[recommendation]}。"
    )


def _uncertainty_for(status: str, assessment: Any, dimensions: dict[str, Dimension]) -> str:
    seed = _seed_stats(getattr(assessment, "seed_summary", None))
    multi_seed = seed["present"] and seed["total"] >= 2 and len(seed["seeds"]) >= 2
    parts = [
        "Deterministic heuristic scoring over recorded artifacts; no LLM scoring, peer review or novelty database.",
        "One environment and one recipe; protocol differences in split, preprocessing or metric definition may remain.",
    ]
    if multi_seed and seed["std"]:
        parts.append(
            "Multiple seeds provide a descriptive spread only; no statistical significance test "
            "was run, so no statistical significance claim is made."
        )
    else:
        parts.append(
            "No standard deviation or multi-seed spread is available; cannot claim statistical significance."
        )
    if status in {"BLOCKED", "INSUFFICIENT_EVIDENCE"}:
        parts.append(
            "No comparable measurement was obtained; the dimension scores must not be read as a verdict "
            "on the paper."
        )
    elif status == "NOT_REPRODUCED":
        parts.append(
            "Failure to reproduce here is not evidence that the work has no value; research value is "
            "scored separately."
        )
    elif status == "REPRODUCED":
        parts.append(
            "A reproduced number does not by itself establish high academic value; research value is "
            "scored separately."
        )
    elif status == "PARTIALLY_REPRODUCED":
        parts.append("Mixed outcomes support only a conditional comparison, not a single headline number.")
    parts.append(
        f"result_stability={dimensions['result_stability'].score:.2f}/{MAX_SCORE:g} reflects only "
        "the available seed evidence."
    )
    return " ".join(parts)


def evaluate(assessment: Any, scorecard: Any = None) -> ResearchEvaluation:
    """Evaluate one assessment using deterministic, evidence-backed rules.

    ``scorecard`` is optional: when supplied, its static R0-R3 verdict is a
    small, explicitly labelled input to consistency, clarity and value. It never
    changes the five-state reproduction conclusion and never invokes a model.
    """
    claims = _seq(getattr(assessment, "claims", []))
    outcomes = _seq(getattr(assessment, "outcomes", []))
    findings = _seq(getattr(assessment, "findings", []))
    audit = _seq(getattr(assessment, "audit", []))
    status = _resolve_status(assessment)

    dimensions: dict[str, Dimension] = {
        "reproducibility": _reproducibility_dimension(status, assessment, outcomes, claims),
        "paper_code_consistency": _consistency_dimension(claims, audit, findings, scorecard),
        "experiment_completeness": _completeness_dimension(assessment, outcomes, claims),
        "result_stability": _stability_dimension(assessment, outcomes),
        "method_clarity": _clarity_dimension(claims, audit, findings, scorecard),
        "research_value": _research_value_dimension(claims, audit, findings, scorecard),
    }
    ordered = [dimensions[name] for name in DIMENSION_NAMES]
    recommendation = _recommendation_for(status, assessment, dimensions)
    evidence = _unique([item for dim in ordered for item in dim.evidence])
    return ResearchEvaluation(
        reproducibility_status=status,
        recommendation=recommendation,
        dimensions=ordered,
        rationale=_rationale_for(status, recommendation, dimensions, assessment),
        uncertainty=_uncertainty_for(status, assessment, dimensions),
        evidence=evidence,
    )


