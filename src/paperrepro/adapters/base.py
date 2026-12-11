"""Evidence-grounded primitives shared by every domain adapter.

An adapter never invents an experiment. It reads strings that already exist in
the paper or in the repository, records where each inference came from, and is
explicit when a human has to confirm the result. In particular, no adapter in
this package writes shell commands.
"""

from __future__ import annotations

import math
import re
from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass, field, replace

from ..execute.recipe import Recipe
from ..models import PaperDoc, RepoScan
from ..textutil import DATASET_SYNONYMS, METRIC_SYNONYMS, find_alias, metric_canonical

GENERIC = "generic"
MANUAL_NOTE = "manual confirmation required"

SUPPORTED_METRICS: frozenset[str] = frozenset(
    {"accuracy", "f1", "mae", "rmse", "r2", "auroc"}
)

_EXTRA_METRIC_TERMS: dict[str, tuple[str, ...]] = {
    "mae": ("mae", "mean absolute error"),
    "rmse": ("rmse", "root mean squared error", "root mean square error"),
    "r2": ("r2", "r^2", "r squared", "r-squared", "coefficient of determination"),
    "mse": ("mse", "mean squared error", "mean square error"),
}

_SUPPORTED_ALIASES: dict[str, tuple[str, ...]] = {
    "accuracy": ("accuracy", "acc", "top-1", "top1", "top 1", "top-1 accuracy"),
    "mae": ("mae", "mean absolute error"),
    "rmse": ("rmse", "root mean squared error", "root mean square error"),
    "r2": ("r2", "r^2", "r squared", "r-squared", "r2 score"),
    "auroc": ("auroc", "roc-auc", "roc auc", "auc", "area under roc curve"),
}


@dataclass
class ExperimentProfile:
    """A conservative summary of what the paper/repository actually says."""

    domain: str
    task_type: str
    metrics: list[str] = field(default_factory=list)
    datasets: list[str] = field(default_factory=list)
    training_hints: dict[str, str] = field(default_factory=dict)
    data_hints: dict[str, str] = field(default_factory=dict)
    confidence: float = 0.0
    notes: list[str] = field(default_factory=list)


def _compact(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (text or "").lower())


def _terms_in(text: str, terms: Sequence[str], *, boundary: bool = True) -> list[str]:
    """Return the distinct terms found in ``text``, in a stable order."""
    low = (text or "").lower()
    hits: list[str] = []
    seen: set[str] = set()
    for term in terms:
        term = (term or "").strip().lower()
        if not term or term in seen:
            continue
        if boundary:
            pattern = r"(?<![a-z0-9_])" + re.escape(term) + r"(?![a-z0-9_])"
            found = re.search(pattern, low) is not None
        else:
            found = term in low
        if found:
            seen.add(term)
            hits.append(term)
    return hits


def normalize_metric(metric: str) -> tuple[str, str, bool]:
    """Map a metric spelling to ``(canonical, variant, supported)``.

    ``variant`` is ``"macro"``/``"micro"`` for F1 and empty otherwise. Unknown
    metrics are returned as-is so they can be reported as needing confirmation.
    """
    raw = (metric or "").strip().lower()
    key = _compact(raw)
    if "macro" in key and "f1" in key:
        return "f1", "macro", True
    if "micro" in key and "f1" in key:
        return "f1", "micro", True
    if key in {"f1", "f1score"}:
        return "f1", "", True
    if key in _SUPPORTED_ALIASES["accuracy"]:
        return "accuracy", "", True
    if key in _SUPPORTED_ALIASES["mae"]:
        return "mae", "", True
    if key in _SUPPORTED_ALIASES["rmse"]:
        return "rmse", "", True
    if key in _SUPPORTED_ALIASES["r2"]:
        return "r2", "", True
    if key in _SUPPORTED_ALIASES["auroc"]:
        return "auroc", "", True
    canonical = metric_canonical(raw) or raw
    if canonical == "auc":
        canonical = "auroc"
    return canonical, "", canonical in SUPPORTED_METRICS


def extract_metrics(text: str) -> list[str]:
    """Collect canonical metric names mentioned in evidence text."""
    found: list[str] = []

    def add(name: str) -> None:
        if name not in found:
            found.append(name)

    for canonical, aliases in METRIC_SYNONYMS.items():
        if any(find_alias(text, alias) >= 0 for alias in aliases):
            add("auroc" if canonical == "auc" else canonical)
    for canonical, aliases in _EXTRA_METRIC_TERMS.items():
        if _terms_in(text, aliases):
            add(canonical)
    return found


