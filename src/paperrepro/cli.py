"""Command line interface."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .version import __version__
from .api import assess
from .config import Settings
from .execute.case import plan_case, run_case
from .execute.repair import MAX_ATTEMPTS
from .execute.recipe import RecipeError
from .execute.report import render_run_console
from .ingest.paper import IngestError
from .plan import PlanError
from .risk.rules import RULES
from .verdict.report import render_console

VERDICT_ORDER = {"R0": 0, "R1": 1, "R2": 2, "R3": 3}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="paperrepro",
        description="Assess whether a code release can reproduce a paper's reported numbers.",
    )
    parser.add_argument("--version", action="version", version=f"paperrepro {__version__}")
    sub = parser.add_subparsers(dest="command")

    ap = sub.add_parser("assess", help="assess one (paper, code) pair")
    ap.add_argument("paper", help="paper file: .tex, .md, .html or .pdf")
    ap.add_argument("--repo", required=True, help="path to the code checkout")
    ap.add_argument("--out", default="reproduction-assessment", help="output directory")
    ap.add_argument(
        "--smoke",
        action="store_true",
        help="compile-check Python files and require an entry point (needed for E1)",
    )
    ap.add_argument("--no-llm", action="store_true", help="disable LLM enrichment")
    ap.add_argument("--json", action="store_true", help="print the scorecard JSON to stdout")
    ap.add_argument("--quiet", action="store_true", help="suppress the terminal summary")
    ap.add_argument(
        "--fail-on",
        choices=["R0", "R1", "R2", "R3"],
        help="exit with status 2 when the verdict is at or below this level (for CI)",
    )

    sub.add_parser("rules", help="list the deterministic risk rules")
    sub.add_parser("version", help="print the version")

    bcp = sub.add_parser("benchmark", help="score committed verdicts against human labels")
    bcp.add_argument("--manifest", required=True, help="benchmark manifest JSON")
    bcp.add_argument("--out", default="", help="write benchmark.json/benchmark.md into this directory")

    adp = sub.add_parser("adapters", help="list available domain adapters")
    adp.add_argument("--json", action="store_true", help="print adapter names as JSON")

    tsp = sub.add_parser("tasks", help="list orchestration tasks")
    tsp.add_argument("--store", default=".paperrepro-tasks", help="task store directory")

    tdp = sub.add_parser("task", help="show one orchestration task")
    tdp.add_argument("id", help="task id")
    tdp.add_argument("--store", default=".paperrepro-tasks", help="task store directory")
    tdp.add_argument("--events", action="store_true", help="print the event log")
    sub.add_parser("mcp", help="serve the MCP tools over stdio (assess/list/get)")

    wp = sub.add_parser("web", help="serve a read-only view over run directories")
    wp.add_argument("--runs", default="runs", help="directory containing run outputs")
    wp.add_argument("--port", type=int, default=8765)
    wp.add_argument("--host", default="127.0.0.1")

    qp = sub.add_parser("queue", help="submit and inspect background reproduction jobs")
    qp.add_argument(
        "--root",
        default=os.environ.get("PAPERREPRO_QUEUE_DIR", "runs/.queue"),
        help="queue directory (shared with MCP and Web)",
    )
    qsub = qp.add_subparsers(dest="queue_command")
    qs = qsub.add_parser("submit", help="enqueue a reproduction run")
    qs.add_argument("paper")
    qs.add_argument("--repo", required=True)
    qs.add_argument("--recipe", default="", help="optional reviewed recipe; plan automatically when omitted")
    qs.add_argument(
        "--auto", action="store_true", help="force deterministic planning for the queued run"
    )
    qs.add_argument("--out", default="")
    qs.add_argument("--backend", default="local", choices=["local", "conda", "docker"])
    qs.add_argument("--domain", default="auto")
    qs.add_argument("--limit-minutes", type=int, default=None)
    qs.add_argument("--gpu", action="store_true")
    qs.add_argument(
        "--reuse-host-env",
        action="store_true",
        help="reuse the host interpreter's site-packages in the queued run",
    )
    qsub.add_parser("list", help="list queue jobs")
    qstatus = qsub.add_parser("status", help="show one queue job")
    qstatus.add_argument("id")
    qstatus.add_argument("--logs", action="store_true", help="include the captured output")
    qcancel = qsub.add_parser("cancel", help="cancel a queue job")
    qcancel.add_argument("id")

    bp = sub.add_parser("batch", help="run several reproduction tasks from a JSON manifest")
    bp.add_argument("manifest", help="JSON list of {name, paper, repo, recipe?, auto?, yes?} objects")
    bp.add_argument("--out-root", default="runs/batch", help="directory for per-task outputs")
    bp.add_argument("--backend", default="local", choices=["local", "conda", "docker"])
    bp.add_argument("--limit-minutes", type=int, default=None, help="hard wall-clock cap per task")
    bp.add_argument("--yes", action="store_true", help="confirm inferred plans for batch items in manual mode")
    bp.add_argument("--orchestrated", action="store_true", help="drive each task through the state machine")

    rp = sub.add_parser("run", help="execute a recipe and compare measured numbers with the paper")
    rp.add_argument("paper", help="paper file or URL (arXiv abs/ar5iv/PDF)")
    rp.add_argument("--repo", required=True, help="local checkout or git URL of the release")
    rp.add_argument(
        "--data",
        default="",
        help="dataset root directory, or 'no' to download public datasets automatically",
    )
    rp.add_argument("--recipe", default="", help="optional reviewed recipe; omitted plans are generated automatically")
    rp.add_argument("--auto", action="store_true", help="force deterministic planning (no LLM proposal)")
    rp.add_argument("--yes", action="store_true", help="accepted for compatibility; planning is automatic")
    rp.add_argument(
        "--manual",
        action="store_true",
        help="restore the reviewed-plan gate: require --recipe, or --auto with --yes",
    )
    rp.add_argument("--plan-only", action="store_true", help="print the planned recipe and stop")
    rp.add_argument("--orchestrated", action="store_true", help="run through the task state machine")
    rp.add_argument("--task-store", default=".paperrepro-tasks", help="orchestration task store")
    rp.add_argument(
        "--domain",
        default="auto",
        help="domain adapter: auto, generic, cv, nlp, time_series, graph_learning, scientific_ml",
    )
    rp.add_argument("--max-retries", type=int, default=1, help="orchestrator retry limit")
    rp.add_argument(
        "--no-repair",
        action="store_true",
        help="disable bounded repair of environment failures (dead pins, missing directories)",
    )
    rp.add_argument(
        "--reuse-host-env",
        action="store_true",
        help="reuse the host interpreter's site-packages instead of installing fresh dependencies",
    )
    rp.add_argument("--out", default="", help="output directory (default: runs/<recipe-name>)")
    rp.add_argument("--backend", default="local", choices=["local", "conda", "docker"])
    rp.add_argument("--limit-minutes", type=int, default=None, help="hard wall-clock cap")
    rp.add_argument("--gpu", action="store_true", help="pass GPUs to the backend (docker only)")
    rp.add_argument("--json", action="store_true", help="print the result JSON to stdout")
    rp.add_argument("--quiet", action="store_true", help="suppress the terminal summary")
    return parser


def _print_summary(scorecard) -> None:
    print(render_console(scorecard))
    if scorecard.summary:
        print()
        print(scorecard.summary)


def cmd_assess(args: argparse.Namespace) -> int:
    settings = Settings.from_env()
    try:
        result = assess(
            args.paper,
            args.repo,
            settings=settings,
            use_llm=False if args.no_llm else None,
            smoke=args.smoke,
        )
    except IngestError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except NotADirectoryError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    paths = result.write(args.out)
    if args.json:
        print(result.to_json())
    elif not args.quiet:
        _print_summary(result.scorecard)
        print()
        print(f"wrote {paths['report']}")
        print(f"wrote {paths['scorecard']}")
        print(f"wrote {paths['plan']}")

    if args.fail_on:
        reached = VERDICT_ORDER.get(result.scorecard.verdict, 0)
        if reached <= VERDICT_ORDER[args.fail_on]:
            return 2
    return 0


def cmd_rules(_args: argparse.Namespace) -> int:
    print(f"{'ID':<6} {'SEVERITY':<9} TITLE")
    for rule_id, title, severity in RULES:
        print(f"{rule_id:<6} {severity:<9} {title}")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    settings = Settings.from_env()
    data_arg = (args.data or "").strip()
    if data_arg.lower() == "no":
        data_root = ""
    elif data_arg:
        data_path = Path(data_arg)
        if not data_path.is_dir():
            print(f"error: --data must be 'no' or an existing directory: {data_arg}", file=sys.stderr)
            return 1
        data_root = str(data_path.resolve())
    else:
        data_root = ""
    if args.reuse_host_env and args.backend == "docker":
        print(
            "error: --reuse-host-env cannot be combined with --backend docker; "
            "host site-packages paths are not valid inside the container",
            file=sys.stderr,
        )
        return 1
    # --manual (or PAPERREPRO_AUTONOMY=0) restores the reviewed-plan gate;
    # otherwise planning is automatic.
    manual_mode = args.manual or not settings.autonomy_enabled
    if manual_mode and not args.recipe and not args.auto:
        print("error: --manual requires --recipe FILE, or --auto with --yes", file=sys.stderr)
        return 1

    stem = Path(args.recipe).stem if args.recipe else "auto"
    out = args.out or f"runs/{stem}"
    last_assessment = None
    try:
        if args.plan_only:
            text, _ = plan_case(
                args.paper,
                args.repo,
                recipe_path=args.recipe or None,
                auto=args.auto,
                settings=settings,
                data_root=data_root,
                reuse_host_env=args.reuse_host_env,
            )
            print(text)
            return 0

        def invoke(**kwargs):
            reuse = kwargs.pop("reuse_host_env", args.reuse_host_env)
            return run_case(
                paper=args.paper,
                repo=args.repo,
                recipe_path=args.recipe or None,
                out_dir=out,
                backend=args.backend,
                limit_minutes=args.limit_minutes,
                gpu=args.gpu,
                auto=args.auto,
                confirmed=args.yes,
                repair=not args.no_repair,
                domain=args.domain,
                autonomous=not manual_mode,
                settings=settings,
                data_root=data_root,
                reuse_host_env=reuse,
                max_repairs=settings.autonomy_max_repairs if not manual_mode else MAX_ATTEMPTS,
                **kwargs,
            )

        if args.orchestrated:
            from .orchestrator import Orchestrator, TaskStore

            store = TaskStore(Path(args.task_store))
            task = store.create(
                args.paper,
                args.repo,
                out,
                {
                    "backend": args.backend,
                    "domain": args.domain,
                    "recipe": args.recipe,
                    "auto": args.auto,
                    "data": data_root,
                    "reuse_host_env": args.reuse_host_env,
                },
            )

            def runner(_task, attempt):
                nonlocal last_assessment
                store.append_event(
                    _task.id, "RUNNING", "execution attempt started", attempt=attempt
                )
                recipe_data = _task.metadata.get("planned_recipe") if not args.recipe else None
                # On resume the persisted task is authoritative, not the CLI
                # invocation that happens to be driving it now.
                reuse = bool(_task.metadata.get("reuse_host_env", args.reuse_host_env))
                if isinstance(recipe_data, dict) and recipe_data.get("eval_cmd"):
                    result = invoke(recipe_dict=recipe_data, reuse_host_env=reuse)
                else:
                    result = invoke(reuse_host_env=reuse)
                last_assessment = result
                store.append_event(
                    _task.id,
                    "RUNNING",
                    "execution attempt finished",
                    attempt=attempt,
                    status=result.status,
                )
                return result

            orchestrator = Orchestrator(store, runner=runner, max_retries=args.max_retries)
            task = orchestrator.run(task.id)
            if last_assessment is None:
                print(
                    f"error: task {task.id} ended at {task.status.value} without an assessment",
                    file=sys.stderr,
                )
                return 3
            assessment = last_assessment
            if not args.quiet:
                print(f"task {task.id}: {task.status.value}")
        else:
            assessment = invoke()
    except PlanError as exc:
        if args.plan_only:
            print(str(exc))
            return 0
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except (RecipeError, IngestError, NotADirectoryError, FileNotFoundError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    paths = assessment.write(out)
    if args.json:
        import json

        print(json.dumps(assessment.to_dict(), indent=2, ensure_ascii=False))
    elif not args.quiet:
        print(render_run_console(assessment))
        print()
        print(f"wrote {paths['report']}")
        print(f"wrote {paths['results']}")
        print(f"artifacts in {assessment.run.artifacts}")

    return 0 if assessment.run.status == "ok" else 3


def cmd_mcp(_args: argparse.Namespace) -> int:
    from .mcp_server import serve as serve_mcp

    return serve_mcp()


def cmd_web(args: argparse.Namespace) -> int:
    from .webapp import serve as serve_web

    serve_web(args.runs, port=args.port, host=args.host)
    return 0


def cmd_benchmark(args: argparse.Namespace) -> int:
    from .benchmark import evaluate_benchmark, render_benchmark_markdown

    try:
        report = evaluate_benchmark(args.manifest)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    markdown = render_benchmark_markdown(report)
    if args.out:
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / "benchmark.json").write_text(
            json.dumps(report.to_dict(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        (out / "benchmark.md").write_text(markdown, encoding="utf-8")
        print(f"wrote {out / 'benchmark.json'}")
        print(f"wrote {out / 'benchmark.md'}")
    else:
        print(markdown)
    return 0


def cmd_adapters(args: argparse.Namespace) -> int:
    from .adapters import list_adapters

    names = list_adapters()
    if args.json:
        print(json.dumps(names, ensure_ascii=False))
    else:
        print("available domain adapters:")
        for name in names:
            print(f"  - {name}")
    return 0


def cmd_tasks(args: argparse.Namespace) -> int:
    from .orchestrator import TaskStore

    tasks = TaskStore(Path(args.store)).list()
    if not tasks:
        print("no tasks")
        return 0
    for task in tasks:
        status = task.status.value if hasattr(task.status, "value") else str(task.status)
        print(f"{task.id:<20} {status:<22} {task.paper}")
    return 0


def cmd_task(args: argparse.Namespace) -> int:
    from .orchestrator import TaskStore

    store = TaskStore(Path(args.store))
    try:
        task = store.load(args.id)
    except (FileNotFoundError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    payload = task.to_dict()
    if args.events:
        payload["events"] = [event.to_dict() for event in store.events(args.id)]
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0


def cmd_queue(args: argparse.Namespace) -> int:
    from .execute.queue import TaskQueue

    queue = TaskQueue(Path(args.root), autostart=True)
    command = getattr(args, "queue_command", None)
    if command == "submit":
        try:
            job = queue.submit_run(
                paper=args.paper,
                repo=args.repo,
                recipe=args.recipe,
                out_dir=args.out or None,
                backend=args.backend,
                domain=args.domain,
                limit_minutes=args.limit_minutes,
                gpu=args.gpu,
                auto=getattr(args, "auto", False),
                reuse_host_env=getattr(args, "reuse_host_env", False),
            )
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        print(f"{job.id} {job.state}")
        return 0
    if command == "list":
        jobs = queue.list()
        if not jobs:
            print("no jobs")
            return 0
        for job in jobs:
            print(f"{job.id:<16} {job.state:<12} {job.kind:<8} {job.created_at}")
        return 0
    if command == "status":
        try:
            job = queue.get(args.id)
        except KeyError:
            print(f"error: unknown job {args.id}", file=sys.stderr)
            return 1
        payload = job.to_dict()
        if args.logs:
            payload["logs"] = queue.logs(args.id)
            payload["events"] = queue.events(args.id)
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    if command == "cancel":
        try:
            job = queue.cancel(args.id)
        except KeyError:
            print(f"error: unknown job {args.id}", file=sys.stderr)
            return 1
        print(f"{job.id} {job.state}")
        return 0
    print("usage: paperrepro queue [--root DIR] {submit,list,status,cancel} ...")
    return 0


def cmd_batch(args: argparse.Namespace) -> int:
    """Run several paper/release pairs from a small JSON manifest."""
    import json

    try:
        raw = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"error: could not read manifest: {exc}", file=sys.stderr)
        return 1
    if not isinstance(raw, list) or not raw:
        print("error: manifest must be a non-empty JSON array", file=sys.stderr)
        return 1

    out_root = Path(args.out_root)
    out_root.mkdir(parents=True, exist_ok=True)
    results: list[dict] = []

    for idx, item in enumerate(raw, start=1):
        name = str((item.get("name") or f"task-{idx}") if isinstance(item, dict) else f"task-{idx}")
        if not isinstance(item, dict) or not item.get("paper") or not item.get("repo"):
            results.append({"name": name, "status": "FAILED", "error": "paper and repo are required"})
            continue
        out = out_root / name
        try:
            if args.orchestrated:
                from .orchestrator import Orchestrator, TaskStore

                store = TaskStore(out_root / "tasks")
                task = store.create(
                    item["paper"], item["repo"], str(out), {"name": name}
                )

                def runner(_task, _attempt, entry=item, target=out):
                    return run_case(
                        paper=entry["paper"],
                        repo=entry["repo"],
                        recipe_path=entry.get("recipe") or None,
                        out_dir=target,
                        backend=args.backend,
                        limit_minutes=args.limit_minutes,
                        auto=bool(entry.get("auto", False)),
                        confirmed=bool(args.yes or entry.get("yes", False)),
                    )

                orchestrator = Orchestrator(store, runner=runner)
                final = orchestrator.run(task.id)
                results.append(
                    {
                        "name": name,
                        "status": final.status.value,
                        "task_id": task.id,
                        "report": str(out / "run_report.md"),
                    }
                )
            else:
                assessment = run_case(
                    paper=item["paper"],
                    repo=item["repo"],
                    recipe_path=item.get("recipe") or None,
                    out_dir=out,
                    backend=args.backend,
                    limit_minutes=args.limit_minutes,
                    auto=bool(item.get("auto", False)),
                    confirmed=args.yes or bool(item.get("yes", False)),
                )
                paths = assessment.write(out)
                results.append(
                    {
                        "name": name,
                        "status": assessment.status,
                        "run": assessment.run.status,
                        "report": str(paths["report"]),
                    }
                )
        except Exception as exc:  # noqa: BLE001 - a batch must report each item
            results.append({"name": name, "status": "FAILED", "error": str(exc)})

    out_root.mkdir(parents=True, exist_ok=True)
    (out_root / "batch_results.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    for row in results:
        print(f"{row['name']:<24} {row['status']:<24} {row.get('error', '')}")
    return 0 if all(row["status"] not in {"FAILED", "BLOCKED", "NOT_REPRODUCED"} for row in results) else 3


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command in (None, "version"):
        if args.command == "version":
            print(f"paperrepro {__version__}")
            return 0
        parser.print_help()
        return 0
    if args.command == "assess":
        return cmd_assess(args)
    if args.command == "rules":
        return cmd_rules(args)
    if args.command == "run":
        return cmd_run(args)
    if args.command == "batch":
        return cmd_batch(args)
    if args.command == "queue":
        return cmd_queue(args)
    if args.command == "benchmark":
        return cmd_benchmark(args)
    if args.command == "adapters":
        return cmd_adapters(args)
    if args.command == "tasks":
        return cmd_tasks(args)
    if args.command == "task":
        return cmd_task(args)
    if args.command == "mcp":
        return cmd_mcp(args)
    if args.command == "web":
        return cmd_web(args)
    parser.print_help()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
