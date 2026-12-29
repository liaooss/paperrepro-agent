"""Evidence-grounded primitives shared by every domain adapter.

An adapter never invents an experiment. It reads strings that already exist in
the paper or in the repository, records where each inference came from, and is
explicit when a human has to confirm the result. In particular, no adapter in
this package writes shell commands.
"""

from __future__ import annotations

import json
import math
import re
from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any

from ..execute.compare import to_points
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
    "accuracy": ("accuracy", "acc", "top1", "top1accuracy"),
    "mae": ("mae", "meanabsoluteerror"),
    "rmse": ("rmse", "rootmeansquarederror", "rootmeansquareerror"),
    "r2": ("r2", "rsquared", "r2score", "coefficientofdetermination"),
    "auroc": ("auroc", "rocauc", "auc", "areaunderroccurve"),
}

# Result files are read, never invented. Bounded scans keep a large repository
# from turning artifact collection into a full-disk crawl.
_NUMBER_PATTERN = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
_NUMBER_RE = re.compile(rf"^\s*({_NUMBER_PATTERN})\s*(%?)\s*$")
_MAX_RESULT_BYTES = 2_000_000
_MAX_RESULT_FILES = 120

_LOWER_IS_BETTER: frozenset[str] = frozenset(
    {
        "mae",
        "rmse",
        "mse",
        "mape",
        "smape",
        "perplexity",
        "wer",
        "cer",
        "lpips",
        "fid",
        "loss",
        "error",
    }
)
_FRACTION_METRICS: frozenset[str] = frozenset(
    {
        "accuracy",
        "f1",
        "auroc",
        "r2",
        "miou",
        "iou",
        "map",
        "auprc",
        "precision",
        "recall",
        "ssim",
        "dice",
        "bleu",
        "rouge",
        "em",
        "mrr",
        "ndcg",
        "success_rate",
        "pass@1",
    }
)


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

    def to_dict(self) -> dict[str, Any]:
        """Serializable form for ``results.json`` (all fields are primitives)."""
        return asdict(self)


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

    # Artifact reading rules. Subclasses add the spellings and file names that
    # are common in their field; every key/value must come from a real file.
    RESULT_METRICS: dict[str, str] = {}
    RESULT_FILES: tuple[str, ...] = ()
    LOWER_IS_BETTER: frozenset[str] = _LOWER_IS_BETTER
    FRACTION_METRICS: frozenset[str] = _FRACTION_METRICS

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

    # ---- Evidence-only execution helpers ---------------------------------
    #
    # These methods never synthesise a command or a number. They only echo
    # strings already present in the recipe/profile, read files that already
    # exist under ``workdir``, and normalise numbers those files actually hold.

    def prepare_dataset(self, recipe: Recipe, profile: ExperimentProfile) -> list[str]:
        """List dataset evidence already present in the recipe and profile."""
        self.last_note = ""
        lines: list[str] = []
        for command in recipe.data or []:
            text = str(command).strip()
            if text:
                lines.append(f"recipe data: {text}")
        for key in sorted(profile.data_hints or {}):
            value = str(profile.data_hints[key]).strip()
            if value:
                lines.append(f"profile data hint ({key}): {value}")
        for dataset in profile.datasets or []:
            text = str(dataset).strip()
            if text:
                lines.append(f"profile dataset: {text}")
        if not lines:
            self._record_note(f"{MANUAL_NOTE}: no dataset evidence in recipe or profile")
        return lines

    def build_environment(self, recipe: Recipe, profile: ExperimentProfile) -> list[str]:
        """List dependency evidence already declared by the recipe or detected."""
        self.last_note = ""
        lines: list[str] = []
        for command in recipe.install or []:
            text = str(command).strip()
            if text:
                lines.append(f"recipe install: {text}")
        for note in profile.notes or []:
            text = str(note).strip()
            if text.startswith("repository dependency cue") or text.startswith(
                "repository path cue"
            ):
                lines.append(f"detected manifest evidence: {text}")
        if not lines:
            self._record_note(f"{MANUAL_NOTE}: no dependency evidence in recipe or profile")
        return lines

    def _metric_key(self, raw: str) -> str | None:
        """Canonicalise a result key without rejecting domain-specific metrics."""
        text = str(raw or "").strip()
        if not text:
            return None
        compact = _compact(text)
        if not compact:
            return None
        mapped = self.RESULT_METRICS.get(text.lower()) or self.RESULT_METRICS.get(compact)
        if mapped:
            return mapped
        canonical, _, supported = normalize_metric(text)
        if supported and canonical:
            return canonical
        mapped = metric_canonical(text)
        if mapped:
            return "auroc" if mapped == "auc" else mapped
        return compact if compact in self.RESULT_METRICS else None

    def _canonical_result_metric(self, raw: str) -> str | None:
        """Return a metric key this adapter is allowed to report."""
        key = self._metric_key(raw)
        if not key:
            return None
        supported = set(self.RESULT_METRICS.values()) | SUPPORTED_METRICS
        return key if key in supported else None

    @staticmethod
    def _coerce_number(value: Any) -> float | None:
        """Read a real numeric value; percentages keep their written scale."""
        if isinstance(value, bool):
            return None
        if isinstance(value, (int, float)):
            number = float(value)
            return number if math.isfinite(number) else None
        if isinstance(value, str):
            match = _NUMBER_RE.match(value.strip().replace(",", ""))
            if not match:
                return None
            number = float(match.group(1))
            return number if math.isfinite(number) else None
        return None

    def _read_json_numbers(self, value: Any, out: dict[str, float]) -> None:
        if isinstance(value, Mapping):
            for key, item in value.items():
                metric = self._metric_key(str(key))
                number = self._coerce_number(item)
                if metric and number is not None:
                    out.setdefault(metric, number)
                else:
                    self._read_json_numbers(item, out)
        elif isinstance(value, (list, tuple)):
            for item in value:
                self._read_json_numbers(item, out)

    @staticmethod
    def _result_files(workdir: Path, patterns: Sequence[str]) -> list[Path]:
        found: list[Path] = []
        seen: set[Path] = set()
        for pattern in patterns:
            try:
                candidates = sorted(workdir.rglob(pattern), key=lambda path: str(path))
            except (OSError, ValueError):
                continue
            for path in candidates:
                if path in seen or not path.is_file():
                    continue
                seen.add(path)
                found.append(path)
                if len(found) >= _MAX_RESULT_FILES:
                    return found
        return found

    @staticmethod
    def _read_result_text(path: Path) -> str:
        try:
            if path.stat().st_size > _MAX_RESULT_BYTES:
                return ""
            return path.read_text(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            return ""

    def _log_patterns(self, recipe: Recipe) -> list[tuple[str, re.Pattern[str]]]:
        aliases: set[str] = set()
        if recipe.metric:
            aliases.add(str(recipe.metric))
        aliases.update(self.RESULT_METRICS)
        for spellings in _SUPPORTED_ALIASES.values():
            aliases.update(spellings)
        for spellings in METRIC_SYNONYMS.values():
            aliases.update(a for a in spellings if len(a) >= 3)
        patterns: list[tuple[str, re.Pattern[str]]] = []
        for alias in sorted(aliases, key=lambda text: (-len(text), text)):
            metric = self._metric_key(alias)
            if not metric:
                continue
            escaped = re.escape(alias.strip())
            if not escaped:
                continue
            patterns.append(
                (
                    metric,
                    re.compile(
                        rf"(?<![A-Za-z0-9_]){escaped}\s*(?::|=|\bis\b|\bof\b)?\s*"
                        rf"({_NUMBER_PATTERN})\s*(%?)",
                        re.IGNORECASE,
                    ),
                )
            )
        return patterns

    def collect_metrics(self, workdir: Path, recipe: Recipe) -> dict[str, float]:
        """Read numbers from existing artifacts; never manufacture a result."""
        self.last_note = ""
        root = Path(workdir)
        if not root.is_dir():
            self._record_note(f"{MANUAL_NOTE}: no result directory at {root}")
            return {}
        collected: dict[str, float] = {}
        log_collected: dict[str, float] = {}
        tiers: tuple[tuple[str, ...], ...] = (
            ("metrics.json",),
            ("results.json",),
            tuple(self.RESULT_FILES) + ("*.jsonl",),
            ("*.log", "*.out"),
        )
        for tier, patterns in enumerate(tiers):
            for path in self._result_files(root, patterns):
                text = self._read_result_text(path)
                if not text:
                    continue
                if tier < 3:
                    payloads: list[Any] = []
                    if path.suffix.lower() == ".jsonl":
                        for line in text.splitlines():
                            line = line.strip()
                            if not line:
                                continue
                            try:
                                payloads.append(json.loads(line))
                            except ValueError:
                                continue
                    else:
                        try:
                            payloads.append(json.loads(text))
                        except ValueError:
                            continue
                    for payload in payloads:
                        self._read_json_numbers(payload, collected)
                else:
                    for metric, pattern in self._log_patterns(recipe):
                        matches = list(pattern.finditer(text))
                        if not matches:
                            continue
                        match = matches[-1]
                        number = self._coerce_number(match.group(1))
                        if number is not None:
                            # A log summary is later than earlier progress lines,
                            # but a structured result file still wins.
                            log_collected[metric] = number
        for metric, number in log_collected.items():
            collected.setdefault(metric, number)
        if not collected:
            self._record_note(f"{MANUAL_NOTE}: no numeric result artifact found under {root}")
        return collected

    def _normalise_metric_value(self, metric: str, value: float) -> float:
        """Put percentage-style values on the 0..1 scale used by the paper."""
        # R^2 can be arbitrarily negative on poor fits and is not a percentage.
        if metric == "r2":
            return value
        if metric in self.FRACTION_METRICS and abs(value) > 1.5:
            return value / 100.0
        return value

    def evaluate_artifacts(
        self, workdir: Path, recipe: Recipe, profile: ExperimentProfile
    ) -> dict[str, float]:
        """Normalize metrics found in result artifacts for this domain."""
        raw = self.collect_metrics(workdir, recipe)
        evaluated: dict[str, float] = {}
        for key, value in raw.items():
            canonical = self._canonical_result_metric(key)
            if canonical:
                evaluated[canonical] = self._normalise_metric_value(canonical, value)
        if not evaluated:
            self._record_note(
                f"{MANUAL_NOTE}: no supported metric in result artifacts for {profile.domain}"
            )
        return evaluated

    def compare(
        self,
        paper_value: float,
        measured: float,
        metric: str,
        *,
        tolerance_abs: float = 0.5,
        tolerance_rel: float = 0.01,
    ) -> dict[str, float | str]:
        """Compare two values with the correct direction for the metric."""
        canonical = self._canonical_result_metric(metric) or self._metric_key(metric) or str(metric)
        direction = (
            "lower_is_better" if canonical in self.LOWER_IS_BETTER else "higher_is_better"
        )
        try:
            paper = float(paper_value)
            actual = float(measured)
        except (TypeError, ValueError):
            self._record_note(f"{MANUAL_NOTE}: compare needs numeric paper/measured values")
            return {
                "abs_delta": math.inf,
                "rel_delta": math.inf,
                "direction": direction,
                "status": "MISMATCH",
            }
        if not math.isfinite(paper) or not math.isfinite(actual):
            self._record_note(f"{MANUAL_NOTE}: compare needs finite paper/measured values")
            return {
                "abs_delta": math.inf,
                "rel_delta": math.inf,
                "direction": direction,
                "status": "MISMATCH",
            }
        paper_pts = to_points(paper, paper)
        measured_pts = to_points(actual, paper)
        abs_delta = abs(measured_pts - paper_pts)
        rel_delta = abs_delta / max(abs(paper_pts), 1e-9)
        if abs_delta <= tolerance_abs or rel_delta <= tolerance_rel:
            status = "MATCH"
        elif abs_delta <= 2 * tolerance_abs:
            status = "CLOSE"
        else:
            status = "MISMATCH"
        return {
            "abs_delta": round(abs_delta, 6),
            "rel_delta": round(rel_delta, 6),
            "direction": direction,
            "status": status,
        }


class GenericAdapter(DomainAdapter):
    """Fallback adapter: it reports uncertainty and changes nothing on its own."""

    name = GENERIC

    def identify(self, doc: PaperDoc, scan: RepoScan) -> ExperimentProfile:
        return self._identify(doc, scan)
