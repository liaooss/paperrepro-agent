"""Draft an execution recipe from a repository, without a human writing it.

This is the difference between "a runner" and "a planner": the recipe is
*derived* from the release's own README, entry points and manifests, and every
derivation is recorded so the analyst can see why a command was chosen.

Inference is deliberately conservative. When the evidence does not add up the
planner raises :class:`PlanError` naming what is missing, instead of inventing a
command that will fail ten minutes later.
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from ..extract.claims import extract_claims
from ..ingest.repo import read_manifest_commands
from ..models import PaperDoc, RepoScan
from ..textutil import METRIC_SYNONYMS, find_alias
from ..execute.datasets import data_steps, resolve_dataset_plan
from ..execute.recipe import Recipe

__all__ = ["infer_recipe", "PlanError"]

_EVAL_STEMS = ("evaluate", "eval", "test", "inference", "infer", "predict", "benchmark", "score")
_TRAIN_STEMS = ("train", "finetune", "fit")
_RUN_STEMS = ("main", "run", "demo", "app")

# Repository chores that happen to have a `__main__` guard.
_EXCLUDE_STEM = re.compile(
    r"^(convert|check|update|add|create|push|deprecate|extract|notify|release|sort|split|"
    r"process|format|aggregate|analyze|generate|fix|sync|merge|clean|install|download)_"
)

_PYTHON_CMD = re.compile(r"^\s*python3?\s+(?P<rest>.+)$")
_MAIN_GUARD = re.compile(r"if\s+__name__\s*==\s*['\"]__main__['\"]")
_HARD_CODED_CUDA = re.compile(
    r"torch\.device\(\s*['\"]cuda|\.cuda\(\s*\)|device\s*=\s*['\"]cuda",
    re.IGNORECASE,
)

# Content signals that distinguish a real train/eval entry point from an
# unrelated `__main__` script. Used to infer the entry point from code when the
# README and the script name give no clue (full-automatic mode).
_EXPERIMENT_IMPORTS = re.compile(
    r"\b(?:import|from)\s+(?:torch|tensorflow|keras|jax|sklearn|transformers|pandas)\b",
    re.IGNORECASE,
)
_EXPERIMENT_CALLS = re.compile(
    r"(?:\.fit\s*\(|model\.eval\s*\(|optimizer\.step\s*\(|loss\.backward\s*\(|"
    r"no_grad\s*\(|for\s+\w+\s+in\s+range\s*\([^)]*epoch|"
    r"train_loader|train_dataloader|test_loader|eval_loader|DataLoader\s*\(|"
    r"compute_metrics|evaluate\s*\()",
    re.IGNORECASE,
)
_EXPERIMENT_ARGS = re.compile(
    r"add_argument\s*\(\s*['\"](?:--)?(?:epochs|batch[-_]?size|lr|learning[-_]?rate|"
    r"data|dataset|model|seed|split|checkpoint)\b",
    re.IGNORECASE,
)


def _experiment_content_score(text: str) -> int:
    """How strongly a source file looks like a train/eval entry point (0-3)."""
    if not text:
        return 0
    score = 0
    if _EXPERIMENT_IMPORTS.search(text):
        score += 1
    if _EXPERIMENT_CALLS.search(text):
        score += 1
    if _EXPERIMENT_ARGS.search(text):
        score += 1
    return score


class PlanError(RuntimeError):
    """Raised when no defensible plan can be derived from the repository."""


def _root_manifest(path: str) -> bool:
    """True for a manifest in the release root, not a vendored subproject."""
    return Path(path).parent.as_posix() in {"", "."}


def _has_manifest(scan: RepoScan, *names: str, root_only: bool = False) -> bool:
    wanted = {name.lower() for name in names}
    for path in scan.manifests:
        rel = Path(path)
        if root_only and "/" in rel.as_posix():
            continue  # a bundled sub-project is not the release's own manifest
        if rel.name.lower() in wanted:
            return True
    return False


_PIP_LINE = re.compile(
    r"^(?:uv\s+)?pip\s+install\s+(?P<pkgs>.+)$", re.IGNORECASE
)
_PIP_BOOTSTRAP = re.compile(r"^\s*(?:uv|pip|setuptools|wheel)(?:\s|$)", re.IGNORECASE)
_HF_DOWNLOAD = re.compile(
    r"^(?:huggingface-cli|hf)\s+download\s+(?P<repo>\S+).*?"
    r"--include\s+(?P<include>\"[^\"]+\"|'[^']+'|\S+).*?"
    r"--local-dir\s+(?P<dest>\S+)",
    re.IGNORECASE,
)
_WEIGHT_FILE = re.compile(r"\.(?:pth|pt|ckpt|bin|safetensors|h5|onnx)\b", re.IGNORECASE)
# `huggingface_hub.cli` is a package without __main__; the installed console
# script points at huggingface_hub.cli.hf:main.
_HF_PYTHON = (
    '{python} -c "import sys; from huggingface_hub.cli.hf import main; sys.exit(main())"'
)


_UNSAFE_CMD = re.compile(r"[;&|`$<>\\^%!]|[\r\n]")
_SAFE_HF_REPO = re.compile(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$")
_SAFE_PATH_CHARS = re.compile(r"^[A-Za-z0-9._/\-*?]+$")


def _is_safe_rel_path(path_text: str) -> bool:
    """True for a clean relative path with no traversal or shell metacharacters."""
    if not path_text or path_text.startswith(("/", "\\")):
        return False
    if re.match(r"^[A-Za-z]:", path_text):
        return False
    norm = path_text.replace("\\", "/")
    if any(part == ".." for part in norm.split("/")):
        return False
    return not _UNSAFE_CMD.search(path_text)


def _quote_if_needed(path_text: str) -> str:
    """Keep simple paths readable; double-quote paths containing whitespace."""
    if any(ch.isspace() for ch in path_text):
        return f'"{path_text}"'
    return path_text


def _readme_pip_install(scan: RepoScan) -> str:
    """Find an explicit dependency install line in the README.

    Script-only releases often have no pyproject but do document the exact
    packages to install (e.g. ``pip install numpy torch matplotlib``). Ignore
    bootstrap lines like ``pip install uv`` and editable/requirements forms.
    """
    if not scan.readme:
        return ""
    for line in scan.readme.splitlines():
        match = _PIP_LINE.match(line.strip().strip("`"))
        if not match:
            continue
        pkgs = match.group("pkgs").strip()
        if not pkgs or pkgs.startswith(("-e", "-r", ".")) or _PIP_BOOTSTRAP.fullmatch(pkgs):
            continue
        if _UNSAFE_CMD.search(pkgs):
            continue
        return f"{{pip}} install {pkgs}"
    return ""


def _default_checkpoint_mode(scan: RepoScan) -> str:
    """Read `--mode`'s default when the entry point declares uni/multi weights."""
    for file in scan.files:
        if file.lang != "python" or not file.text:
            continue
        match = re.search(
            r"add_argument\(\s*['\"]--mode['\"][^)]*default=['\"](uni|multi)['\"]",
            file.text,
            re.DOTALL,
        )
        if match:
            return match.group(1)
    return ""


