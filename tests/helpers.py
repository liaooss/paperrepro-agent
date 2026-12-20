"""Shared helpers for the test suite."""

from __future__ import annotations

import atexit
import shutil
import sys
import tempfile
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
IS_WINDOWS = sys.platform.startswith("win")
DEMO_PAPER = ROOT / "examples" / "demo" / "paper.md"
DEMO_REPO = ROOT / "examples" / "demo" / "code"
TEX_PAPER = Path(__file__).resolve().parent / "fixtures" / "sample.tex"

if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


# Fixtures create many throw-away directories; some callers forget to remove
# them. Register every one and sweep at interpreter exit so repeated test runs
# never leave hundreds of stale paperrepro-* directories in the working tree.
_TEMP_DIRS: set[Path] = set()


def _register_temp(path: Path) -> Path:
    _TEMP_DIRS.add(path)
    return path


def _sweep_temp_dirs() -> None:
    for path in list(_TEMP_DIRS):
        shutil.rmtree(path, ignore_errors=True)
    _TEMP_DIRS.clear()


atexit.register(_sweep_temp_dirs)


def make_repo(files: dict[str, str]) -> Path:
    """Create a throw-away repository whose keys are relative posix paths."""
    tmp = _register_temp(Path(tempfile.mkdtemp(prefix="paperrepro-test-")))
    for rel, content in files.items():
        target = tmp / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(textwrap.dedent(content).lstrip("\n"), encoding="utf-8")
    return tmp


def cleanup(path: Path) -> None:
    shutil.rmtree(path, ignore_errors=True)
    _TEMP_DIRS.discard(path)


def _write_paper(text: str, suffix: str = ".md") -> Path:
    """Write a paper body to a throw-away file (name kept short for readability)."""
    tmp = _register_temp(Path(tempfile.mkdtemp(prefix="paperrepro-paper-")))
    path = tmp / ("paper" + suffix)
    path.write_text(textwrap.dedent(text), encoding="utf-8")
    return path
