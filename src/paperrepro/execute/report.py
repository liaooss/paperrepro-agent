"""Render the result of an executed run."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from .compare import summarise_outcomes
from .status import STATUS_LABELS
from .runner import RunResult

if TYPE_CHECKING:  # pragma: no cover
    from .case import RunAssessment

__all__ = ["render_run_markdown", "render_run_console"]

_STATUS_GLYPH = {"MATCH": "match", "CLOSE": "close", "MISMATCH": "MISMATCH", "NOT_RUN": "not run"}


def _cell(text: str) -> str:
    return (text or "").replace("|", "\\|").replace("\r", " ").replace("\n", " ").replace("`", "'").strip()


def _evidence_line(run: RunResult, metric: str) -> tuple[str, str]:
    """Find the last log line that produced the measurement (skipping command headers)."""
    for command in reversed(run.commands):
        if not command.log_path:
            continue
        path = Path(command.log_path)
        if not path.exists():
            continue
        hit = ""
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("$ "):
                continue
            low = line.lower()
            if metric.lower() in low and any(ch.isdigit() for ch in line):
                hit = line.strip()[:200]
        if hit:
            return hit, str(path)
    return "", ""


def render_run_markdown(assessment: "RunAssessment") -> str:
    run = assessment.run
    outcomes = assessment.outcomes
    viability = assessment.viability
    counts = summarise_outcomes(outcomes)
    lines: list[str] = []
    add = lines.append

    add(f"# Reproduction run — {assessment.name}")
    add("")
    status = getattr(assessment, "status", "") or "INSUFFICIENT_EVIDENCE"
    recommendation = getattr(assessment, "recommendation", None)
    add(f"> **Status: {status}** — {STATUS_LABELS.get(status, '')}.  ")
    add(f"> {assessment.status_reason or ''}  ")
    if recommendation is not None:
        add(f"> **Recommendation: {recommendation.label}** — {recommendation.headline}")
    else:
        add(f"> Recommendation: **{viability.label}** · viability {viability.score:.1f}/5")
        add("> No adoption recommendation was generated; only execution viability is assessed.")
    add("")
    add("## How to read this report")
    add("")
    add(
        "- **Reproduction status** is only about whether the paper's claimed numbers "
        "were measured under this run. It is not a judgment of the paper's quality."
    )
    add(
        "- **Adoption recommendation** combines that status with execution viability "
        "and protocol limits: a reproduced result can still be unsafe to adopt, and a "
        "blocked run is not proof that the method is wrong."
    )
    add(
        "- **Research-value evaluation** (novelty, significance, fit with your problem) "
        "is outside this tool's evidence. The viability score below measures execution "
        "viability, not scientific merit."
    )
    add("")
    if outcomes:
        counts_text = ", ".join(f"{k}:{v}" for k, v in sorted(counts.items()))
        add(f"Claims compared: {counts_text} (tolerance {assessment.recipe.tolerance_abs} points).")
        add("")

    if outcomes:
        add("## Claim comparison")
        add("")
        add("| Claim | Metric | Paper | Measured | Delta (points) | Status | Note |")
        add("|-------|--------|-------|----------|----------------|------|------|")
        for o in outcomes:
            measured = "—" if o.measured is None else f"{o.measured:.2f}"
            delta = "—" if o.delta is None else f"{o.delta:+.2f}"
            add(
                f"| {o.claim_id} | {_cell(o.raw_metric)} | {_cell(o.paper_value)} | {measured} | "
                f"{delta} | {_STATUS_GLYPH.get(o.status, o.status)} | {_cell(o.note)} |"
            )
        add("")

    dataset_records = getattr(assessment, "datasets", []) or []
    if dataset_records:
        _VISIBILITY_LABEL = {
            "public": "public (downloaded)",
            "user_provided": "user-provided",
            "non_public": "non-public dataset",
            "unknown": "not determined",
        }
        add("## Datasets")
        add("")
        add("| Dataset | Visibility | Source / reason |")
        add("|---------|-----------|-----------------|")
        for record in dataset_records:
            vis = _VISIBILITY_LABEL.get(record.visibility, record.visibility)
            if "download failed" in record.reason:
                vis = "public (download failed)"
            elif "verified cache" in record.reason:
                vis = "public (cached)"
            if record.visibility == "user_provided":
                detail = f"`{_cell(record.dest)}` — {_cell(record.reason)}"
            elif record.visibility == "public" and record.source and "download failed" not in record.reason:
                detail = f"{record.source} → `{_cell(record.dest)}`"
            else:
                detail = _cell(record.reason)
            add(f"| {_cell(record.name)} | {vis} | {detail} |")
        non_public = [r.name for r in dataset_records if r.visibility == "non_public"]
        if non_public:
            add("")
            add(
                "**Non-public dataset.** "
                + ", ".join(non_public)
                + " cannot be downloaded automatically (access request or credential required). "
                "The reproduction cannot be completed without it."
            )
        add("")

    seed_summary = getattr(assessment, "seed_summary", None)
    if seed_summary and seed_summary.mean:
        add("## Stability across seeds")
        add("")
        add("| Metric | Mean | Std | Runs | Per-seed |")
        add("|--------|------|-----|------|----------|")
        for name, mean in sorted(seed_summary.mean.items()):
            std = seed_summary.std.get(name, 0.0)
            values = ", ".join(
                f"{seed}:{metrics.get(name, 0):.4f}"
                for seed, metrics in sorted(seed_summary.per_seed.items())
                if name in metrics
            )
            add(f"| {_cell(name)} | {mean:.4f} | {std:.4f} | {seed_summary.ok}/{seed_summary.total} | {values} |")
        add("")
        # Compare seed spread on the same point scale as tolerance_abs.
        widest = 0.0
        for name, std_val in seed_summary.std.items():
            mean_val = abs(seed_summary.mean.get(name, 0.0))
            scaled = std_val * 100.0 if mean_val <= 1.5 and std_val <= 1.5 else std_val
            widest = max(widest, scaled)
        if widest > assessment.recipe.tolerance_abs / 2:
            add(
                "The spread is wider than half the tolerance, so a single run could plausibly land "
                "on the other side of the threshold: treat the delta as a distribution, not a number."
            )
        else:
            add(
                "The spread is small relative to the tolerance, so the comparison is stable across seeds."
            )
        add("")

    profile = getattr(assessment, "domain_profile", None)
    if profile is not None:
        add("## Domain adapter")
        add("")
        add(f"- Domain: {getattr(profile, 'domain', 'generic')}")
        add(f"- Task type: {getattr(profile, 'task_type', 'unknown')}")
        metrics = getattr(profile, "metrics", []) or []
        add(f"- Metrics identified: {', '.join(metrics) if metrics else 'none'}")
        add(f"- Confidence: {float(getattr(profile, 'confidence', 0.0)):.2f}")
        for note in getattr(profile, "notes", []) or []:
            add(f"- Note: {_cell(str(note))}")
        add("")

    findings = getattr(assessment, "findings", []) or []
    if findings:
        add("## Static risk findings")
        add("")
        for finding in findings:
            add(f"- **{finding.rule_id} ({finding.severity})** {finding.title}: {finding.detail}")
        add("")

    audit = getattr(assessment, "audit", []) or []
    if audit:
        add("## Consistency audit — paper versus code")
        add("")
        add("| Parameter | Paper says | Code says | Result | Evidence |")
        add("|-----------|------------|-----------|--------|----------|")
        for check in audit:
            evidence = check.code_ref or check.paper_ref or ""
            add(
                f"| {_cell(check.param)} | {_cell(check.paper_value) or '—'} | "
                f"{_cell(check.code_value) or '—'} | {check.status} | `{_cell(evidence)}` |"
            )
        add("")
        mismatched = [c for c in audit if c.status == "MISMATCH"]
        if mismatched:
            add(
                "A mismatch is a question for the authors, not a verdict: it can be a stale README, "
                "a different experiment in the same repository, or a real discrepancy."
            )
        elif any(c.status == "MATCH" for c in audit):
            add("Every parameter the paper states that could be matched agrees with the code.")
        else:
            add(
                "None of the paper's stated parameters could be matched to a value in the code, "
                "so this audit is inconclusive rather than clean."
            )
        add("")
    else:
        add("## Consistency audit — paper versus code")
        add("")
        add(
            "No comparable configuration was found: the repository has no config file or "
            "config-like module that states these hyperparameters, so the paper's settings "
            "cannot be attributed to this code with evidence."
        )
        add("")

    add("## What was run")
    add("")
    add("| | |")
    add("|---|---|")
    add(f"| Paper | `{assessment.paper}` |")
    commit_file = Path(assessment.repo) / ".paperrepro-commit"
    try:
        commit = commit_file.read_text(encoding="utf-8", errors="replace").strip() if commit_file.exists() else ""
    except OSError:
        commit = ""
    add(f"| Repository | `{assessment.repo}`" + (f" @ `{commit[:12]}`" if commit else "") + " |")
    add(f"| Backend | {run.backend} |")
    add(f"| Commands | {len(run.commands)} (failed: {sum(1 for c in run.commands if not c.ok)}) |")
    add(f"| Wall clock | {run.duration_s / 60:.1f} min |")
    add(f"| Local disk | {run.disk_gb:.1f} GB |")
    add(f"| Recipe source | {assessment.recipe.source} |")
    level = "L2 - released weights, no training" if "L2" in assessment.recipe.notes else "execution plan"
    add(f"| Level | {level} |")
    add("")

    if run.status != "ok":
        add("## Why it failed")
        add("")
        add(f"- **Kind:** `{run.failure}`")
        if run.failure_detail:
            add(f"- **Evidence:** {run.failure_detail}")
        add("")
        add("Failure kinds map to different remedies:")
        add("")
        add("- `MISSING_WEIGHTS` / `DATA_UNAVAILABLE` — only the authors can fix this; ask them.")
        add("- `PERMISSION_DENIED` — a local file/directory is read-only or locked; the asset "
            "exists, fix the path permissions or run where you can write (this is not missing data).")
        add("- `ENV_CONFLICT` — try `--backend docker`, or let the bounded repair drop a dead pin "
            "(it will say so in **Repair attempts**).")
        add("- `OOM` — reduce batch size or resolution; the claim may still be checkable.")
        add("- `TIMEOUT` — raise `--limit-minutes` or reduce the evaluation split.")
        add("")

    repairs = getattr(assessment, "repairs", []) or []
    if repairs:
        add("## Repair attempts")
        add("")
        add(
            "The first attempt failed. Only the environment was touched; no model or training "
            "logic was modified, and each edit is kept as a patch next to the run."
        )
        add("")
        add("| # | Failure | Strategy | Change | Patch | Result |")
        add("|---|---------|----------|--------|-------|--------|")
        for action in repairs:
            patch = Path(action.patch_path).name if action.patch_path else "—"
            add(
                f"| {action.attempt} | `{action.failure}` | {action.strategy} | "
                f"{_cell(action.detail)} | {patch} | {'fixed it' if action.ok else 'did not help'} |"
            )
        add("")
        if run.status == "ok":
            add("The reported numbers come from the **repaired** run, not the original attempt.")
        else:
            add("The repair did not produce a measurement; the status below reflects the repaired attempt.")
        add("")

    metric = assessment.recipe.metric
    evidence, evidence_path = _evidence_line(run, metric)
    if evidence:
        add("## Evidence")
        add("")
        add(f"- `{_cell(evidence)}`")
        add(f"- from `{evidence_path}`")
        add("")

    if run.commands:
        add("## Command log")
        add("")
        add("| # | Command | Exit | Time | Log |")
        add("|---|---------|------|------|-----|")
        for idx, cmd in enumerate(run.commands, start=1):
            log_name = Path(cmd.log_path).name if cmd.log_path else ""
            add(f"| {idx} | `{_cell(cmd.cmd)[:120]}` | {cmd.exit_code} | {cmd.duration_s:.0f}s | {log_name} |")
        add("")

    plan = getattr(assessment, "plan", "") or ""
    if plan:
        add("## Plan that was executed")
        add("")
        add("```")
        add(plan)
        add("```")
        add("")
    plan_result = getattr(assessment, "plan_result", None)
    if plan_result is not None:
        add(f"- Plan source: `{plan_result.source}` (LLM used: {plan_result.llm_used})")
        for item in plan_result.evidence:
            add(f"- Plan evidence: {_cell(item)[:200]}")
        add("")

    recommendation = getattr(assessment, "recommendation", None)
    if recommendation is not None:
        add("## Recommendation")
        add("")
        add(f"**{recommendation.label}.** {recommendation.headline}")
        add("")
        if recommendation.conditions:
            add("Conditions:")
            add("")
            for condition in recommendation.conditions:
                add(f"- {condition}")
            add("")
        if recommendation.cost_note:
            add(f"Re-running: {recommendation.cost_note}.")
            add("")
    else:
        add("## Recommendation")
        add("")
        add(
            "No adoption recommendation was generated for this run. The reproduction "
            "status above reports whether the claimed numbers were measured; only "
            "execution viability is reported below."
        )
        add("")

    add("## Viability")
    add("")
    add("| Dimension | Score | Note |")
    add("|-----------|-------|------|")
    for dim in viability.dimensions:
        add(f"| {dim.name} | {dim.score:.1f}/5 | {_cell(dim.note)} |")
    add("")
    add(f"**Overall {viability.score:.1f}/5 → {viability.label}.**")
    add("")
    if viability.blockers:
        add("Blockers:")
        add("")
        for blocker in viability.blockers:
            add(f"- {blocker}")
        add("")

    add("## Limits of this run")
    add("")
    if seed_summary and seed_summary.seeds:
        add(
            f"- One environment, {len(seed_summary.seeds)} seed(s) "
            f"({seed_summary.ok}/{seed_summary.total} succeeded), one machine. "
            "A match here is evidence, not proof."
        )
    else:
        add("- One environment, one seed, one machine. A match here is evidence, not proof.")
    add("- The comparison covers only claims whose metric the run actually printed.")
    add("- Protocol differences (split, preprocessing, metric definition) are not detected automatically; "
        "check them before quoting these numbers in a paper.")
    add("")
    return "\n".join(lines)


def render_run_console(assessment: "RunAssessment") -> str:
    run = assessment.run
    counts = summarise_outcomes(assessment.outcomes)
    lines = [
        f"status    {getattr(assessment, 'status', '?')}  {getattr(assessment, 'status_reason', '')}".rstrip(),
        f"run       {run.status}" + (f"  ({run.failure})" if run.failure else ""),
        f"metrics   {', '.join(f'{k}={v:.4f}' for k, v in run.metrics.items()) or 'none'}",
        "claims    " + (", ".join(f"{k}:{v}" for k, v in counts.items()) or "none compared"),
        f"viability {assessment.viability.score:.1f}/5  {assessment.viability.label}",
        f"time      {run.duration_s / 60:.1f} min   disk {run.disk_gb:.1f} GB",
    ]
    audit = getattr(assessment, "audit", []) or []
    if audit:
        mismatched = [c for c in audit if c.status == "MISMATCH"]
        lines.append(f"audit     {len(audit)} parameter(s) checked, {len(mismatched)} mismatch(es)")
    recommendation = getattr(assessment, "recommendation", None)
    if recommendation is not None:
        lines.append(f"advice    {recommendation.label}")
    else:
        lines.append("advice    none generated; execution viability only")
    lines.append(
        "reading   status=reproduction verdict; advice=adoption guidance; "
        "viability is execution viability, not research value"
    )
    return "\n".join(lines)
