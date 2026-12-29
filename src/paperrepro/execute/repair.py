"""Bounded repair: fix the environment, never the science.

Research releases fail for mundane reasons: a dependency pinned to a version that
no longer has wheels, a directory the script expects to exist. Those are worth a
bounded, recorded attempt. Changing a model, a loss or a hyperparameter is not -
that would no longer be the paper's method.

Every attempt is a separate run with its own artifacts and its own status, and
every source edit is kept as a patch next to the run, so a repaired run can
never be mistaken for the original.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from ..diagnosis.classifier import Diagnosis, classify
from ..diagnosis.repairs import propose_api_rename, validate_patch
from ..diagnosis.root_cause import find_root_cause
from .recipe import Recipe
from .runner import RunResult, execute_recipe

__all__ = ["RepairAction", "RepairPolicy", "plan_repair", "run_with_repair", "MAX_ATTEMPTS"]

MAX_ATTEMPTS = 2

# Only failures about the environment, a missing directory, a missing module,
# a timeout or a reviewed API relocation. Model, loss and training-parameter
# changes are never repairable: a repaired run must still be the paper's method.
_REPAIRABLE = {
    "ENV_CONFLICT",
    "COMMAND_FAILED",
    "API_RENAME",
    "MISSING_MODULE",
    "TIMEOUT",
}

# Well-known import-name -> distribution-name mappings. Unknown modules fall
# back to the import name, which pip resolves in most cases.
_MODULE_TO_PACKAGE = {
    "sklearn": "scikit-learn",
    "cv2": "opencv-python",
    "yaml": "PyYAML",
    "PIL": "Pillow",
    "torchvision": "torchvision",
    "scipy": "scipy",
    "numpy": "numpy",
    "pandas": "pandas",
    "matplotlib": "matplotlib",
    "tqdm": "tqdm",
    "requests": "requests",
    "bs4": "beautifulsoup4",
    "skimage": "scikit-image",
    "Crypto": "pycryptodome",
    "h5py": "h5py",
    "tensorboard": "tensorboard",
    "seaborn": "seaborn",
    "statsmodels": "statsmodels",
    "transformers": "transformers",
    "jax": "jax",
}

_MISSING_MODULE = re.compile(
    r"No module named\s+['\"]*(?P<module>[A-Za-z_][\w.]*)"
)

_NO_MATCHING = re.compile(
    r"(?:No matching distribution found for|"
    r"Could not find a version that satisfies the requirement)\s+"
    r"([A-Za-z0-9_.\-]+)==([^\s;,)]+)"
)
_MISSING_PATH = re.compile(
    r"(?:No such file or directory|FileNotFoundError)[^\n]{0,40}?['\"]([^'\"]+)['\"]"
)
_TIMEOUT_HINT = re.compile(r"timed out|timeout", re.IGNORECASE)
# A bare "Collecting setuptools-scm" in a successful install log is not a
# failure. Require an error context or one of the specific metadata errors.
_NO_VCS_METADATA = re.compile(
    r"(?:error|failed)[^\n]{0,160}setuptools[-_]scm"
    r"|setuptools[-_]scm[^\n]{0,160}(?:error|failed|unable)"
    r"|unable to detect version"
    r"|doesn't contain the necessary metadata"
    r"|don't contain the necessary metadata",
    re.IGNORECASE,
)


@dataclass
class RepairPolicy:
    """What may be changed, and how many times."""

    enabled: bool = True
    max_attempts: int = MAX_ATTEMPTS
    allow_unpin: bool = True
    allow_mkdir: bool = True
    allow_api_rename: bool = True
    allow_install: bool = True
    allow_timeout: bool = True


@dataclass
class RepairAction:
    attempt: int
    failure: str
    strategy: str
    detail: str
    patch_path: str = ""
    backup_path: str = ""
    rel_path: str = ""
    # Environment-only recipe changes: install/timeout/env. Never touches
    # metric, eval_cmd, data or any model/training parameter.
    recipe_patch: dict = field(default_factory=dict)
    ok: bool = False

    def to_dict(self) -> dict:
        return {
            "attempt": self.attempt,
            "failure": self.failure,
            "strategy": self.strategy,
            "detail": self.detail,
            "patch_path": self.patch_path,
            "backup_path": self.backup_path,
            "rel_path": self.rel_path,
            "recipe_patch": dict(self.recipe_patch),
            "ok": self.ok,
        }


def _requirements_files(workdir: Path) -> list[Path]:
    return sorted(p for p in workdir.glob("**/requirements*.txt") if ".paperrepro" not in str(p))


def _unpin(workdir: Path, package: str, version: str, patch_dir: Path) -> RepairAction | None:
    """Drop a `==version` pin that no longer resolves, keeping the old line as a patch."""
    target_line = f"{package}=={version}".lower().replace("_", "-")
    for path in _requirements_files(workdir):
        try:
            with path.open("r", encoding="utf-8", errors="replace", newline="") as fh:
                text = fh.read()
        except OSError:
            continue
        raw_lines = text.splitlines(keepends=True)
        for idx, raw_line in enumerate(raw_lines):
            ending = ""
            if raw_line.endswith("\r\n"):
                ending, line = "\r\n", raw_line[:-2]
            elif raw_line.endswith("\n"):
                ending, line = "\n", raw_line[:-1]
            else:
                line = raw_line
            core = line.split("#", 1)[0].split(";", 1)[0].strip()
            norm = core.replace(" ", "").lower().replace("_", "-")
            if norm != target_line:
                continue
            raw_lines[idx] = f"{package}{ending}"
            new_text = "".join(raw_lines)
            patch_dir.mkdir(parents=True, exist_ok=True)
            rel = path.relative_to(workdir).as_posix()
            patch = patch_dir / f"unpin-{package.lower()}.diff"
            backup = patch_dir / "backup" / rel
            backup.parent.mkdir(parents=True, exist_ok=True)
            if not backup.exists():
                with backup.open("w", encoding="utf-8", newline="") as fh:
                    fh.write(text)
            patch.write_text(
                f"--- a/{rel}\n+++ b/{rel}\n-{line}\n+{package}\n", encoding="utf-8"
            )
            with path.open("w", encoding="utf-8", newline="") as fh:
                fh.write(new_text)
            return RepairAction(
                attempt=0,
                failure="ENV_CONFLICT",
                strategy="unpin",
                detail=f"{rel}: '{package}=={version}' -> '{package}' (the pinned wheel no longer exists)",
                patch_path=str(patch),
                backup_path=str(backup),
                rel_path=rel,
            )
    return None


def _mkdir(workdir: Path, missing: str, patch_dir: Path) -> RepairAction | None:
    """Create a directory the script expects, but only inside the checkout.

    The error usually names a file inside a directory that does not exist
    (``results/out.txt``), so the directory to create is the parent when the
    path carries a suffix.
    """
    candidate = Path(missing)
    if not candidate.is_absolute():
        candidate = workdir / candidate
    target = candidate.parent if candidate.suffix else candidate
    try:
        resolved = target.resolve()
        resolved.relative_to(workdir.resolve())
    except (ValueError, OSError):
        return None  # outside the checkout: never touch it
    if resolved.exists():
        return None
    try:
        resolved.mkdir(parents=True, exist_ok=True)
    except OSError:
        return None
    return RepairAction(
        attempt=0,
        failure="COMMAND_FAILED",
        strategy="mkdir",
        detail=f"created {resolved.relative_to(workdir.resolve())} (expected by the release)",
    )


def _failure_text(run: RunResult) -> str:
    # Successful commands often mention setuptools-scm or other packages in
    # their install logs; only failed commands can justify a repair decision.
    return "\n".join(c.tail(8000) for c in run.commands if not c.ok)


def plan_repair(run: RunResult, workdir: Path, policy: RepairPolicy, patch_dir: Path) -> RepairAction | None:
    """Decide the single next repair, or ``None`` when nothing safe applies."""
    if not policy.enabled or run.status == "ok":
        return None
    text = _failure_text(run)

    # A runner-assigned kind is authoritative; only COMMAND_FAILED invites a
    # closer look at the log for the new import-time categories. NETWORK is
    # special: an application-level "operation timed out" is both a network
    # message and a timeout, and must still reach the bounded timeout repair.
    authoritative = bool(run.failure) and run.failure not in {"COMMAND_FAILED", "API_RENAME"}
    if run.failure == "NETWORK" and _TIMEOUT_HINT.search(text):
        authoritative = False
    if authoritative:
        diagnosis = Diagnosis(run.failure, "", text, "")
    elif text:
        diagnosis = classify(text)
    elif run.failure == "API_RENAME":
        diagnosis = Diagnosis("API_RENAME", "", "", "api_rename")
    else:
        diagnosis = Diagnosis("COMMAND_FAILED", "", "", "manual_review")

    if diagnosis.kind == "API_RENAME":
        if not policy.allow_api_rename:
            return None
        root = find_root_cause(text, workdir)
        if root.kind != "API_RENAME":
            return None
        patch = propose_api_rename(workdir, root, patch_dir=patch_dir)
        if patch is None or not validate_patch(workdir, patch):
            return None
        try:
            target_file = workdir / patch.path
            with target_file.open("w", encoding="utf-8", newline="") as fh:
                fh.write(patch.new_text)
        except OSError:
            return None
        return RepairAction(
            attempt=0,
            failure="API_RENAME",
            strategy="api_rename",
            detail=patch.reason,
            patch_path=patch.patch_path,
            backup_path=patch.backup_path,
            rel_path=patch.path,
        )

    if diagnosis.kind == "MISSING_MODULE" and policy.allow_install:
        match = _MISSING_MODULE.search(text)
        if match:
            module = match.group("module")
            top = module.split(".", 1)[0]
            # Never auto-install a name that looks like a missing local module
            # (or a PyPI typosquat for `utils` / `models`).
            is_local = (workdir / f"{top}.py").exists() or (workdir / top).is_dir()
            package = _MODULE_TO_PACKAGE.get(module) or _MODULE_TO_PACKAGE.get(top) or ""
            if package and not is_local and re.fullmatch(r"[A-Za-z0-9_.\-]+", package):
                return RepairAction(
                    attempt=0,
                    failure="MISSING_MODULE",
                    strategy="install_module",
                    detail=f"missing import '{module}' -> installing distribution '{package}'",
                    recipe_patch={"install": ["{pip} install " + package]},
                )

    if diagnosis.kind == "TIMEOUT" and policy.allow_timeout:
        return RepairAction(
            attempt=0,
            failure="TIMEOUT",
            strategy="extend_timeout",
            detail="evaluation exceeded the time limit; doubling the wall-clock budget for one retry",
            recipe_patch={"timeout_minutes": "double"},
        )

    if run.failure not in _REPAIRABLE:
        return None

    # A dead pin is the concrete cause; resolve it before considering a generic
    # missing-VCS-metadata workaround. Otherwise one invalid pin can be "fixed"
    # twice with an irrelevant SETUPTOOLS_SCM_PRETEND_VERSION patch.
    if run.failure == "ENV_CONFLICT" and policy.allow_unpin:
        match = _NO_MATCHING.search(text)
        if match:
            return _unpin(workdir, match.group(1), match.group(2), patch_dir)

    if run.failure in _REPAIRABLE and policy.allow_unpin and _NO_VCS_METADATA.search(text):
        return RepairAction(
            attempt=0,
            failure="ENV_CONFLICT",
            strategy="pretend_version",
            detail="source archive has no VCS metadata; declaring a neutral setuptools-scm version",
            recipe_patch={"env": {"SETUPTOOLS_SCM_PRETEND_VERSION": "0.0.0"}},
        )

    if policy.allow_mkdir:
        for match in _MISSING_PATH.finditer(text):
            action = _mkdir(workdir, match.group(1), patch_dir)
            if action:
                return action
    return None


def restore(actions: list[RepairAction], workdir: Path) -> None:
    """Put the checkout back the way the authors left it.

    A repair is evidence, not a new release: the repository must not gain an
    untracked edit just because we tried something.
    """
    seen: set[str] = set()
    for action in reversed(actions):
        if not action.backup_path:
            continue
        backup = Path(action.backup_path)
        if not backup.exists():
            continue
        if action.rel_path:
            rel = Path(action.rel_path)
        else:
            # Find the enclosing `backup/` directory rather than assuming depth 1.
            parts = backup.parts
            if "backup" not in parts:
                continue
            idx = len(parts) - 1 - parts[::-1].index("backup")
            rel = Path(*parts[idx + 1 :])
        rel_key = rel.as_posix()
        if rel_key in seen:
            continue
        seen.add(rel_key)
        target = workdir / rel
        try:
            with backup.open("r", encoding="utf-8", newline="") as src:
                original_text = src.read()
            with target.open("w", encoding="utf-8", newline="") as dst:
                dst.write(original_text)
        except OSError:
            continue


def _apply_patch(recipe: Recipe, patch: dict) -> Recipe:
    """Apply an environment-only patch, returning a new Recipe.

    Only ``install``, ``timeout_minutes`` and ``env`` may change. The evaluation
    command, metric, data steps and every model/training parameter stay
    identical to the recipe the researcher reviewed.
    """
    if not patch:
        return recipe
    fields = recipe.to_dict()
    extra = patch.get("install") or []
    if isinstance(extra, list) and extra:
        fields["install"] = list(recipe.install) + [str(cmd) for cmd in extra]
    env_patch = patch.get("env")
    if isinstance(env_patch, dict) and env_patch:
        env = dict(recipe.env or {})
        env.update({str(key): str(value) for key, value in env_patch.items()})
        fields["env"] = env
    timeout = patch.get("timeout_minutes")
    if timeout == "double":
        fields["timeout_minutes"] = min(recipe.timeout_minutes * 2, 1440)
    elif isinstance(timeout, int) and timeout > 0:
        fields["timeout_minutes"] = min(timeout, 1440)
    return Recipe.from_dict(fields)


def run_with_repair(
    recipe: Recipe,
    workdir: Path,
    out_dir: Path,
    backend_name: str = "local",
    limit_minutes: int | None = None,
    gpu: bool = False,
    policy: RepairPolicy | None = None,
) -> tuple[RunResult, list[RepairAction], RunResult | None]:
    """Run, then attempt bounded repairs. Returns (final, actions, original)."""
    policy = policy or RepairPolicy()
    original = execute_recipe(
        recipe,
        workdir=workdir,
        out_dir=out_dir / "attempt-1",
        backend_name=backend_name,
        limit_minutes=limit_minutes,
        gpu=gpu,
    )
    if original.status == "ok" or not policy.enabled:
        return original, [], None

    actions: list[RepairAction] = []
    current = original
    active = recipe
    effective_limit = limit_minutes
    try:
        for attempt in range(1, policy.max_attempts + 1):
            is_network_timeout = (
                current.failure == "NETWORK"
                and bool(_TIMEOUT_HINT.search(_failure_text(current)))
            )
            if (
                attempt > 1
                and current.status != "ok"
                and current.failure not in _REPAIRABLE
                and not is_network_timeout
            ):
                break
            action = plan_repair(current, workdir, policy, out_dir / "repairs")
            if action is None:
                break
            action.attempt = attempt
            actions.append(action)
            active = _apply_patch(active, action.recipe_patch)
            if action.strategy == "extend_timeout" and effective_limit is not None:
                effective_limit = min(effective_limit * 2, 1440)

            current = execute_recipe(
                active,
                workdir=workdir,
                out_dir=out_dir / f"attempt-{attempt + 1}",
                backend_name=backend_name,
                limit_minutes=effective_limit,
                gpu=gpu,
            )
            action.ok = current.status == "ok"
            if current.status == "ok":
                break
    finally:
        restore(actions, workdir)

    return current, actions, original
