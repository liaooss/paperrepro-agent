"""A read-only web view over run and task directories.

A run writes a directory: ``run_report.md``, ``results.json`` and raw logs. An
orchestrator writes ``tasks/<id>/task.json`` and ``events.jsonl``. This module
serves that evidence, and nothing else. It is a viewer, not a console: there is
no way to start a run from the browser, and every requested path is resolved
under the configured root before it is opened.

Standard library only, bound to localhost by default.
"""

from __future__ import annotations

import html
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote, urlparse

from .mcp_server import iter_tasks, read_events, read_task

__all__ = ["render_markdown", "serve", "make_server", "index_rows"]

_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
_TABLE_SEP = re.compile(r"^\s*\|?[\s:-]+\|[\s:|-]+\|?\s*$")
_LIST_ITEM = re.compile(r"^\s*[-*]\s+(.*)$")
_ORDERED_ITEM = re.compile(r"^\s*\d+\.\s+(.*)$")
_SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_MARKDOWN_SUFFIXES = {".md", ".txt", ".log", ".json", ".jsonl"}
_REPORT_FILES = (
    "run_report.md",
    "report.md",
    "evaluation.md",
    "evaluation_report.md",
    "reproduction_plan.md",
)


def _inline(text: str) -> str:
    escaped = html.escape(text, quote=False)
    escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
    escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
    return escaped


def render_markdown(text: str) -> str:
    """A deliberately small Markdown subset: headings, tables, code, lists."""
    lines = text.splitlines()
    out: list[str] = []
    i = 0
    in_code = False
    while i < len(lines):
        line = lines[i]

        if line.strip().startswith("```"):
            if in_code:
                out.append("</code></pre>")
                in_code = False
            else:
                out.append("<pre><code>")
                in_code = True
            i += 1
            continue
        if in_code:
            out.append(html.escape(line, quote=False))
            i += 1
            continue

        heading = _HEADING.match(line)
        if heading:
            level = len(heading.group(1))
            out.append(f"<h{level}>{_inline(heading.group(2))}</h{level}>")
            i += 1
            continue

        # Pipe table: header row followed by a separator row.
        if "|" in line and i + 1 < len(lines) and _TABLE_SEP.match(lines[i + 1]):
            header = [c.strip() for c in line.strip().strip("|").split("|")]
            out.append("<table><thead><tr>")
            out.extend(f"<th>{_inline(c)}</th>" for c in header)
            out.append("</tr></thead><tbody>")
            j = i + 2
            while j < len(lines) and "|" in lines[j] and lines[j].strip():
                cells = [c.strip() for c in lines[j].strip().strip("|").split("|")]
                out.append("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in cells) + "</tr>")
                j += 1
            out.append("</tbody></table>")
            i = j
            continue

        if line.startswith("> "):
            out.append(f"<blockquote>{_inline(line[2:])}</blockquote>")
            i += 1
            continue

        item = _LIST_ITEM.match(line) or _ORDERED_ITEM.match(line)
        if item:
            out.append("<ul>")
            while i < len(lines):
                match = _LIST_ITEM.match(lines[i]) or _ORDERED_ITEM.match(lines[i])
                if not match:
                    break
                out.append(f"<li>{_inline(match.group(1))}</li>")
                i += 1
            out.append("</ul>")
            continue

        if line.strip():
            out.append(f"<p>{_inline(line)}</p>")
        i += 1

    if in_code:
        out.append("</code></pre>")
    return "\n".join(out)


def index_rows(root: Path) -> list[dict[str, Any]]:
    """One row per run directory under ``root``."""
    rows: list[dict[str, Any]] = []
    if not root.is_dir():
        return rows
    for entry in sorted(root.iterdir()):
        if not entry.is_dir():
            continue
        report = next((p for p in (entry / "run_report.md", entry / "report.md") if p.exists()), None)
        results = entry / "results.json"
        if report is None and not results.exists():
            continue
        status = ""
        metrics: dict[str, Any] = {}
        if results.exists():
            try:
                data = json.loads(results.read_text(encoding="utf-8"))
                status = data.get("status", "")
                metrics = (data.get("run") or {}).get("metrics", {}) or {}
            except ValueError:
                status = "unreadable"
        rows.append(
            {
                "name": entry.name,
                "status": status,
                "metrics": metrics,
                "has_report": report is not None,
            }
        )
    return rows


def _page(title: str, body: str) -> str:
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{html.escape(title)}</title>"
        "<style>"
        "body{font:15px/1.6 -apple-system,Segoe UI,sans-serif;max-width:980px;margin:2rem auto;padding:0 1rem;color:#1b1f24}"
        "pre{background:#f6f8fa;padding:1rem;overflow:auto;border-radius:6px}"
        "code{background:#f6f8fa;padding:.1rem .3rem;border-radius:4px}"
        "table{border-collapse:collapse;margin:1rem 0}th,td{border:1px solid #d0d7de;padding:.35rem .6rem;text-align:left}"
        "th{background:#f6f8fa}blockquote{border-left:3px solid #d0d7de;margin:0;padding-left:1rem;color:#57606a}"
        "a{color:#0969da;text-decoration:none}a:hover{text-decoration:underline}"
        "</style></head><body>"
        f"<h1>{html.escape(title)}</h1>{body}"
        "<hr><p style='color:#57606a'>PaperRepro - read-only view</p>"
        "</body></html>"
    )


