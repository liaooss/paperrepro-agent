"""Classify a failure log without inventing a cause.

The execution runner has a small taxonomy used for status reporting.  This
module keeps every one of those kinds and adds three import/parse-time kinds
that need different treatment by the repair engine: ``API_RENAME``,
``SYNTAX_ERROR`` and ``MISSING_MODULE``.

Every positive diagnosis quotes one line of the original text as evidence.
Unrecognised text is ``COMMAND_FAILED`` with empty evidence, matching the
runner's convention.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from paperrepro.execute.runner import classify_failure

__all__ = ["Diagnosis", "classify", "import_error_symbols"]


@dataclass
class Diagnosis:
    kind: str
    reason: str
    evidence: str
    suggested_strategy: str


# Ordered: specific import-time failures must win over generic text such as a
# trailing "ImportError" line or an unrelated "No such file" elsewhere in the
# traceback.
_PATTERNS: tuple[tuple[str, str, str, str], ...] = (
    (
        "API_RENAME",
        r"cannot\s+import\s+name",
        "the traceback names a symbol that is absent from the module it was imported from",
        "api_rename",
    ),
    (
        "SYNTAX_ERROR",
        r"(?:SyntaxError|IndentationError|TabError):|\binvalid syntax\b|\bunexpected indent\b",
        "Python cannot parse the source file named in the traceback",
        "manual_review",
    ),
    (
        "MISSING_MODULE",
        r"(?:ModuleNotFoundError|ImportError):\s*No module named",
        "a module named in the traceback is not available in this environment",
        "review_dependencies",
    ),
    (
        "TIMEOUT",
        r"stopped after \d+ min \(limit\)|TimeoutExpired|timed out|TimeoutError",
        "the command exceeded its recorded time budget",
        "review_timeout",
    ),
    (
        "NO_METRIC_PARSED",
        r"printed no value matching the recipe|no metric parsed",
        "the evaluation finished but produced no value matching the recipe",
        "review_output",
    ),
    (
        "BACKEND_UNAVAILABLE",
        r"BackendError|unknown backend|backend[^\n]{0,40}unavailable",
        "the requested execution backend could not be constructed",
        "review_backend",
    ),
)

_STRATEGIES: dict[str, str] = {
    "ENV_CONFLICT": "unpin",
    "MISSING_WEIGHTS": "review_weights",
    "DATA_UNAVAILABLE": "review_data",
    "PERMISSION_DENIED": "review_permissions",
    "OOM": "review_resources",
    "NETWORK": "review_network",
    "COMMAND_FAILED": "manual_review",
}

_IMPORT_ERROR = re.compile(
    r"cannot\s+import\s+name\s+['\"]?([A-Za-z_]\w*)['\"]?"
    r"(?:\s+from\s+['\"]?([A-Za-z_][\w.]*)['\"]?)?"
)


def _line_of(text: str, match: re.Match[str]) -> str:
    """Return the complete original line containing ``match``."""
    start = text.rfind("\n", 0, match.start()) + 1
    end = text.find("\n", match.end())
    if end == -1:
        end = len(text)
    return text[start:end].strip()


def import_error_symbols(diagnosis: Diagnosis) -> tuple[str, str] | None:
    """Extract ``(old_symbol, module)`` from an API_RENAME diagnosis.

    Returns ``None`` when the traceback did not name both.  The module may be
    empty: some Python versions only print ``cannot import name X``.
    """
    if diagnosis.kind != "API_RENAME":
        return None
    for source in (diagnosis.reason, diagnosis.evidence):
        match = _IMPORT_ERROR.search(source or "")
        if match:
            return match.group(1), match.group(2) or ""
    return None


def classify(text: str) -> Diagnosis:
    """Classify ``text`` and keep one original line as evidence."""
    text = text or ""
    for kind, pattern, reason, strategy in _PATTERNS:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            line = _line_of(text, match)
            detail = f"{reason}: {line}" if line else reason
            return Diagnosis(kind, detail, line, strategy)

    kind, line = classify_failure(text)
    if kind != "COMMAND_FAILED" or line:
        return Diagnosis(
            kind=kind,
            reason=f"the traceback matches the runner's {kind} pattern",
            evidence=line,
            suggested_strategy=_STRATEGIES.get(kind, "manual_review"),
        )
    return Diagnosis("COMMAND_FAILED", "no recognised failure pattern in the log", "", "manual_review")