def _readme_checkpoint_downloads(scan: RepoScan, default_mode: str = "") -> list[str]:
    """Turn README Hugging Face weight downloads into recipe data steps.

    Releases often keep the code in git and the trained weights on Hugging Face.
    Without this, the evaluator reaches `main.py` and fails at checkpoint
    loading, which looks like a code failure but is really a missing asset.
    The two documented CLI spellings (``huggingface-cli`` and ``hf``) and the
    mirror prefix are normalised to the audited venv interpreter.
    """
    if not scan.readme:
        return []
    candidates: list[tuple[str, str, bool]] = []
    seen: set[str] = set()
    for raw in scan.readme.splitlines():
        line = raw.strip().strip("`").rstrip("\\").strip()
        if line.lower().startswith("hf_endpoint=") and "\\" in line:
            line = line.split("\\", 1)[1].strip()
        match = _HF_DOWNLOAD.match(line)
        if not match:
            continue
        hf_repo = match.group("repo").strip("\"'")
        if not _SAFE_HF_REPO.fullmatch(hf_repo):
            continue
        include = match.group("include").strip("\"'")
        if not _WEIGHT_FILE.search(include):
            continue
        root = match.group("dest").strip("\"'")
        if not _is_safe_rel_path(root) or not _SAFE_PATH_CHARS.fullmatch(root):
            continue
        if not _is_safe_rel_path(include) or not _SAFE_PATH_CHARS.fullmatch(include):
            continue
        include_path = Path(include.replace("\\", "/"))
        parent = include_path.parent.as_posix()
        # For `local_dir=.` downloads, huggingface_hub writes bookkeeping under
        # `<local_dir>/.cache/huggingface`. Pointing local_dir at the weight's
        # parent directory keeps that metadata out of a possibly read-only
        # repository root while still placing the file where the code expects.
        dest = (Path(root.replace("\\", "/")) / parent).as_posix() if parent != "." else root.replace("\\", "/")
        fetch = include_path.name
        if not _is_safe_rel_path(dest) or not _SAFE_PATH_CHARS.fullmatch(fetch):
            continue
        exists = (Path(scan.root) / dest / fetch).exists()
        command = (
            f"{_HF_PYTHON} download {hf_repo} "
            f'--include "{fetch}" --local-dir {dest}'
        )
        if command not in seen:
            seen.add(command)
            candidates.append((command, fetch.lower(), exists))
    if default_mode and len(candidates) > 1:
        matched = [item for item in candidates if default_mode in item[1]]
        if matched:
            candidates = matched
    return [command for command, _, exists in candidates if not exists]