def _esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


def _under(root: Path, relative: str) -> Path | None:
    """Resolve ``relative`` under ``root`` or return None for traversal."""
    if not relative or relative.startswith(("/", "\\")):
        return None
    target = (root / relative).resolve()
    try:
        target.relative_to(root)
    except ValueError:
        return None
    return target


def _segment(value: str) -> bool:
    return bool(_SAFE_ID.fullmatch(value)) and value not in {".", ".."}


def _task_root(root: Path) -> Path:
    tasks = root / "tasks"
    return tasks if tasks.is_dir() else root


def _bar_chart(outcomes: list[dict[str, Any]]) -> str:
    """A tiny inline SVG comparing paper and measured values, no libraries."""

    def number(value: Any) -> float | None:
        if isinstance(value, bool):
            return None
        if isinstance(value, (int, float)):
            return float(value)
        match = re.search(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", str(value))
        return float(match.group()) if match else None

    pairs: list[tuple[str, float | None, float | None]] = []
    for outcome in outcomes:
        claim = str(outcome.get("claim_id", "?"))
        pairs.append((claim, number(outcome.get("paper_value")), number(outcome.get("measured"))))
    if not pairs:
        return ""

    scale = max((abs(v) for _, p, m in pairs for v in (p, m) if v is not None), default=1.0) or 1.0
    label_width = 140
    bar_width = 280
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{label_width + bar_width + 90}" '
        f'height="{len(pairs) * 40 + 26}" role="img" aria-label="paper versus measured values">',
        '<text x="4" y="14" font-size="12" fill="#1b1f24">blue = paper, green = measured</text>',
    ]
    for index, (claim, paper, measured) in enumerate(pairs):
        top = 24 + index * 40
        parts.append(f'<text x="4" y="{top + 20}" font-size="11">{_esc(claim)}</text>')
        for row, value in enumerate((paper, measured)):
            y = top + row * 15
            width = 0.0 if value is None else max(2.0, abs(value) / scale * bar_width)
            color = "#0969da" if row == 0 else "#1a7f37"
            parts.append(
                f'<rect x="{label_width}" y="{y}" width="{width:.1f}" height="10" fill="{color}"></rect>'
            )
            label = "n/a" if value is None else f"{value:.4g}"
            parts.append(
                f'<text x="{label_width + width + 6:.1f}" y="{y + 9}" font-size="11">{_esc(label)}</text>'
            )
    parts.append("</svg>")
    return "".join(parts)


def _tasks_page(root: Path) -> str:
    tasks = iter_tasks(_task_root(root))
    rows = "".join(
        f"<tr><td><a href='/tasks/{quote(str(t['id']), safe='')}'>{_esc(t['id'])}</a></td>"
        f"<td>{_esc(t['status'])}</td>"
        f"<td>{_esc(t.get('updated_at', ''))}</td>"
        f"<td>{_esc(t.get('attempts', 0))}</td>"
        f"<td><code>{_esc(t.get('paper', ''))}</code></td></tr>"
        for t in tasks
    )
    body = (
        f"<p>{len(tasks)} task(s) under <code>{_esc(str(_task_root(root)))}</code></p>"
        "<table><thead><tr><th>Task</th><th>Status</th><th>Updated</th><th>Attempts</th>"
        f"<th>Paper</th></tr></thead><tbody>{rows}</tbody></table>"
        "<p><a href='/reports'>Reports</a> · <a href='/'>Runs</a></p>"
    )
    return _page("PaperRepro tasks", body)


