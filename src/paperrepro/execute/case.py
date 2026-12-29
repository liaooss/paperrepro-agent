"""One end-to-end execution case: paper + release + recipe -> measured outcome."""

from __future__ import annotations

import json
import re
import shutil
import sysconfig
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..adapters import detect_domain, get_adapter, resolve_domain
from ..align import link_claims
from ..audit import audit_parameters
from ..config import Settings
from ..evaluation import evaluate as evaluate_research
from ..evaluation import render_evaluation_markdown
from ..extract import extract_claims
from ..ingest import load_paper, scan_repo
from ..models import Claim, Evidence, Finding, PaperDoc, RepoScan, SmokeReport
from ..plan import PlanError, PlanResult, autonomous_plan, infer_recipe
from ..plan.infer import describe as describe_plan
from ..risk import run_rules
from ..smoke import run_smoke
from ..textutil import metric_canonical
from .compare import ClaimOutcome, compare_claims, summarise_outcomes
from .recipe import Recipe, load_recipe
from .recommendation import Recommendation, recommend
from .datasets import (
    align_user_data_paths,
    mark_download_results,
    remove_data_links,
    resolve_dataset_plan,
)
from .repair import MAX_ATTEMPTS, RepairPolicy, run_with_repair
from .report import render_run_markdown
from .runner import RunResult
from .seeds import SeedSummary, run_seeds
from .status import reproduction_status
from .viability import Viability, assess_viability

__all__ = ["RunAssessment", "run_case", "plan_case", "fetch_paper", "clone_repo"]


def _host_site_packages() -> str:
    """Directory where the host interpreter keeps third-party packages."""
    return str(sysconfig.get_paths().get("purelib") or "")