def extract_datasets(
    text: str, extra: dict[str, tuple[str, ...]] | None = None
) -> list[str]:
    """Collect dataset names mentioned in evidence text."""
    found: list[str] = []

    def add(name: str) -> None:
        if name not in found:
            found.append(name)

    for canonical, aliases in DATASET_SYNONYMS.items():
        if _terms_in(text, aliases):
            add(canonical)
    for canonical, aliases in (extra or {}).items():
        if _terms_in(text, aliases):
            add(canonical)
    return found


def _accuracy(predictions: list[float], labels: list[float]) -> float:
    return sum(1 for p, y in zip(predictions, labels) if p == y) / len(labels)


def _f1(predictions: list[float], labels: list[float], variant: str) -> float:
    classes = sorted(set(labels) | set(predictions))
    if variant == "micro":
        correct = sum(1 for p, y in zip(predictions, labels) if p == y)
        return correct / len(labels)
    scores: list[float] = []
    for cls in classes:
        tp = sum(1 for p, y in zip(predictions, labels) if p == cls and y == cls)
        fp = sum(1 for p, y in zip(predictions, labels) if p == cls and y != cls)
        fn = sum(1 for p, y in zip(predictions, labels) if p != cls and y == cls)
        denom = 2 * tp + fp + fn
        scores.append(0.0 if denom == 0 else (2 * tp) / denom)
    return sum(scores) / len(scores)


def _mae(predictions: list[float], labels: list[float]) -> float:
    return sum(abs(p - y) for p, y in zip(predictions, labels)) / len(labels)


def _rmse(predictions: list[float], labels: list[float]) -> float:
    return math.sqrt(sum((p - y) ** 2 for p, y in zip(predictions, labels)) / len(labels))


def _r2(predictions: list[float], labels: list[float]) -> float:
    mean = sum(labels) / len(labels)
    ss_res = sum((y - p) ** 2 for p, y in zip(predictions, labels))
    ss_tot = sum((y - mean) ** 2 for y in labels)
    if ss_tot == 0:
        return 1.0 if ss_res == 0 else 0.0
    return 1.0 - ss_res / ss_tot


def _auroc(predictions: list[float], labels: list[float]) -> float | None:
    """Mann-Whitney AUC for binary labels; ties get average ranks."""
    if any(y not in (0.0, 1.0) for y in labels):
        return None
    positives = sum(1 for y in labels if y == 1.0)
    negatives = len(labels) - positives
    if not positives or not negatives:
        return None
    ordered = sorted(zip(predictions, labels), key=lambda pair: pair[0])
    ranks: list[float] = [0.0] * len(ordered)
    i = 0
    while i < len(ordered):
        j = i
        while j + 1 < len(ordered) and ordered[j + 1][0] == ordered[i][0]:
            j += 1
        average_rank = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[k] = average_rank
        i = j + 1
    positive_rank_sum = sum(
        rank for rank, (_, label) in zip(ranks, ordered) if label == 1.0
    )
    return (positive_rank_sum - positives * (positives + 1) / 2) / (positives * negatives)


