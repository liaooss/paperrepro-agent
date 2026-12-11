"""Markdown rendering for research-reference evaluations."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .research import RECOMMENDATION_LABELS

if TYPE_CHECKING:  # pragma: no cover - typing only
    from .research import ResearchEvaluation

__all__ = ["render_evaluation_markdown"]


def _cell(value: object) -> str:
    text = str(value or "").replace("\r", " ").replace("\n", " ").strip()
    return text.replace("|", "\\|")


def _score(value: float, maximum: float) -> str:
    try:
        return f"{float(value):.2f}/{float(maximum):g}"
    except (TypeError, ValueError):  # pragma: no cover - defensive
        return f"{value}/{maximum}"


def render_evaluation_markdown(evaluation: "ResearchEvaluation") -> str:
    """Render the six dimensions, conclusion, advice, limits and evidence."""
    lines: list[str] = [
        "# Research Reference Evaluation / 科研参考价值评价",
        "",
        "## Conclusion / 结论",
        "",
        f"- Reproducibility status / 复现结论: `{evaluation.reproducibility_status}`",
        "- Recommendation / 建议: "
        f"`{evaluation.recommendation}` — "
        f"{RECOMMENDATION_LABELS.get(evaluation.recommendation, evaluation.recommendation)}",
        f"- Rationale / 理由: {evaluation.rationale}",
        "",
        "## Dimensions / 六维评价",
        "",
        "| Dimension | Score | Rationale | Evidence |",
        "|-----------|-------|------------|----------|",
    ]
    for dimension in evaluation.dimensions:
        lines.append(
            "| {name} | {score} | {rationale} | {evidence} |".format(
                name=_cell(dimension.name),
                score=_score(dimension.score, dimension.max_score),
                rationale=_cell(dimension.rationale),
                evidence=_cell("; ".join(dimension.evidence) or "none"),
            )
        )

    lines.extend(
        [
            "",
            "## Uncertainty / 不确定性",
            "",
            evaluation.uncertainty.strip() or "none",
            "",
            "## Evidence / 证据列表",
            "",
        ]
    )
    evidence = list(evaluation.evidence)
    if evidence:
        lines.extend(f"{index}. {item}" for index, item in enumerate(evidence, 1))
    else:
        lines.append("1. none")
    return "\n".join(lines)