def _install_steps(scan: RepoScan, notes: list[str]) -> list[str]:
    # Editable install must target a manifest at the repository root. A
    # pyproject.toml nested under a vendored demo points at a different project.
    if _has_manifest(scan, "pyproject.toml", "setup.py", "setup.cfg", root_only=True):
        return ["{pip} install -e ."]
    if _has_manifest(scan, "requirements.txt", root_only=True):
        notes.append("install: requirements.txt found")
        return ["{pip} install -r requirements.txt"]
    if _has_manifest(scan, "requirements-gpu.txt", root_only=True):
        notes.append("install: requirements-gpu.txt found")
        return ["{pip} install -r requirements-gpu.txt"]
    if _has_manifest(scan, "environment.yml", "environment.yaml", "conda.yml", "conda.yaml", root_only=True):
        notes.append("install: conda environment file found (use --backend conda or install manually)")
        return []
    # Script-only release: fall back to an explicit README pip command.
    readme_pip = _readme_pip_install(scan)
    if readme_pip:
        notes.append("install: dependencies taken from README pip install line")
        return [readme_pip]
    if _has_manifest(scan, "pyproject.toml", "setup.py", "setup.cfg"):
        notes.append(
            "install: dependency manifest exists only in a subdirectory; "
            "skipping editable install (the root is not a package)"
        )
        return []
    notes.append("install: no dependency manifest found; environment may be incomplete")
    return []


_SETUP_ONLY = (
    "-m venv",
    "-m pip",
    "-m pytest",
    "-m unittest",
    "-m build",
    "-m install",
    "-c ",
    "setup.py",
)


def _referenced_file(rest: str, scan: RepoScan) -> str:
    """Repository-relative path of the first token that names a file in the repo."""
    for token in rest.split():
        if token.startswith("-"):
            continue
        candidate = token.strip("'\"").replace("\\", "/")
        for f in scan.files:
            if f.path == candidate or f.path.endswith("/" + candidate):
                return f.path
    return ""


def _as_module(rest: str) -> str:
    match = re.match(r"-m\s+([A-Za-z_][\w.]*)", rest)
    return match.group(1) if match else ""


def _module_source_paths(module: str) -> list[str]:
    """Files Python may execute for ``python -m module``, in priority order."""
    rel = module.replace(".", "/")
    return [f"{rel}.py", f"{rel}/__init__.py", f"{rel}/__main__.py"]


def _module_exists(module: str, scan: RepoScan) -> bool:
    paths = set(_module_source_paths(module))
    return any(f.path in paths for f in scan.files)


def _resolve_target_source(scan: RepoScan, target: str) -> str:
    """Map a dotted module target to its source file for risk checks."""
    if not target or target.endswith(".py") or "/" in target:
        return target
    if not re.fullmatch(r"[A-Za-z_]\w*(?:\.\w+)*", target):
        return target
    for path in _module_source_paths(target):
        if any(f.path == path for f in scan.files):
            return path
    return target