class DomainAdapter(ABC):
    """Base class for evidence-only domain inference and metric evaluation."""

    name: str = GENERIC

    # Subclasses describe what they are allowed to look for. Every cue is a
    # string from a paper or a repository; none of them is a generated command.
    DOMAIN_CUES: tuple[str, ...] = ()
    DEPENDENCY_CUES: tuple[str, ...] = ()
    PATH_CUES: tuple[str, ...] = ()
    EXTRA_DATASETS: dict[str, tuple[str, ...]] = {}
    TASK_RULES: tuple[tuple[str, tuple[str, ...]], ...] = ()
    DEFAULT_TASK: str = "unknown"

    def __init__(self) -> None:
        self.notes: list[str] = []
        self.last_note: str = ""

    @abstractmethod
    def identify(self, doc: PaperDoc, scan: RepoScan) -> ExperimentProfile:
        """Infer a profile from text that is already present in the inputs."""

    def _record_note(self, note: str) -> None:
        if note not in self.notes:
            self.notes.append(note)
        self.last_note = note

    @staticmethod
    def _paper_text(doc: PaperDoc) -> str:
        parts: list[str] = [doc.title, doc.text]
        for heading, body in (doc.sections or {}).items():
            parts.extend([heading, body])
        for table in doc.tables or []:
            parts.append(table.caption)
            parts.extend(table.header)
            for row in table.rows:
                parts.extend(row)
        return "\n".join(p for p in parts if p)

    @staticmethod
    def _repo_text(scan: RepoScan) -> str:
        parts: list[str] = [scan.readme]
        parts.extend(str(v) for v in (scan.manifests or {}).values())
        parts.extend(scan.config_files or [])
        parts.extend(scan.entry_points or [])
        parts.extend(str(k) for k in (scan.metric_refs or {}))
        for value in (scan.metric_refs or {}).values():
            parts.extend(str(v) for v in value)
        parts.extend(str(k) for k in (scan.dataset_refs or {}))
        for value in (scan.dataset_refs or {}).values():
            parts.extend(str(v) for v in value)
        for code_file in scan.files or []:
            parts.append(code_file.path)
            # Reading a release should not turn a huge vendored file into a
            # multi-megabyte string just to look for a handful of cues.
            parts.append((code_file.text or "")[:20000])
        return "\n".join(p for p in parts if p)

    @staticmethod
    def _training_hints(text: str) -> dict[str, str]:
        patterns: dict[str, str] = {
            "batch_size": r"\bbatch[\s_-]*size\s*(?:of|=|:)?\s*(\d+)",
            "epochs": r"\b(\d+)\s*epochs?\b",
            "learning_rate": (
                r"\blearning\s+rate\s*(?:of|=|:)?\s*"
                r"([0-9]+(?:\.[0-9]+)?(?:[eE][-+]?\d+)?)"
            ),
            "seed": r"\b(?:random\s+)?seed\s*(?:of|=|:)?\s*(\d+)",
            "optimizer": r"\b(adamw|adam|sgd|rmsprop)\b",
        }
        hints: dict[str, str] = {}
        for key, pattern in patterns.items():
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                hints[key] = match.group(1)
        return hints

    @staticmethod
    def _data_hints(text: str, datasets: Sequence[str]) -> dict[str, str]:
        hints: dict[str, str] = {}
        if datasets:
            hints["dataset"] = ", ".join(datasets)
        if _terms_in(text, ("train/val", "train/validation", "validation split", "test split")):
            hints["split"] = "train/validation/test mentioned"
        if _terms_in(text, ("normalization", "normalize", "standardization")):
            hints["preprocessing"] = "normalization mentioned"
        return hints

    def _task_type(self, text: str, has_evidence: bool) -> str:
        for task, terms in self.TASK_RULES:
            if _terms_in(text, terms):
                return task
        return self.DEFAULT_TASK if has_evidence else "unknown"

    def _identify(self, doc: PaperDoc, scan: RepoScan) -> ExperimentProfile:
        paper_text = self._paper_text(doc)
        repo_text = self._repo_text(scan)
        metric_text = "\n".join(
            [
                paper_text,
                scan.readme or "",
                str(scan.metric_refs or {}),
                str(scan.dataset_refs or {}),
            ]
        )

        paper_hits = _terms_in(paper_text, self.DOMAIN_CUES)
        dependency_hits = _terms_in(repo_text, self.DEPENDENCY_CUES)
        path_hits = _terms_in(repo_text, self.PATH_CUES, boundary=False)
        hit_count = len(paper_hits) + len(dependency_hits) + len(path_hits)

        if hit_count == 0:
            confidence = 0.15
        else:
            confidence = min(
                0.95,
                0.25 + 0.14 * len(paper_hits) + 0.10 * len(dependency_hits) + 0.08 * len(path_hits),
            )

        metrics = extract_metrics(metric_text)
        datasets = extract_datasets(metric_text, self.EXTRA_DATASETS)
        task_type = self._task_type(
            "\n".join([paper_text, repo_text]), has_evidence=hit_count > 0
        )

        notes: list[str] = []
        for hit in paper_hits:
            notes.append(f'paper text mentions "{hit}"')
        for hit in dependency_hits:
            notes.append(f'repository dependency cue "{hit}"')
        for hit in path_hits:
            notes.append(f'repository path cue "{hit}"')
        if metrics:
            notes.append("metrics found in text: " + ", ".join(metrics))
        if datasets:
            notes.append("datasets found in text: " + ", ".join(datasets))
        unsupported = [m for m in metrics if not normalize_metric(m)[2]]
        if unsupported:
            notes.append(
                f"{MANUAL_NOTE}: no stdlib evaluator for " + ", ".join(unsupported)
            )
        if confidence < 0.5:
            notes.append(MANUAL_NOTE)

        hint_text = "\n".join([paper_text, scan.readme or ""])
        return ExperimentProfile(
            domain=self.name,
            task_type=task_type,
            metrics=metrics,
            datasets=datasets,
            training_hints=self._training_hints(hint_text),
            data_hints=self._data_hints(hint_text, datasets),
            confidence=confidence,
            notes=notes,
        )

    @staticmethod
    def _pick_metric(current: str, profile_metrics: Sequence[str]) -> str:
        if not profile_metrics:
            return current
        observed = [_compact(m) for m in profile_metrics]
        current_key = _compact(current)
        if current_key and current_key in observed:
            return current
        for metric in profile_metrics:
            canonical, _, supported = normalize_metric(metric)
            if supported:
                return canonical
        return current

    def _merge_notes(self, recipe: Recipe, profile: ExperimentProfile) -> str:
        parts: list[str] = []
        if recipe.notes.strip():
            parts.append(recipe.notes.strip())
        parts.append(f"domain adapter: {profile.domain}; task type: {profile.task_type}")
        if profile.metrics:
            parts.append("metrics from paper/repo text: " + ", ".join(profile.metrics))
        if profile.datasets:
            parts.append("datasets from paper/repo text: " + ", ".join(profile.datasets))
        parts.extend(note for note in profile.notes if note)
        unsupported = [m for m in profile.metrics if not normalize_metric(m)[2]]
        if unsupported:
            parts.append(
                f"{MANUAL_NOTE}: no stdlib evaluator for " + ", ".join(unsupported)
            )
        if profile.confidence < 0.5 and MANUAL_NOTE not in "\n".join(parts).lower():
            parts.append(MANUAL_NOTE)
        return "\n".join(parts)

    def augment_recipe(self, recipe: Recipe, profile: ExperimentProfile) -> Recipe:
        """Add only sourced metadata; never touch commands or environment."""
        metric = self._pick_metric(recipe.metric, profile.metrics)
        notes = self._merge_notes(recipe, profile)
        target = dict(recipe.target or {})
        if not target and profile.confidence >= 0.5:
            target = {"source": "identified from paper/repo text"}
            if metric:
                target["metric"] = metric
            if profile.datasets:
                target["dataset"] = profile.datasets[0]
        # replace() deliberately leaves eval_cmd/install/data/env/... alone.
        return replace(recipe, metric=metric, notes=notes, target=target)

    def evaluate(
        self,
        predictions: Sequence[float],
        labels: Sequence[float],
        metric: str,
    ) -> dict[str, float]:
        """Evaluate a supported metric with stdlib only.

        Accuracy/F1 treat values as numeric single-label classes. AUROC is a
        simple binary ranking metric: labels must be 0/1, larger scores mean
        more positive, and ties receive average ranks. Multiclass AUC and
        calibrated probabilities are not handled.
        """
        self.last_note = ""
        canonical, variant, supported = normalize_metric(metric)
        if not supported:
            self._record_note(
                f"{MANUAL_NOTE}: unsupported metric '{metric}'; no stdlib evaluator"
            )
            return {}
        try:
            preds = [float(p) for p in predictions]
            ys = [float(y) for y in labels]
        except (TypeError, ValueError):
            self._record_note(f"{MANUAL_NOTE}: predictions and labels must be numeric")
            return {}
        if not preds or len(preds) != len(ys) or not all(
            math.isfinite(v) for v in preds + ys
        ):
            self._record_note(
                f"{MANUAL_NOTE}: predictions/labels must be non-empty, finite and aligned"
            )
            return {}

        if canonical == "accuracy":
            value = _accuracy(preds, ys)
        elif canonical == "f1":
            value = _f1(preds, ys, variant)
            self._record_note(
                "f1 assumes numeric single-label classes; "
                f"averaging is {variant or 'binary'}"
            )
        elif canonical == "mae":
            value = _mae(preds, ys)
        elif canonical == "rmse":
            value = _rmse(preds, ys)
        elif canonical == "r2":
            value = _r2(preds, ys)
            if len(set(ys)) == 1:
                self._record_note(
                    "r2 is undefined for constant labels; 1.0 if exact, else 0.0"
                )
        elif canonical == "auroc":
            value = _auroc(preds, ys)  # type: ignore[assignment]
            if value is None:
                self._record_note(
                    f"{MANUAL_NOTE}: auroc needs binary 0/1 labels with both classes"
                )
                return {}
            self._record_note(
                "auroc uses a simple binary ranking implementation; "
                "ties are averaged and multiclass is not handled"
            )
        else:  # pragma: no cover - normalize_metric guarantees this branch
            self._record_note(f"{MANUAL_NOTE}: unsupported metric '{metric}'")
            return {}
        return {canonical: float(value)}


class GenericAdapter(DomainAdapter):
    """Fallback adapter: it reports uncertainty and changes nothing on its own."""

    name = GENERIC

    def identify(self, doc: PaperDoc, scan: RepoScan) -> ExperimentProfile:
        return self._identify(doc, scan)
