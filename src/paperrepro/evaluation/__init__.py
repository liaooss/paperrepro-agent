"""Research-reference evaluation API.

The public surface is intentionally small: :func:`evaluate` turns an existing
run assessment into deterministic, explainable scores, and
:func:`render_evaluation_markdown` renders that result for humans.
"""

from .research import (
    DIMENSION_NAMES,
    MAX_SCORE,
    PRINCIPLES,
    RECOMMENDATIONS,
    RECOMMENDATION_LABELS,
    REPRODUCTION_STATUSES,
    Dimension,
    ResearchEvaluation,
    evaluate,
)
from .report import render_evaluation_markdown

__all__ = [
    "Dimension",
    "ResearchEvaluation",
    "evaluate",
    "render_evaluation_markdown",
    "DIMENSION_NAMES",
    "REPRODUCTION_STATUSES",
    "RECOMMENDATIONS",
    "RECOMMENDATION_LABELS",
    "PRINCIPLES",
    "MAX_SCORE",
]