def _config_driven(scan: RepoScan) -> list[tuple[str, str, str]]:
    """Entry points that take `--config`, paired with the config they expect.

    Many research repositories ship no README command but do ship a config
    directory; the training script is then `run.py --config configs/x.yaml`.
    """
    configs = [f.path for f in scan.files if f.lang == "config" and f.path.endswith((".yaml", ".yml"))]
    if not configs:
        return []
    preferred = [c for c in configs if "/config" in c.lower() or c.lower().startswith("config")]
    chosen = (preferred or configs)[0]

    found: list[tuple[str, str, str]] = []
    for f in scan.files:
        if f.lang != "python" or not f.text:
            continue
        text = f.text
        if "--config" not in text or "add_argument" not in text:
            continue
        stem = Path(f.path).stem.lower()
        if stem not in _EVAL_STEMS + _RUN_STEMS + _TRAIN_STEMS:
            continue
        if _UNSAFE_CMD.search(f.path) or _UNSAFE_CMD.search(chosen):
            continue
        found.append(
            (f"{{python}} {_quote_if_needed(f.path)} --config {_quote_if_needed(chosen)}", f.path, "config-driven")
        )
    return found


# A packaged console_script maps a command name to ``module:function``. Research
# repos increasingly ship these in pyproject.toml instead of a README command.
_SCRIPT_VALUE = re.compile(
    r"^\s*(?P<name>[\w.-]+)\s*=\s*['\"]?(?P<module>[A-Za-z_]\w*(?:\.\w+)*)\s*:",
    re.MULTILINE,
)
_MAKEFILE_TARGET = re.compile(r"(?:^|[-_])(?:run|eval|train|test|main)(?:[-_]|$)")


def _packaged_entry_commands(scan: RepoScan) -> list[tuple[str, str, str]]:
    """Entry points declared in pyproject.toml / setup.cfg / setup.py."""
    found: list[tuple[str, str, str]] = []
    for path, text in scan.manifests.items():
        if not _root_manifest(path):
            continue
        low = path.lower()
        if low.endswith(("pyproject.toml", "setup.cfg", "setup.py")):
            for match in _SCRIPT_VALUE.finditer(text):
                name = match.group("name")
                module = match.group("module")
                if _EXCLUDE_STEM.match(name.lower().replace("-", "_")):
                    continue
                if not _module_exists(module, scan):
                    continue
                target = _resolve_target_source(scan, module)
                if _experiment_content_score(_find_file_text(scan, target)) < 1:
                    continue
                found.append((f"{{python}} -m {module}", target, "package script"))
    return found


def _makefile_entry_commands(scan: RepoScan) -> list[tuple[str, str, str]]:
    """Python commands in Makefile targets named run/eval/train/test."""
    found: list[tuple[str, str, str]] = []
    for path, text in scan.manifests.items():
        if not _root_manifest(path) or Path(path).name.lower() != "makefile":
            continue
        target = ""
        for line in text.splitlines():
            stripped_rule = line.strip()
            if stripped_rule.startswith(".PHONY"):
                target = ""
                continue
            m = re.match(r"^([A-Za-z0-9_.-]+)\s*:", line)
            if m and not line.startswith("\t"):
                target = m.group(1).lower()
                continue
            if not _MAKEFILE_TARGET.search(target):
                continue
            cmd_line = line.strip().lstrip("\t").lstrip("@-")
            cmd = _PYTHON_CMD.match(cmd_line)
            if not cmd:
                continue
            rest = cmd.group("rest").strip()
            if _UNSAFE_CMD.search(rest) or rest.lower().startswith(_SETUP_ONLY):
                continue
            ref = _referenced_file(rest, scan)
            if ref and _experiment_content_score(_find_file_text(scan, ref)) >= 1:
                found.append((f"{{python}} {rest}", ref, "Makefile"))
    return found


