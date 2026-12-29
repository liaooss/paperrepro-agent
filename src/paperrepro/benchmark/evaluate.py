"""Deterministic benchmark of reproduction verdicts against human labels.

The benchmark never re-runs experiments. It reads committed ``results.json``
artifacts and compares their machine verdict with an explicit human label.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

__all__ = ["BenchmarkRow", "BenchmarkReport", "evaluate_benchmark"]

_STATUS_VALUES = {
    "REPRODUCED",
    "PARTIALLY_REPRODUCED",
    "NOT_REPRODUCED",
    "BLOCKED",
    "INSUFFICIENT_EVIDENCE",
}


@dataclass
class BenchmarkRow:
    name: str
    domain: str
    expected: str
    predicted: str
    result_path: str
    note: str = ""
    expected_reference: str = ""
    predicted_reference: str = ""
    paper_value: str = ""
    measured: str = ""
    delta: str = ""

    @property
    def match(self) -> bool:
        return self.expected == self.predicted

    @property
    def reference_match(self) -> bool | None:
        if not self.expected_reference or not self.predicted_reference:
            return None
        return self.expected_reference == self.predicted_reference

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "domain": self.domain,
            "expected": self.expected,
            "predicted": self.predicted,
            "match": self.match,
            "expected_reference": self.expected_reference,
            "predicted_reference": self.predicted_reference,
            "reference_match": self.reference_match,
            "result_path": self.result_path,
            "paper_value": self.paper_value,
            "measured": self.measured,
            "delta": self.delta,
            "note": self.note,
        }


@dataclass
class BenchmarkReport:
    rows: list[BenchmarkRow] = field(default_factory=list)
    accuracy: float = 0.0
    precision: dict[str, float] = field(default_factory=dict)
    recall: dict[str, float] = field(default_factory=dict)
    confusion: dict[str, dict[str, int]] = field(default_factory=dict)
    reference_accuracy: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "paperrepro/benchmark/v1",
            "cases": len(self.rows),
            "accuracy": round(self.accuracy, 4),
            "precision": {k: round(v, 4) for k, v in self.precision.items()},
            "recall": {k: round(v, 4) for k, v in self.recall.items()},
            "confusion": self.confusion,
            "reference_accuracy": (
                None if self.reference_accuracy is None else round(self.reference_accuracy, 4)
            ),
            "rows": [row.to_dict() for row in self.rows],
        }


def _first_measurement(data: dict[str, Any]) -> tuple[str, str, str]:
    """Return (paper value, measured value, delta) from the first outcome.

    Values are taken verbatim from the committed result; the benchmark never
    recomputes them. A missing measurement yields empty strings so a failed run
    is shown as such rather than as a fabricated number.
    """
    outcomes = data.get("outcomes") or []
    if not isinstance(outcomes, list):
        return "", "", ""
    for outcome in outcomes:
        if not isinstance(outcome, dict):
            continue

        def cell(key: str) -> str:
            value = outcome.get(key)  # noqa: B023 - called before the loop advances
            return "" if value is None else str(value)

        return cell("paper_value"), cell("measured"), cell("delta")
    return "", "", ""


def _predicted_reference(data: dict[str, Any]) -> str:
    evaluation = data.get("evaluation") or {}
    if isinstance(evaluation, dict) and evaluation.get("recommendation"):
        return str(evaluation["recommendation"])
    viability = data.get("viability") or {}
    if isinstance(viability, dict) and viability.get("recommendation"):
        mapping = {
            "USE": "HIGHLY_RECOMMENDED",
            "USE_WITH_CARE": "CONDITIONAL_RECOMMENDED",
            "USE_WITH_CONDITIONS": "CONDITIONAL_RECOMMENDED",
            "AVOID": "CAUTIOUS",
        }
        return mapping.get(str(viability["recommendation"]), str(viability["recommendation"]))
    return ""


def evaluate_benchmark(manifest: str | Path, root: Path | None = None) -> BenchmarkReport:
    """Read a manifest and score the committed machine verdicts."""
    manifest_path = Path(manifest).expanduser().resolve()
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    entries = data.get("cases") if isinstance(data, dict) else data
    if not isinstance(entries, list) or not entries:
        raise ValueError("benchmark manifest must contain a non-empty 'cases' list")

    base = root or manifest_path.parent
    rows: list[BenchmarkRow] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        expected = str(entry.get("expected") or "").strip().upper()
        if expected not in _STATUS_VALUES:
            raise ValueError(f"invalid expected verdict: {expected}")
        result_rel = str(entry.get("result") or "")
        result_path = (base / result_rel).resolve()
        if not result_path.is_file():
            raise FileNotFoundError(f"result file not found: {result_path}")
        payload = json.loads(result_path.read_text(encoding="utf-8"))
        predicted = str(payload.get("status") or "INSUFFICIENT_EVIDENCE").strip().upper()
        paper_value, measured, delta = _first_measurement(payload)
        rows.append(
            BenchmarkRow(
                name=str(entry.get("name") or result_path.parent.name),
                domain=str(entry.get("domain") or "unknown"),
                expected=expected,
                predicted=predicted,
                result_path=str(result_path),
                note=str(entry.get("note") or ""),
                expected_reference=str(entry.get("expected_reference") or "").strip().upper(),
                predicted_reference=_predicted_reference(payload),
                paper_value=paper_value,
                measured=measured,
                delta=delta,
            )
        )

    if not rows:
        raise ValueError("benchmark manifest contained no valid case entries")

    labels = sorted(_STATUS_VALUES)
    confusion = {expected: {predicted: 0 for predicted in labels} for expected in labels}
    for row in rows:
        confusion.setdefault(row.expected, {p: 0 for p in labels})[row.predicted] = (
            confusion.get(row.expected, {}).get(row.predicted, 0) + 1
        )

    precision: dict[str, float] = {}
    recall: dict[str, float] = {}
    for label in labels:
        tp = confusion[label][label]
        fp = sum(confusion[other][label] for other in labels if other != label)
        # Include any out-of-set predicted labels in FN so recall is never inflated.
        fn = sum(count for other, count in confusion[label].items() if other != label)
        precision[label] = tp / (tp + fp) if tp + fp else 0.0
        recall[label] = tp / (tp + fn) if tp + fn else 0.0

    accuracy = sum(row.match for row in rows) / len(rows)
    reference_rows = [row for row in rows if row.reference_match is not None]
    reference_accuracy = (
        sum(bool(row.reference_match) for row in reference_rows) / len(reference_rows)
        if reference_rows
        else None
    )
    return BenchmarkReport(
        rows=rows,
        accuracy=accuracy,
        precision=precision,
        recall=recall,
        confusion=confusion,
        reference_accuracy=reference_accuracy,
    )
