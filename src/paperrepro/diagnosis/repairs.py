"""Bounded API-rename patches.

A rename is repaired only when all three facts are present: (1) the traceback
names an old symbol and its module, (2) the pair appears verbatim in a checked,
small symbol map, and (3) the checkout contains that exact import text.  No
string similarity, no fuzzy import rewriting, and no edits to model code,
losses or training parameters.
"""

from __future__ import annotations

import difflib
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

from .classifier import Diagnosis, import_error_symbols

__all__ = ["Patch", "propose_api_rename", "validate_patch"]

_SKIP_DIRS = {"__pycache__", ".git", ".paperrepro", ".paperrepro-venv", "out", "repairs", "runs"}


@dataclass
class Patch:
    path: str
    unified_diff: str
    old_text: str
    new_text: str
    reason: str
    patch_path: str = ""
    backup_path: str = ""

    def to_dict(self) -> dict[str, str]:
        return {
            "path": self.path,
            "unified_diff": self.unified_diff,
            "old_text": self.old_text,
            "new_text": self.new_text,
            "reason": self.reason,
            "patch_path": self.patch_path,
            "backup_path": self.backup_path,
        }


def _load_symbol_map() -> dict:
    """Load the reviewed map shipped next to this module."""
    path = Path(__file__).with_name("symbol_maps.json")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"entries": []}
    return payload if isinstance(payload, dict) else {"entries": []}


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


def _rewrite(text: str, module: str, old: str, new_module: str, new_symbol: str) -> tuple[str, int]:
    """Replace exact import text for one reviewed symbol; never touch call sites."""
    from_import = re.compile(
        rf"(?m)^(?P<indent>[ \t]*)from\s+{re.escape(module)}\s+import\s+"
        rf"{re.escape(old)}(?P<alias>\s+as\s+\w+)?(?P<comment>\s*\#.*)?\s*$"
    )

    def replace(match: re.Match[str]) -> str:
        alias = match.group("alias") or ""
        comment = match.group("comment") or ""
        return f"{match.group('indent')}from {new_module} import {new_symbol}{alias}{comment}"

    rewritten, imports = from_import.subn(replace, text)

    qualified = re.compile(
        r"(?<![\w.])" + re.escape(module) + r"\." + re.escape(old) + r"(?![\w.])"
    )
    rewritten, dotted = qualified.subn(f"{new_module}.{new_symbol}", rewritten)
    return rewritten, imports + dotted


def propose_api_rename(
    checkout: Path, diagnosis: Diagnosis, patch_dir: Path | None = None
) -> Patch | None:
    """Create (but do not apply) a patch for a confirmed API relocation."""
    symbols = import_error_symbols(diagnosis)
    if symbols is None:
        return None
    old, module = symbols
    if not old or not module:
        return None

    entry = None
    for candidate in _load_symbol_map().get("entries", []):
        if not isinstance(candidate, dict):
            continue
        if candidate.get("module") == module and candidate.get("old") == old:
            new = candidate.get("new")
            new_module = candidate.get("new_module", module)
            if isinstance(new, str) and new and isinstance(new_module, str) and new_module:
                entry = (new, new_module)
            break
    if entry is None:
        return None
    new_symbol, new_module = entry

    root = Path(checkout).resolve()
    for path in _python_files(root):
        try:
            old_text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        new_text, hits = _rewrite(old_text, module, old, new_module, new_symbol)
        if hits == 0 or new_text == old_text:
            continue

        rel = path.relative_to(root).as_posix()
        try:
            compile(new_text.replace("\r\n", "\n"), str(path), "exec")
        except (SyntaxError, ValueError, TypeError):
            continue
        diff = "".join(
            difflib.unified_diff(
                old_text.splitlines(keepends=True),
                new_text.splitlines(keepends=True),
                fromfile=f"a/{rel}",
                tofile=f"b/{rel}",
            )
        )
        if not diff or "+++ b/" not in diff:
            continue

        store = Path(patch_dir) if patch_dir is not None else root.parent / f"{root.name}-repairs"
        store.mkdir(parents=True, exist_ok=True)
        patch_file = store / f"api-rename-{old}.diff"
        backup = store / "backup" / rel
        backup.parent.mkdir(parents=True, exist_ok=True)
        # Preserve the true original if a previous attempt already backed up this file.
        if not backup.exists():
            with backup.open("w", encoding="utf-8", newline="") as fh:
                fh.write(old_text)
        patch_file.write_text(diff, encoding="utf-8")

        return Patch(
            path=rel,
            unified_diff=diff,
            old_text=old_text,
            new_text=new_text,
            reason=f"reviewed rename: {module}.{old} -> {new_module}.{new_symbol} in {rel}",
            patch_path=str(patch_file),
            backup_path=str(backup),
        )
    return None


def validate_patch(checkout: Path, patch: Patch) -> bool:
    """Check a patch with stdlib syntax compilation; never run the project."""
    if not patch.old_text or patch.new_text == patch.old_text:
        return False
    if "+++ b/" not in patch.unified_diff:
        return False
    try:
        root = Path(checkout).resolve()
        target = (root / patch.path).resolve()
        target.relative_to(root)
    except (ValueError, OSError):
        return False
    if not target.is_file():
        return False
    try:
        current = target.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return False
    # The caller applies the patch immediately before the next attempt, so
    # either the pre- or post-application state is acceptable here.
    if current not in (patch.old_text, patch.new_text):
        return False
    try:
        compile(patch.new_text, str(target), "exec")
    except (SyntaxError, ValueError, TypeError):
        return False
    return True