def _candidate_commands(scan: RepoScan) -> list[tuple[str, str, str]]:
    """(command, referenced target, source) candidates, best first.

    Setup lines are rejected on purpose: a README is full of `python -m venv`
    and `python -m pytest`, and neither is "the experiment".
    """
    found: list[tuple[str, str, str]] = []

    for cmd in read_manifest_commands(scan):
        match = _PYTHON_CMD.match(cmd)
        if not match:
            continue
        rest = match.group("rest").strip()
        if _UNSAFE_CMD.search(rest):
            continue
        low = rest.lower()
        if low.startswith(_SETUP_ONLY):
            continue
        target = _referenced_file(rest, scan)
        if target:
            found.append((f"{{python}} {rest}", target, "README"))
            continue
        module = _as_module(rest)
        if module and _module_exists(module, scan):
            found.append((f"{{python}} {rest}", module, "README (module)"))

    for ref in scan.entry_points:
        path = ref.split(":")[0]
        if _EXCLUDE_STEM.match(Path(path).stem.lower()) or _UNSAFE_CMD.search(path):
            continue
        found.append((f"{{python}} {_quote_if_needed(path)}", path, "entry point"))

    # A `run.py --config configs/x.yaml` beats a bare `run.py`: it is the
    # command the release actually expects.
    config_driven = _config_driven(scan)
    configured = {item[1] for item in config_driven}
    found = [item for item in found if not (item[2] == "entry point" and item[1] in configured)]
    found.extend(config_driven)

    # Packaging metadata and Makefile targets are self-declared entry points;
    # they are stronger evidence than guessing from code content.
    found.extend(_packaged_entry_commands(scan))
    found.extend(_makefile_entry_commands(scan))

    # Full-automatic fallback: a script with an unusual name but strong
    # train/eval signals in its code is a legitimate entry point. This lets the
    # planner proceed without a hand-written recipe for unconventional repos.
    existing = {item[1] for item in found}
    existing.update(_resolve_target_source(scan, item[1]) for item in found)
    for f in scan.code_files():
        path = f.path
        if path in existing or _EXCLUDE_STEM.match(Path(path).stem.lower()):
            continue
        if _experiment_content_score(f.text) >= 2:
            found.append((f"{{python}} {path}", path, "code analysis"))
            existing.add(path)

    def rank(item: tuple[str, str, str]) -> tuple[int, int, int, int, int]:
        # A command the release writes in its README is a far stronger signal
        # than a `__main__` guard found deep in a bundled demo. Keep source
        # credibility first, then prefer eval-like names, then shallow paths.
        # "code analysis" ranks with entry points: it is a heuristic signal.
        # Within the same evidence tier, an entry that cannot be executed as a
        # script (no __main__ guard) or that insists on CUDA is a weaker bet.
        _, target, source = item
        credible = 0 if source in {
            "README", "README (module)", "config-driven", "package script", "Makefile"
        } else 1
        stem = Path(target).stem.lower()
        semantic = 9
        for idx, group in enumerate((_EVAL_STEMS, _RUN_STEMS, _TRAIN_STEMS)):
            if stem in group:
                semantic = idx
                break
        no_guard, hard_cuda = _entry_point_risks(scan, target)
        return (
            credible, semantic, int(no_guard) + int(hard_cuda),
            target.count("/"), len(target),
        )

    return sorted(found, key=rank)


def _find_file_text(scan: RepoScan, target: str) -> str:
    # A package target runs __init__.py *and* __main__.py. Inspect both so a
    # risk in either file is visible; a plain module/script maps to one file.
    texts = {f.path: f.text or "" for f in scan.files}
    # A plain script path (with or without directories) maps to one file.
    if target.endswith(".py"):
        return texts.get(target, "")
    if not re.fullmatch(r"[A-Za-z_]\w*(?:\.\w+)*", target):
        return texts.get(target, "")
    rel = target.replace(".", "/")
    parts = [texts[p] for p in (f"{rel}.py", f"{rel}/__init__.py", f"{rel}/__main__.py") if p in texts]
    if parts:
        return "\n".join(parts)
    return texts.get(_resolve_target_source(scan, target), "")


def _entry_point_risks(scan: RepoScan, target: str) -> tuple[bool, bool]:
    """(no __main__ guard, hard-coded CUDA) for a candidate entry file.

    Both signals are advisory: a console-script module may be executable
    through its packaging metadata, and a CUDA default may still be overridden
    by a flag. They are used to rank and annotate, never to reject a candidate
    on their own.
    """
    text = _find_file_text(scan, target)
    if not text:
        return False, False
    return not bool(_MAIN_GUARD.search(text)), bool(_HARD_CODED_CUDA.search(text))