@dataclass
class RunAssessment:
    name: str
    paper: str
    repo: str
    recipe: Recipe
    run: RunResult
    outcomes: list[ClaimOutcome]
    viability: Viability
    claims: list[Claim] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    audit: list = field(default_factory=list)
    repairs: list = field(default_factory=list)
    original_failure: str = ""
    seed_summary: SeedSummary | None = None
    recommendation: Recommendation | None = None
    smoke: SmokeReport | None = None
    domain_profile: Any = None
    adapter_metrics: dict[str, float] = field(default_factory=dict)
    evaluation: Any = None
    status: str = "INSUFFICIENT_EVIDENCE"
    status_reason: str = ""
    plan: str = ""
    plan_result: PlanResult | None = None
    datasets: list = field(default_factory=list)
    markdown: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "paperrepro/run/v1",
            "name": self.name,
            "paper": self.paper,
            "repo": self.repo,
            "recipe": self.recipe.to_dict(),
            "plan": self.plan,
            "plan_provenance": self.plan_result.to_dict() if self.plan_result else None,
            "status": self.status,
            "status_reason": self.status_reason,
            "run": self.run.to_dict(),
            "claims": [c.to_dict() for c in self.claims],
            "audit": [c.to_dict() for c in self.audit],
            "repairs": [r.to_dict() for r in self.repairs],
            "original_failure": self.original_failure,
            "seeds": self.seed_summary.to_dict() if self.seed_summary else None,
            "smoke": self.smoke.to_dict() if self.smoke else None,
            "domain_profile": (
                self.domain_profile.to_dict()
                if self.domain_profile is not None and hasattr(self.domain_profile, "to_dict")
                else self.domain_profile
            ),
            "adapter_metrics": self.adapter_metrics,
            "evaluation": (
                self.evaluation.to_dict()
                if self.evaluation is not None and hasattr(self.evaluation, "to_dict")
                else self.evaluation
            ),
            "recommendation": self.recommendation.to_dict() if self.recommendation else None,
            "outcomes": [o.to_dict() for o in self.outcomes],
            "datasets": [
                d.to_dict() if hasattr(d, "to_dict") else d for d in self.datasets
            ],
            "outcome_summary": summarise_outcomes(self.outcomes),
            "viability": self.viability.to_dict(),
            "findings": [f.to_dict() for f in self.findings],
        }

    def write(self, out_dir: str | Path) -> dict[str, Path]:
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        report = out / "run_report.md"
        results = out / "results.json"
        report.write_text(self.markdown, encoding="utf-8")
        results.write_text(json.dumps(self.to_dict(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        paths = {"report": report, "results": results}

        plan_file = out / "plan.md"
        plan_file.write_text(self.plan or "", encoding="utf-8")
        paths["plan"] = plan_file

        if self.evaluation is not None:
            evaluation_file = out / "evaluation.md"
            evaluation_file.write_text(
                render_evaluation_markdown(self.evaluation), encoding="utf-8"
            )
            paths["evaluation"] = evaluation_file
        return paths


def fetch_paper(url: str, dest: Path) -> Path:
    """Download a paper (PDF, HTML or .tex) and return the local path."""
    dest.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": "paperrepro/0.2"})
    with urllib.request.urlopen(request, timeout=120) as resp:
        payload = resp.read()
        content_type = resp.headers.get("Content-Type", "").lower()
    # Many arXiv mirrors serve a PDF from a URL without a .pdf suffix, and the
    # suffix is what the parser dispatches on. Trust the bytes first.
    suffix = ".pdf" if payload.startswith(b"%PDF-") or "pdf" in content_type else ".html"
    target = dest / ("paper" + suffix)
    target.write_bytes(payload)
    return target


def _safe_extract(tar, dest: Path) -> None:
    """Reject tar members that would write outside ``dest`` or create links."""
    root = dest.resolve()
    for member in tar.getmembers():
        name = Path(member.name)
        target = (root / name).resolve()
        if name.is_absolute() or not target.is_relative_to(root):
            raise RuntimeError(f"unsafe path in archive: {member.name}")
        if member.issym() or member.islnk():
            raise RuntimeError(f"link member in archive: {member.name}")
    tar.extractall(dest)


def clone_repo(url: str, dest: Path) -> Path:
    """Acquire the release: shallow git clone, tarball fallback.

    Large clones fail surprisingly often on real networks ("early EOF",
    "invalid index-pack output"), and an interrupted clone leaves a directory
    that *looks* present but has no working tree. Both cases are handled here
    instead of being discovered three commands later.
    """
    import subprocess
    import tarfile
    import urllib.request

    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        shutil.rmtree(dest)

    try:
        proc = subprocess.run(
            ["git", "clone", "--depth", "1", url, str(dest)],
            capture_output=True,
            text=True,
            timeout=120,
        )
    except subprocess.TimeoutExpired as exc:
        # A stalled git protocol must not block URL input forever. The tarball
        # fallback below uses a different HTTPS endpoint and is bounded too.
        def _text(value) -> str:
            if isinstance(value, bytes):
                return value.decode("utf-8", "replace")
            return str(value or "")

        proc = subprocess.CompletedProcess(
            args=["git", "clone", url],
            returncode=124,
            stdout=_text(exc.stdout),
            stderr=_text(exc.stderr) + "\ngit clone timed out after 120s",
        )
    if proc.returncode == 0 and (dest / ".git").exists() and any(dest.iterdir()):
        commit = subprocess.run(
            ["git", "-C", str(dest), "rev-parse", "HEAD"], capture_output=True, text=True
        ).stdout.strip()
        (dest / ".paperrepro-commit").write_text(commit, encoding="utf-8")
        return dest

    shutil.rmtree(dest, ignore_errors=True)
    match = re.match(r"https?://github\.com/([^/]+)/([^/#?]+?)(?:\.git)?/?$", url.strip())
    if not match:
        raise RuntimeError(f"git clone failed and no tarball fallback applies: {proc.stderr[-400:]}")

    owner, repo = match.group(1), match.group(2)
    last_error = proc.stderr[-400:]
    for ref in ("refs/heads/main", "refs/heads/master", "HEAD"):
        tarball = f"https://codeload.github.com/{owner}/{repo}/tar.gz/{ref}"
        try:
            request = urllib.request.Request(tarball, headers={"User-Agent": "paperrepro"})
            with urllib.request.urlopen(request, timeout=180) as resp:
                payload = resp.read()
            archive = dest.with_suffix(".tar.gz")
            archive.write_bytes(payload)
            with tarfile.open(archive) as tar:
                _safe_extract(tar, dest.parent)
            extracted = [p for p in dest.parent.iterdir() if p.is_dir() and p.name.startswith(repo)]
            if not extracted:
                raise RuntimeError("tarball did not contain the expected directory")
            if dest.exists():
                shutil.rmtree(dest)
            extracted[0].rename(dest)
            archive.unlink(missing_ok=True)
            (dest / ".paperrepro-commit").write_text(f"tarball:{ref}", encoding="utf-8")
            return dest
        except Exception as exc:  # noqa: BLE001 - try the next ref
            last_error = f"{type(exc).__name__}: {exc}"
            continue

    raise RuntimeError(f"could not acquire {url}: {last_error}")


def _prepare_harness(recipe: Recipe, workdir: Path) -> Recipe:
    """Copy driver scripts next to the checkout so every backend can see them."""
    if not recipe.harness_dir:
        return recipe
    source = Path(recipe.harness_dir).resolve()
    if not source.is_dir():
        raise FileNotFoundError(f"harness_dir does not exist: {source}")
    target = workdir / ".paperrepro-harness"
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(source, target)
    (target / "recipe.json").unlink(missing_ok=True)
    (target / "README.md").unlink(missing_ok=True)
    cloned = Recipe(**{**recipe.__dict__})
    cloned.harness_dir = ".paperrepro-harness"
    return cloned


# A curated target must never compete for an auto-extracted id such as T01:
# claim_ids written against an earlier extraction can then select the wrong
# number. The target gets its own reserved id and wins over auto claims.
_TARGET_CLAIM_ID = "TARGET"


def _with_target(claims: list[Claim], recipe: Recipe) -> list[Claim]:
    """Attach the recipe's declared target alongside extracted claims.

    Some papers put datasets in the columns and metrics in the caption (GLUE
    tables are the classic case), so a purely automatic extractor cannot see the
    claim. A recipe may state it explicitly - and must state where it came from.
    An explicit target is authoritative: an unrelated auto-extracted claim of
    the same metric must not suppress it.
    """
    target = recipe.target or {}
    value = str(target.get("value") or "").strip()
    if not value:
        return claims
    metric = str(target.get("metric") or recipe.metric)
    canonical = metric_canonical(metric) or metric
    # Drop an identical paper-side auto claim rather than keeping both; the
    # curated target is the one we want to report, with its own stable id.
    claims = [
        claim for claim in claims
        if not (
            claim.role == "paper"
            and claim.metric == canonical
            and str(claim.value).strip() == value
        )
    ]
    claim = Claim(
        id=_TARGET_CLAIM_ID,
        metric=canonical,
        raw_metric=str(target.get("raw_metric") or metric),
        value=value,
        dataset=str(target.get("dataset") or ""),
        role="paper",
        notes="Target supplied by the recipe because the paper table could not be parsed automatically.",
        evidence=[
            Evidence(
                kind="paper",
                ref=str(target.get("source") or "recipe target"),
                text=f"declared target: {metric} = {value}",
            )
        ],
    )
    return [claim] + claims


def _select_claims(claims: list[Claim], recipe: Recipe) -> list[Claim]:
    """Keep only the claim ids a reviewed recipe explicitly selects.

    Automatic table extraction can produce plausible-looking false positives
    (for example speed-up ratios printed under an accuracy arrow). A curated
    recipe can name the exact claim ids it trusts via ``claim_ids``.
    """
    # A curated target is authoritative. Older recipes often wrote
    # claim_ids=["T01"] to select that target; after claim extraction changed,
    # T01 may now be an unrelated auto claim. When a target exists, compare
    # only the target instead of trusting id-based selection of auto claims.
    if (recipe.target or {}).get("value"):
        return [claim for claim in claims if claim.id == _TARGET_CLAIM_ID]
    wanted = list(getattr(recipe, "claim_ids", None) or [])
    if not wanted:
        return claims
    return [claim for claim in claims if claim.id in wanted]


def plan_case(
    paper: str,
    repo: str,
    recipe_path: str | Path | None = None,
    auto: bool = False,
    settings: Settings | None = None,
    data_root: str = "",
    reuse_host_env: bool = False,
) -> tuple[str, PlanResult | None]:
    """Describe the plan for a paper/release pair without executing anything."""
    env_note = "\n  env      : reuse host site-packages (--reuse-host-env)" if reuse_host_env else ""
    if recipe_path:
        recipe = load_recipe(recipe_path)
        return describe_plan(recipe) + env_note, None

    import tempfile

    temp_dirs: list[Path] = []
    try:
        paper_path = Path(paper)
        if str(paper).startswith(("http://", "https://")):
            tmp = Path(tempfile.mkdtemp(prefix="paperrepro-plan-"))
            temp_dirs.append(tmp)
            paper_path = fetch_paper(str(paper), tmp)
        repo_path = Path(repo)
        if str(repo).startswith(("http://", "https://", "git@")):
            tmp = Path(tempfile.mkdtemp(prefix="paperrepro-plan-"))
            temp_dirs.append(tmp)
            repo_path = clone_repo(str(repo), tmp / "repo")
        doc = load_paper(paper_path)
        scan = scan_repo(repo_path)
        claims = extract_claims(doc)
        if auto:
            recipe = infer_recipe(doc, scan, name=Path(repo_path).name, data_root=data_root)
            return describe_plan(recipe) + env_note, None
        result = autonomous_plan(
            doc, scan, claims, name=Path(repo_path).name, settings=settings, data_root=data_root
        )
        text = describe_plan(result.recipe)
        if result.rationale:
            text += "\n  rationale: " + result.rationale
        return text + env_note, result
    finally:
        for tmp in temp_dirs:
            shutil.rmtree(tmp, ignore_errors=True)


def run_case(
    paper: str,
    repo: str,
    out_dir: str | Path,
    recipe_path: str | Path | None = None,
    backend: str = "local",
    limit_minutes: int | None = None,
    gpu: bool = False,
    auto: bool = False,
    confirmed: bool = False,
    repair: bool = True,
    max_repairs: int = MAX_ATTEMPTS,
    domain: str = "auto",
    autonomous: bool = True,
    settings: Settings | None = None,
    recipe_dict: dict | None = None,
    data_root: str = "",
    reuse_host_env: bool = False,
) -> RunAssessment:
    """Acquire, plan, execute, audit, compare, and score one paper/release pair.

    By default the recipe is planned autonomously from the paper and release:
    an LLM proposes a repository-grounded plan and the deterministic planner
    is the fallback. No confirmation is required. Pass an explicit recipe to
    run a reviewed plan, or set ``autonomous=False`` with ``auto=True`` to
    restore the reviewed-plan gate (``confirmed`` required).
    """
    if reuse_host_env and backend == "docker":
        raise PlanError(
            "--reuse-host-env cannot be combined with --backend docker: "
            "host site-packages paths are not valid inside the container"
        )
    out = Path(out_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)

    paper_path = Path(paper)
    if str(paper).startswith(("http://", "https://")):
        paper_path = fetch_paper(str(paper), out / "paper")

    repo_path = Path(repo)
    if str(repo).startswith(("http://", "https://", "git@")):
        repo_path = clone_repo(str(repo), out / "repo")

    doc: PaperDoc = load_paper(paper_path)
    scan: RepoScan = scan_repo(repo_path)
    claims = extract_claims(doc)
    dataset_records, _, _, _ = resolve_dataset_plan(doc, scan, data_root)

    plan_result: PlanResult | None = None
    if recipe_dict:
        # A plan materialised by the autonomous planner agent.
        from .recipe import Recipe

        recipe = Recipe.from_dict(recipe_dict)
        plan = describe_plan(recipe)
    elif recipe_path:
        recipe = load_recipe(recipe_path)
        base = Path(recipe_path).resolve().parent
        if recipe.harness_dir and not Path(recipe.harness_dir).is_absolute():
            recipe.harness_dir = str(base / recipe.harness_dir)
        plan = describe_plan(recipe)
    elif autonomous and auto:
        # --auto forces the deterministic planner but stays autonomous (no --yes).
        recipe = infer_recipe(doc, scan, name=Path(repo_path).name, data_root=data_root)
        plan = describe_plan(recipe)
    elif autonomous:
        plan_result = autonomous_plan(
            doc, scan, claims, name=Path(repo_path).name, settings=settings, data_root=data_root
        )
        recipe = plan_result.recipe
        plan = describe_plan(recipe)
        if plan_result.rationale:
            plan += "\n  rationale: " + plan_result.rationale
        for warning in plan_result.warnings:
            plan += f"\n  warning   : {warning}"
    elif auto:
        recipe = infer_recipe(doc, scan, name=Path(repo_path).name, data_root=data_root)
        plan = describe_plan(recipe)
        if not confirmed:
            raise PlanError(
                "the plan below was inferred from the repository and has not been reviewed.\n"
                "Re-run with --yes to execute it, or write a recipe and pass --recipe.\n\n" + plan
            )
    else:
        raise PlanError("nothing to run: pass a recipe, or let the engine plan automatically")

    # Domain adapters only annotate the recipe with sourced evidence; they
    # never invent an installation or evaluation command. A completed run may
    # additionally ask them to read result artifacts that the log parser missed.
    domain_profile = None
    adapter = None
    if domain and domain != "off":
        # Canonicalise and resolve through get_adapter() itself: it accepts
        # aliases ("cv", "gnn", "ts") and "generic", all of which the CLI help
        # and domain detection can produce. A pre-check against list_adapters()
        # used to reject them before resolution.
        chosen = resolve_domain(detect_domain(doc, scan) if domain == "auto" else domain)
        try:
            adapter = get_adapter(chosen)
        except KeyError as exc:
            raise PlanError(str(exc)) from exc
        domain_profile = adapter.identify(doc, scan)
        recipe = adapter.augment_recipe(recipe, domain_profile)

    if reuse_host_env:
        recipe.env = dict(recipe.env or {})
        recipe.env.setdefault("PYTHONPATH", _host_site_packages())
        plan += "\n  env      : reuse host site-packages (--reuse-host-env)"

    claims = _select_claims(_with_target(claims, recipe), recipe)
    # The execution path used to leave every claim at level X, which made RC17
    # report "no code counterpart" even for a run that had just matched the
    # claim. Link the paper claims to the same repository evidence the static
    # assessment uses; the real run remains the stronger evidence.
    smoke = run_smoke(scan)
    link_claims(claims, scan, smoke)
    recipe = _prepare_harness(recipe, repo_path)

    # If the user supplied --data in a directory different from where the code
    # reads data, link the code-expected path to the user's data before running.
    # This happens only on the execution path, never during --plan-only. Links
    # and temporary harness copies are removed afterwards so a local --repo is
    # left as it was found.
    created_links: list[Path] = []
    harness_copy = repo_path / ".paperrepro-harness"
    had_harness = harness_copy.exists()
    try:
        for note in align_user_data_paths(repo_path, data_root, doc, scan, created_links):
            plan += "\n  " + note

        seed_summary: SeedSummary | None = None
        if recipe.seeds:
            # Multi-seed runs bypass repair on purpose: a repaired environment
            # would differ between seeds, and the spread would stop meaning
            # anything.
            run, seed_summary = run_seeds(
                recipe,
                workdir=repo_path,
                out_dir=out,
                seeds=recipe.seeds,
                backend_name=backend,
                limit_minutes=limit_minutes,
                gpu=gpu,
            )
            repairs, original = [], None
        else:
            run, repairs, original = run_with_repair(
                recipe,
                workdir=repo_path,
                out_dir=out,
                backend_name=backend,
                limit_minutes=limit_minutes,
                gpu=gpu,
                policy=RepairPolicy(enabled=repair, max_attempts=max_repairs),
            )
    finally:
        remove_data_links(created_links)
        if not had_harness and recipe.harness_dir == ".paperrepro-harness" and harness_copy.exists():
            shutil.rmtree(harness_copy, ignore_errors=True)
    dataset_records = mark_download_results(dataset_records, run.commands)

    adapter_metrics: dict[str, float] = {}
    if adapter is not None and domain_profile is not None:
        declared = metric_canonical(recipe.metric) or recipe.metric
        missing = declared not in run.metrics and recipe.metric not in run.metrics
        if missing:
            # The evaluation command may have written a result file without
            # printing the metric. Read what is there; never overwrite a value
            # that the runner already parsed from the real command log.
            try:
                adapter_metrics = adapter.evaluate_artifacts(out, recipe, domain_profile)
            except (OSError, ValueError, TypeError) as exc:
                note = f"adapter artifact evaluation skipped: {type(exc).__name__}: {exc}"
                if note not in domain_profile.notes:
                    domain_profile.notes.append(note)
            for key, value in adapter_metrics.items():
                run.metrics.setdefault(key, value)
            if adapter_metrics and run.status == "failed" and run.failure == "NO_METRIC_PARSED":
                run.status = "ok"
                run.failure = ""
                run.failure_detail = ""
            if not adapter_metrics:
                note = (
                    f"adapter '{adapter.name}' found no numeric evidence for "
                    f"'{recipe.metric}' under {out}"
                )
                if note not in domain_profile.notes:
                    domain_profile.notes.append(note)

    outcomes = compare_claims(
        claims, run.metrics, tolerance_abs=recipe.tolerance_abs, tolerance_rel=recipe.tolerance_rel
    )
    findings = run_rules(scan, doc, claims)
    viability = assess_viability(run, outcomes, findings)
    audit = audit_parameters(doc, scan)
    status, status_reason = reproduction_status(run, outcomes)
    if repairs:
        prefix = (
            f"after {len(repairs)} repair attempt(s) on {original.failure if original else 'a failure'}: "
        )
        status_reason = prefix + status_reason
    seed_count = len(recipe.seeds) or 1
    per_seed_duration = run.duration_s / seed_count if recipe.seeds else run.duration_s
    recommendation = recommend(
        status,
        viability,
        audit,
        seeds=len(recipe.seeds) or 3,
        duration_s=per_seed_duration,
    )

    assessment = RunAssessment(
        name=recipe.name,
        paper=str(paper_path),
        repo=str(repo_path),
        recipe=recipe,
        run=run,
        outcomes=outcomes,
        viability=viability,
        claims=claims,
        findings=findings,
        audit=audit,
        repairs=repairs,
        original_failure=(original.failure if original else ""),
        seed_summary=seed_summary,
        recommendation=recommendation,
        smoke=smoke,
        domain_profile=domain_profile,
        adapter_metrics=adapter_metrics,
        status=status,
        status_reason=status_reason,
        plan=plan,
        plan_result=plan_result,
        datasets=dataset_records,
    )
    evaluation = evaluate_research(assessment)
    assessment.evaluation = evaluation
    assessment.markdown = render_run_markdown(assessment)
    assessment.markdown += "\n\n" + render_evaluation_markdown(evaluation)
    return assessment
