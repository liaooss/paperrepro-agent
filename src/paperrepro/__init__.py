"""paperrepro - evidence-traceable reproducibility assessment.

Given a paper and the repository that claims to implement it, paperrepro builds a
ledger of quantitative claims, links every claim to concrete code evidence, runs
deterministic risk rules, and reports a graded verdict (R0 through R3) in which
every sentence can be traced back to a page, a table, or a ``path:line``.

The public entry point is :func:`assess`; the command line wrapper lives in
:mod:`paperrepro.cli`.
"""

from __future__ import annotations

from .adapters import detect_domain, get_adapter, list_adapters
from .agents import AgentRegistry, AgentResult, default_registry
from .api import Assessment, assess
from .diagnosis import classify
from .evaluation import evaluate, render_evaluation_markdown
from .execute.queue import QueueJob, TaskQueue
from .orchestrator import Orchestrator, TaskStore, TaskStatus
from .version import __version__

__all__ = [
    "AgentRegistry",
    "AgentResult",
    "Assessment",
    "Orchestrator",
    "QueueJob",
    "TaskQueue",
    "TaskStatus",
    "TaskStore",
    "assess",
    "classify",
    "default_registry",
    "detect_domain",
    "evaluate",
    "get_adapter",
    "list_adapters",
    "render_evaluation_markdown",
    "__version__",
]
