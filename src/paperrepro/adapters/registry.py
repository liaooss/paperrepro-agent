"""In-memory registry and conservative domain detection."""

from __future__ import annotations

from ..models import PaperDoc, RepoScan
from .base import GENERIC, DomainAdapter, GenericAdapter
from .computer_vision import ComputerVisionAdapter
from .graph_learning import GraphLearningAdapter
from .nlp import NLPAdapter
from .scientific_ml import ScientificMLAdapter
from .time_series import TimeSeriesAdapter

_MIN_CONFIDENCE = 0.38
_MIN_MARGIN = 0.03

_ADAPTERS: dict[str, DomainAdapter] = {
    adapter.name: adapter
    for adapter in (
        ComputerVisionAdapter(),
        GraphLearningAdapter(),
        NLPAdapter(),
        ScientificMLAdapter(),
        TimeSeriesAdapter(),
    )
}
_GENERIC_ADAPTER = GenericAdapter()

_ALIASES: dict[str, str] = {
    "cv": "computer_vision",
    "vision": "computer_vision",
    "text": "nlp",
    "ts": "time_series",
    "graph": "graph_learning",
    "gnn": "graph_learning",
    "sci_ml": "scientific_ml",
    "scientific": "scientific_ml",
    "sci": "scientific_ml",
}


def list_adapters() -> list[str]:
    """Return the canonical adapter names, sorted for stable output."""
    return sorted(_ADAPTERS)


def resolve_domain(name: str) -> str:
    """Normalise a user-supplied domain (canonical name or alias) to a key.

    Returns ``"off"``/``"auto"`` unchanged. Unknown names are returned as-is so
    the caller can raise its own actionable error listing the valid options.
    """
    key = (name or "").strip().lower().replace("-", "_")
    if key in {"off", "auto", GENERIC}:
        return key
    return _ALIASES.get(key, key)


def get_adapter(name: str) -> DomainAdapter:
    """Return a registered adapter by canonical name or a small alias."""
    key = resolve_domain(name)
    if key == GENERIC:
        return _GENERIC_ADAPTER
    try:
        return _ADAPTERS[key]
    except KeyError as exc:
        raise KeyError(
            f"unknown adapter '{name}'; available: {', '.join(list_adapters())}"
        ) from exc


def detect_domain(doc: PaperDoc, scan: RepoScan) -> str:
    """Return the best-supported domain, or ``"generic"`` when unsure."""
    ranked = sorted(
        (
            (adapter.identify(doc, scan).confidence, adapter.name)
            for adapter in _ADAPTERS.values()
        ),
        key=lambda item: (-item[0], item[1]),
    )
    best_confidence, best_name = ranked[0]
    second_confidence = ranked[1][0] if len(ranked) > 1 else 0.0
    if best_confidence < _MIN_CONFIDENCE:
        return GENERIC
    if best_confidence - second_confidence < _MIN_MARGIN:
        return GENERIC
    return best_name


__all__ = ["detect_domain", "get_adapter", "list_adapters"]