def _metric_candidates(doc: PaperDoc) -> list[tuple[str, int]]:
    """Paper-side metric names ranked by how often they appear in claims.

    Ranking is deliberately exposed (not just the winner) so a human can spot a
    suspicious selection - e.g. an auxiliary metric that happens to be named in
    more table rows than the paper's headline number.
    """
    claims = extract_claims(doc)
    if not claims:
        return []
    counts = Counter(claim.metric for claim in claims if claim.role == "paper")
    return counts.most_common()


def _choose_metric(
    doc: PaperDoc, scan: RepoScan, candidates: list[tuple[str, int]] | None = None
) -> tuple[str, str]:
    """Pick the metric to reproduce, using code evidence to break paper ties.

    Table-heavy papers often mention several metrics equally often (e.g. four
    metrics each appearing 17 times). Frequency alone then picks an arbitrary
    winner. The metric the release actually computes is the one worth matching,
    so when the top counts tie we prefer candidates whose name/aliases appear
    in the repository code. Returns (metric, note) where note records the
    evidence used, or "" when there was no tie to resolve.
    """
    candidates = _metric_candidates(doc) if candidates is None else candidates
    if not candidates:
        return "accuracy", "no claim extracted from the paper; defaulting to accuracy"
    top = candidates[0][1]
    tied = [name for name, count in candidates if count == top]
    if len(tied) == 1:
        return tied[0], ""

    code_text = "\n".join(
        f.text or "" for f in scan.files if f.lang in {"python", "r", "julia", "notebook"}
    ).lower()
    in_code = [name for name in tied if any(
        find_alias(code_text, alias) >= 0
        for alias in METRIC_SYNONYMS.get(name, (name,))
    )]
    # "accuracy" also matches "top5_accuracy". When a derived metric and its
    # base metric both look computed, prefer the more specific name.
    ranked = sorted(in_code, key=lambda name: (-len(name), name))
    chosen = ranked[0] if ranked else tied[0]
    if ranked:
        note = (
            f"'{chosen}' selected from a {len(tied)}-way tie using code evidence "
            f"(metrics computed in code: {', '.join(ranked)})"
        )
        if any(other != chosen and other in chosen for other in ranked):
            note += "; overlapping metric names, kept the most specific"
    else:
        note = (
            f"top {len(tied)} metrics tied with no code evidence; kept '{chosen}' "
            "- review before trusting this metric"
        )
    return chosen, note


