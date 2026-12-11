"""Conservative root-cause analysis over a failure log and its checkout.

The only cause this module asserts from repository evidence is an import-time
API rename: the traceback names a symbol and module, and the checked-out
Python source contains that exact import.  Everything else is reported at the
confidence the log itself supports; no dependency, weight or hyperparameter
failure is inferred from a vague string.
"""

from __future__ import annotations

import os
from pathlib import Path

from .classifier import Diagnosis, classify, import_error_symbols

__all__ = ["find_root_cause"]

_SKIP_DIRS = {"__pycache__", ".git", ".paperrepro", ".paperrepro-venv", "out", "repairs", "runs"}


def _python_files(checkout: Path) -> list[Path]:
    files: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(checkout):
        dirnames[:] = sorted(
            d for d in dirnames if d not in _SKIP_DIRS and not d.startswith(".")
        )
        for name in sorted(filenames):
            if name.endswith(".py"):
                files.append(Path(dirpath) / name)
            if len(files) >= 2000:
                return files
    return files


def find_root_cause(text: str, checkout: Path) -> Diagnosis:
    """Return the strongest cause supported by ``text`` and ``checkout``."""
    diagnosis = classify(text)
    if diagnosis.kind != "API_RENAME":
        return diagnosis

    symbols = import_error_symbols(diagnosis)
    if symbols is None or not symbols[1]:
        return Diagnosis(
            kind="COMMAND_FAILED",
            reason="the traceback mentions an import mismatch but does not name a module",
            evidence=diagnosis.evidence,
            suggested_strategy="manual_review",
        )

    old, module = symbols
    needle_import = f"from {module} import {old}"
    needle_qualified = f"{module}.{old}"
    for path in _python_files(Path(checkout)):
        try:
            source = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if needle_import in source or needle_qualified in source:
            rel = path.relative_to(Path(checkout)).as_posix()
            return Diagnosis(
                kind="API_RENAME",
                reason=f"{rel} imports {old} from {module}, matching the traceback",
                evidence=diagnosis.evidence,
                suggested_strategy="api_rename",
            )

    return Diagnosis(
        kind="COMMAND_FAILED",
        reason=f"no import of {old} from {module} was found in the checkout",
        evidence=diagnosis.evidence,
        suggested_strategy="manual_review",
    )