def _task_page(task_id: str, task_dir: Path) -> str:
    task = read_task(task_dir)
    events = read_events(task_dir)
    meta_rows = "".join(
        f"<tr><th>{_esc(key)}</th><td><code>{_esc(json.dumps(value, ensure_ascii=False, default=str))}</code></td></tr>"
        for key, value in task.items()
        if key != "evidence_paths"
    )
    event_rows = "".join(
        "<tr>"
        f"<td>{_esc(event.get('ts', ''))}</td>"
        f"<td>{_esc(event.get('state', ''))}</td>"
        f"<td>{_esc(event.get('level', 'info'))}</td>"
        f"<td>{_esc(event.get('message', ''))}</td>"
        f"<td><code>{_esc(json.dumps(event.get('data', {}), ensure_ascii=False, default=str))}</code></td>"
        "</tr>"
        for event in events
    )
    evidence = "".join(f"<li><code>{_esc(path)}</code></li>" for path in task.get("evidence_paths", []))
    body = (
        f"<p>Status: <strong>{_esc(task.get('status', 'UNKNOWN'))}</strong></p>"
        f"<table><tbody>{meta_rows}</tbody></table>"
        "<h2>Events</h2>"
        "<table><thead><tr><th>Time</th><th>State</th><th>Level</th><th>Message</th>"
        f"<th>Data</th></tr></thead><tbody>{event_rows}</tbody></table>"
        "<h2>Evidence paths</h2>"
        f"<ul>{evidence}</ul>"
        "<p><a href='/tasks'>All tasks</a></p>"
    )
    return _page(f"Task {task_id}", body)


def _compare_page(run_id: str, results: dict[str, Any]) -> str:
    outcomes = results.get("outcomes") or []
    rows = "".join(
        "<tr>"
        f"<td>{_esc(o.get('claim_id', ''))}</td>"
        f"<td>{_esc(o.get('metric', ''))}</td>"
        f"<td>{_esc(o.get('paper_value', ''))}</td>"
        f"<td>{_esc(o.get('measured', ''))}</td>"
        f"<td>{_esc(o.get('delta', ''))}</td>"
        f"<td>{_esc(o.get('status', ''))}</td>"
        "</tr>"
        for o in outcomes
        if isinstance(o, dict)
    )
    chart = _bar_chart([o for o in outcomes if isinstance(o, dict)])
    body = (
        f"<p>Run: <code>{_esc(run_id)}</code> · status {_esc(results.get('status', '?'))}</p>"
        "<table><thead><tr><th>Claim</th><th>Metric</th><th>Paper</th><th>Measured</th>"
        f"<th>Delta</th><th>Status</th></tr></thead><tbody>{rows}</tbody></table>"
        "<h2>Paper vs measured</h2>"
        f"{chart if chart else '<p>No numeric outcomes to chart.</p>'}"
        "<p><a href='/'>Back to runs</a></p>"
    )
    return _page(f"Compare {run_id}", body)


def _reports_page(root: Path) -> str:
    reports: list[tuple[str, str]] = []
    for entry in sorted(root.iterdir()) if root.is_dir() else []:
        if not entry.is_dir():
            continue
        for name in _REPORT_FILES:
            if (entry / name).is_file():
                reports.append((entry.name, name))
    task_root = _task_root(root)
    for task in iter_tasks(task_root):
        task_dir = Path(task["task_dir"])
        for name in ("evaluation.md", "report.md", "run_report.md", "plan.md"):
            if (task_dir / name).is_file():
                reports.append((f"tasks/{task['id']}", name))
    rows = "".join(
        f"<tr><td>{_esc(container)}</td><td>{_esc(name)}</td>"
        f"<td><a href='/file/{quote(container, safe='/')}/{quote(name, safe='')}'>open</a></td></tr>"
        for container, name in reports
    )
    body = (
        f"<p>{len(reports)} readable report(s) under <code>{_esc(str(root))}</code></p>"
        "<table><thead><tr><th>Source</th><th>Report</th><th>Link</th></tr></thead>"
        f"<tbody>{rows}</tbody></table>"
        "<p><a href='/'>Runs</a> · <a href='/tasks'>Tasks</a></p>"
    )
    return _page("PaperRepro reports", body)