def infer_recipe(
    doc: PaperDoc, scan: RepoScan, name: str = "inferred", data_root: str = ""
) -> Recipe:
    """Derive a runnable recipe, or fail loudly with the reason."""
    notes: list[str] = []
    candidates = _candidate_commands(scan)
    if not candidates:
        raise PlanError(
            "no runnable entry point found: no README `python ...` command, packaging console "
            "script, Makefile target, --config script, __main__ guard or train/eval-like code "
            "was found. Write a recipe by hand (--recipe)."
        )

    eval_cmd, target, source = candidates[0]
    stem = Path(target).stem.lower()
    no_guard, hard_cuda = _entry_point_risks(scan, target)
    if no_guard:
        notes.append(
            f"eval: warning: `{target}` has no __main__ guard; confirm it is executable as written"
        )
    if hard_cuda:
        notes.append(
            f"eval: warning: `{target}` hard-codes CUDA; a CPU-only run may fail"
        )
    # A command the release itself declares (README, packaging metadata, a
    # Makefile target, or a --config script) is explicit evidence of the entry
    # point; its filename need not look like "train"/"eval".
    declared = source in {
        "README", "README (module)", "config-driven", "package script", "Makefile"
    }
    looks_like_experiment = declared or stem in _EVAL_STEMS + _RUN_STEMS + _TRAIN_STEMS
    if not looks_like_experiment:
        # Name is inconclusive - decide from the code itself. A script with
        # genuine train/eval signals is accepted fully automatically; only a
        # script with no such evidence is refused (never run an arbitrary file).
        score = _experiment_content_score(_find_file_text(scan, target))
        if score >= 2:
            notes.append(
                f"eval: `{target}` accepted as entry point from code evidence "
                f"(train/eval signals: {score}/3)"
            )
        else:
            raise PlanError(
                f"the best candidate `{target}` has no train/eval evidence in its name or code. "
                "Automatic planning stops here rather than running an arbitrary script; "
                "write a recipe with --recipe."
            )
    else:
        notes.append(f"eval: `{target}` chosen from {source}")

    candidates = _metric_candidates(doc)
    if candidates:
        metric, tie_note = _choose_metric(doc, scan, candidates)
        # Show the ranked candidates with counts so a reviewer can tell whether
        # the winner is dominant or an artefact of table frequency. A tie is
        # resolved automatically with code evidence; the note records how.
        ranking = ", ".join(f"{name}={count}" for name, count in candidates[:5])
        note = f"metric: '{metric}' selected for the paper (candidates: {ranking}"
        if tie_note:
            note += f"; {tie_note}"
        notes.append(note + ")")
    else:
        metric = "accuracy"
        notes.append("metric: no claim extracted from the paper; defaulting to accuracy")

    install = _install_steps(scan, notes)

    records, sources, provided, cached = resolve_dataset_plan(doc, scan, data_root)
    data = data_steps(sources)
    checkpoints = _readme_checkpoint_downloads(scan, _default_checkpoint_mode(scan))
    data.extend(checkpoints)
    if checkpoints:
        notes.append(
            f"data: {len(checkpoints)} checkpoint download(s) from README Hugging Face commands"
        )
    if provided:
        notes.append(f"data: {len(provided)} dataset(s) taken from user data root {data_root}")
    if cached:
        notes.append(f"data: {len(cached)} dataset(s) reused from verified cache")
    if data_root:
        missing = [
            r.name for r in records
            if r.name not in provided and r.name not in cached and r.visibility == "public"
        ]
        if missing:
            notes.append(
                f"data: {len(missing)} dataset(s) missing under user root; "
                f"downloading public source(s) for {', '.join(missing[:6])}"
            )
    if sources:
        seen_datasets: list[str] = []
        for source in sources:
            if source.dataset not in seen_datasets:
                seen_datasets.append(source.dataset)
        notes.append(
            f"data: {len(sources)} download(s) for datasets incl. {', '.join(seen_datasets[:6])} "
            f"(evidence: {sources[0].evidence})"
        )
    elif provided or cached:
        notes.append("data: no dataset download step is needed")
    else:
        notes.append("data: no downloadable dataset source found with explicit evidence")

    recipe = Recipe(
        name=name,
        eval_cmd=eval_cmd,
        install=install,
        data=data,
        metric=metric,
        source="inferred",
        notes="; ".join(notes),
        timeout_minutes=60,
        budget_gb=10.0,
    )
    return recipe


def _display_data_command(cmd: str) -> str:
    """Show the intent of a generated fetch command, not its base64 payload."""
    hf_match = re.match(
        rf"^{re.escape(_HF_PYTHON)} download (\S+) --include \"([^\"]+)\" --local-dir (\S+)$",
        cmd,
    )
    if hf_match:
        repo, include, dest = hf_match.groups()
        return f"{{python}} fetch checkpoint from {repo} ({include}) -> {dest}"
    match = re.search(r"b64decode\('([^']+)'\)", cmd)
    if not match:
        return cmd
    try:
        import ast
        import base64
        import json

        script = base64.b64decode(match.group(1)).decode("utf-8")
        spec_match = re.search(r"spec = json\.loads\((.+?)\)\n", script)
        if spec_match:
            value = ast.literal_eval(spec_match.group(1).strip())
            spec = value if isinstance(value, dict) else json.loads(value)
            return f"{{python}} fetch dataset from {spec['url']} -> {spec['dest']}"
    except Exception:
        pass
    return f"{{python}} <generated stdlib fetch script ({len(match.group(1))} b64 chars)>"


def describe(recipe: Recipe) -> str:
    """Human-readable plan, printed before anything is executed."""
    lines = [f"plan: {recipe.name} (source: {recipe.source})"]
    for idx, cmd in enumerate(recipe.install, start=1):
        lines.append(f"  install {idx}: {cmd}")
    for idx, cmd in enumerate(recipe.data, start=1):
        lines.append(f"  data    {idx}: {_display_data_command(cmd)}")
    lines.append(f"  eval      : {recipe.eval_cmd}")
    if recipe.notes:
        lines.append(f"  notes     : {recipe.notes}")
    return "\n".join(lines)
