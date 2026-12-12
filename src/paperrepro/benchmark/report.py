"""Markdown rendering for the reproduction benchmark."""

from __future__ import annotations

from .evaluate import BenchmarkReport

__all__ = ["render_benchmark_markdown"]


def render_benchmark_markdown(report: BenchmarkReport) -> str:
    lines = [
        "# Reproduction benchmark",
        "",
        f"Cases: **{len(report.rows)}**  ",
        f"Verdict accuracy: **{report.accuracy:.0%}**  ",
        (
            f"Reference recommendation agreement: **{report.reference_accuracy:.0%}**"
            if report.reference_accuracy is not None
            else "Reference recommendation agreement: not scored"
        ),
        "",
        "## Cases",
        "",
        "| Case | Domain | Human label | Machine verdict | Match | Paper | Measured | Delta (points) |",
        "|---|---|---|---|---|---:|---:|---:|",
    ]
    for row in report.rows:
        lines.append(
            f"| {row.name} | {row.domain} | {row.expected} | {row.predicted} | "
            f"{'yes' if row.match else 'NO'} | {row.paper_value or '—'} | "
            f"{row.measured or '—'} | {row.delta or '—'} |"
        )
    lines.extend(["", "## Per-class precision / recall", "", "| Verdict | Precision | Recall |", "|---|---:|---:|"])
    for label, precision in report.precision.items():
        lines.append(f"| {label} | {precision:.2f} | {report.recall[label]:.2f} |")
    lines.extend(["", "## Confusion matrix", "", "| expected \\ predicted | " + " | ".join(report.precision) + " |"])
    lines.append("|---|" + "---:|" * len(report.precision))
    for expected, predicted in report.confusion.items():
        cells = " | ".join(str(predicted.get(label, 0)) for label in report.precision)
        lines.append(f"| {expected} | {cells} |")
    lines.extend(
        [
            "",
            "## Limits",
            "",
            "- The benchmark scores verdict agreement with human labels, not scientific novelty.",
            "- A class with few examples has unstable precision/recall; read the confusion matrix too.",
            "- A high agreement figure is **not** proof that the tool is correct: this sample is small and the human labels were assigned by the same analysis of the committed evidence. Independent labels on a larger sample are needed to claim accuracy.",
            "- Paper/Measured/Delta are copied verbatim from each case's `outcomes[0]` (measured and delta are in the tool's normalised points; MSE-style metrics are scaled by 100). An em dash means the run produced no value.",
            "- Results are read from committed artifacts. The benchmark does not re-run experiments.",
            "",
        ]
    )
    return "\n".join(lines)
