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
from ..textutil import METRIC_SYNONYMS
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


class PlanError(RuntimeError):
    """Raised when no defensible plan can be derived from the repository."""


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
        return f"{{pip}} install {pkgs}"
    return ""


def _default_checkpoint_mode(scan: RepoScan) -> str:
    """Read `--mode`'s default when the entry point declares uni/multi weights."""
    for file in scan.files:
        if file.lang != "python" or not file.text:
            continue
        match = re.search(
            r"add_argument\(\s*['\"]--mode['\"].*?default=['\"](uni|multi)['\"]",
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
        include = match.group("include").strip("\"'")
        if not _WEIGHT_FILE.search(include):
            continue
        root = match.group("dest").strip("\"'")
        if not root or ".." in Path(root).parts:
            continue
        include_path = Path(include)
        if include_path.is_absolute() or ".." in include_path.parts:
            continue
        parent = include_path.parent.as_posix()
        # For `local_dir=.` downloads, huggingface_hub writes bookkeeping under
        # `<local_dir>/.cache/huggingface`. Pointing local_dir at the weight's
        # parent directory keeps that metadata out of a possibly read-only
        # repository root while still placing the file where the code expects.
        dest = (Path(root) / parent).as_posix() if parent != "." else root
        fetch = include_path.name
        exists = (Path(scan.root) / dest / fetch).exists()
        command = (
            f"{_HF_PYTHON} download {match.group('repo')} "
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
    """First token of a command line that names a file in the repository."""
    for token in rest.split():
        if token.startswith("-"):
            continue
        candidate = token.strip("'\"")
        if any(f.path == candidate or f.path.endswith("/" + candidate) for f in scan.files):
            return candidate
    return ""


def _as_module(rest: str) -> str:
    match = re.match(r"-m\s+([A-Za-z_][\w.]*)", rest)
    return match.group(1) if match else ""


def _module_exists(module: str, scan: RepoScan) -> bool:
    rel = module.replace(".", "/")
    wanted = {f"{rel}.py", f"{rel}/__init__.py"}
    return any(f.path in wanted for f in scan.files)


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
        found.append((f"{{python}} {f.path} --config {chosen}", f.path, "config-driven"))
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
        if _EXCLUDE_STEM.match(Path(path).stem.lower()):
            continue
        found.append((f"{{python}} {path}", path, "entry point"))

    # A `run.py --config configs/x.yaml` beats a bare `run.py`: it is the
    # command the release actually expects.
    config_driven = _config_driven(scan)
    configured = {item[1] for item in config_driven}
    found = [item for item in found if not (item[2] == "entry point" and item[1] in configured)]
    found.extend(config_driven)

    def rank(item: tuple[str, str, str]) -> tuple[int, int, int, int]:
        # A command the release writes in its README is a far stronger signal
        # than a `__main__` guard found deep in a bundled demo. Keep source
        # credibility first, then prefer eval-like names, then shallow paths.
        _, target, source = item
        credible = 0 if source in {"README", "README (module)", "config-driven"} else 1
        stem = Path(target).stem.lower()
        semantic = 9
        for idx, group in enumerate((_EVAL_STEMS, _RUN_STEMS, _TRAIN_STEMS)):
            if stem in group:
                semantic = idx
                break
        return (credible, semantic, target.count("/"), len(target))

    return sorted(found, key=rank)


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


def _dominant_metric(doc: PaperDoc) -> str:
    candidates = _metric_candidates(doc)
    return candidates[0][0] if candidates else ""


def infer_recipe(
    doc: PaperDoc, scan: RepoScan, name: str = "inferred", data_root: str = ""
) -> Recipe:
    """Derive a runnable recipe, or fail loudly with the reason."""
    notes: list[str] = []
    candidates = _candidate_commands(scan)
    if not candidates:
        raise PlanError(
            "no runnable entry point found: the README contains no `python ...` command and no "
            "script with a __main__ guard exists. Write a recipe by hand (--recipe)."
        )

    eval_cmd, target, source = candidates[0]
    stem = Path(target).stem.lower()
    looks_like_experiment = stem in _EVAL_STEMS + _RUN_STEMS + _TRAIN_STEMS
    if not looks_like_experiment and source == "entry point":
        raise PlanError(
            f"the best candidate `{target}` does not look like a train/eval entry point. "
            "Automatic planning stops here rather than running an arbitrary script; "
            "write a recipe with --recipe."
        )
    notes.append(f"eval: `{target}` chosen from {source}")

    candidates = _metric_candidates(doc)
    if candidates:
        metric = candidates[0][0]
        # Show the ranked candidates with counts so a reviewer can tell whether
        # the winner is dominant or an artefact of table frequency. Flag a close
        # race explicitly instead of presenting a single choice as certain.
        ranking = ", ".join(f"{name}={count}" for name, count in candidates[:5])
        note = f"metric: '{metric}' is the most frequent metric in the paper (candidates: {ranking}"
        if len(candidates) > 1 and candidates[0][1] == candidates[1][1]:
            note += "; top two are tied - review before trusting this metric"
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
    elif cached:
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
