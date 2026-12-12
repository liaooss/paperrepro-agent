"""Evidence-grounded domain adapters for reproducibility experiments."""

from __future__ import annotations

from .base import (
    MANUAL_NOTE,
    SUPPORTED_METRICS,
    DomainAdapter,
    ExperimentProfile,
    GenericAdapter,
)
from .computer_vision import ComputerVisionAdapter
from .graph_learning import GraphLearningAdapter
from .nlp import NLPAdapter
from .registry import detect_domain, get_adapter, list_adapters, resolve_domain
from .scientific_ml import ScientificMLAdapter
from .time_series import TimeSeriesAdapter

__all__ = [
    "ComputerVisionAdapter",
    "DomainAdapter",
    "ExperimentProfile",
    "GenericAdapter",
    "GraphLearningAdapter",
    "MANUAL_NOTE",
    "NLPAdapter",
    "SUPPORTED_METRICS",
    "ScientificMLAdapter",
    "TimeSeriesAdapter",
    "detect_domain",
    "get_adapter",
    "list_adapters",
    "resolve_domain",
]
