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
        "| Case | Domain | Human label | Machine verdict | Match |",
        "|---|---|---|---|---|",
    ]
    for row in report.rows:
        lines.append(
            f"| {row.name} | {row.domain} | {row.expected} | {row.predicted} | "
            f"{'yes' if row.match else 'NO'} |"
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
            "- Results are read from committed artifacts. The benchmark does not re-run experiments.",
            "",
        ]
    )
    return "\n".join(lines)