def make_server(root: Path, port: int = 0, host: str = "127.0.0.1") -> ThreadingHTTPServer:
    if host not in {"127.0.0.1", "localhost"}:
        raise ValueError("the web view may only bind to 127.0.0.1 (or localhost)")
    root = Path(root).expanduser().resolve()

    class Handler(BaseHTTPRequestHandler):
        server_version = "PaperReproWeb/1.0"

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return  # keep stdout clean

        def _send(self, body: str, status: int = 200, content_type: str = "text/html; charset=utf-8") -> None:
            payload = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self) -> None:  # noqa: N802 - http.server API
            path = unquote(urlparse(self.path).path)

            if path in {"/", "/index.html"}:
                rows = index_rows(root)
                items = "".join(
                    f"<tr><td><a href='/run/{html.escape(r['name'], quote=True)}'>{html.escape(r['name'])}</a></td>"
                    f"<td>{html.escape(str(r['status']))}</td>"
                    f"<td><code>{html.escape(json.dumps(r['metrics']))}</code></td></tr>"
                    for r in rows
                )
                body = (
                    f"<p>{len(rows)} run(s) under <code>{html.escape(str(root))}</code></p>"
                    "<table><thead><tr><th>Run</th><th>Status</th><th>Metrics</th></tr></thead>"
                    f"<tbody>{items}</tbody></table>"
                    "<p><a href='/tasks'>Tasks</a> · <a href='/reports'>Reports</a></p>"
                )
                return self._send(_page("PaperRepro runs", body))

            if path == "/api/runs":
                return self._send(
                    json.dumps(index_rows(root), indent=2),
                    content_type="application/json; charset=utf-8",
                )

            if path.startswith("/api/run/"):
                name = path[len("/api/run/") :].strip("/")
                target = _under(root, name)
                payload = target / "results.json" if target else None
                if payload is None or not payload.is_file():
                    return self._send("not found", 404)
                return self._send(
                    payload.read_text(encoding="utf-8"), content_type="application/json; charset=utf-8"
                )

            if path.startswith("/run/"):
                name = path[len("/run/") :].strip("/")
                directory = _under(root, name)
                if directory is None or not directory.is_dir():
                    return self._send("not found", 404)
                for candidate in ("run_report.md", "report.md"):
                    if (directory / candidate).is_file():
                        markdown = (directory / candidate).read_text(encoding="utf-8", errors="replace")
                        return self._send(_page(name, render_markdown(markdown)))
                return self._send(f"<p>no report in {html.escape(name)}</p>", 404)

            if path.startswith("/compare/"):
                name = path[len("/compare/") :].strip("/")
                directory = _under(root, name)
                if directory is None or not directory.is_dir():
                    return self._send("not found", 404)
                payload = directory / "results.json"
                if not payload.is_file():
                    payload = directory / "run.json"
                if not payload.is_file():
                    return self._send("not found", 404)
                try:
                    data = json.loads(payload.read_text(encoding="utf-8"))
                except ValueError:
                    return self._send("not found", 404)
                return self._send(_compare_page(name, data))

            if path == "/tasks":
                return self._send(_tasks_page(root))

            if path.startswith("/tasks/"):
                task_id = path[len("/tasks/") :].strip("/")
                if not _segment(task_id):
                    return self._send("not found", 404)
                target = _under(_task_root(root), task_id)
                if target is None or not target.is_dir():
                    return self._send("not found", 404)
                return self._send(_task_page(task_id, target))

            if path == "/reports":
                return self._send(_reports_page(root))

            if path.startswith("/file/"):
                relative = path[len("/file/") :].strip("/")
                target = _under(root, relative)
                if target is None or not target.is_file() or target.suffix.lower() not in _MARKDOWN_SUFFIXES:
                    return self._send("not found", 404)
                text = target.read_text(encoding="utf-8", errors="replace")
                body = (
                    render_markdown(text)
                    if target.suffix.lower() == ".md"
                    else f"<pre>{html.escape(text)}</pre>"
                )
                return self._send(_page(target.name, body))

            return self._send("not found", 404)

    return ThreadingHTTPServer((host, port), Handler)


def serve(runs_dir: str | Path, port: int = 8765, host: str = "127.0.0.1") -> None:
    server = make_server(Path(runs_dir), port=port, host=host)
    url = f"http://{host}:{server.server_address[1]}/"
    print(f"PaperRepro web view: {url}")
    print(f"serving {Path(runs_dir).resolve()} (read-only, Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        server.server_close()
