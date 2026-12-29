"""A localhost web view over run/task directories and the shared job queue.

A run writes a directory: ``run_report.md``, ``results.json`` and raw logs. An
orchestrator writes ``tasks/<id>/task.json`` and ``events.jsonl``. This module
serves that evidence and exposes a small, fixed-argv queue console: runs can be
submitted, observed and cancelled, but the browser never supplies a shell
command. Every file path is resolved under the configured root.

Standard library only, bound to localhost by default.
"""

from __future__ import annotations

import html
import json
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, unquote, urlparse

from .execute.queue import QueueJob, TaskQueue
from .mcp_server import iter_tasks, read_events, read_task

__all__ = ["render_markdown", "serve", "make_server", "index_rows"]

_MAX_BODY = 1024 * 1024
_SUBMIT_FIELDS = {
    "paper",
    "repo",
    "recipe",
    "auto",
    "backend",
    "limit_minutes",
    "gpu",
    "domain",
    "out_dir",
}
_BLOCKED_FIELDS = {"command", "argv", "shell"}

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
    if tasks.is_dir():
        return tasks
    dot_tasks = root / ".paperrepro-tasks" / "tasks"
    if dot_tasks.is_dir():
        return dot_tasks
    return root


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
        try:
            rel_dir = task_dir.resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            continue
        for name in ("evaluation.md", "report.md", "run_report.md", "plan.md"):
            if (task_dir / name).is_file():
                reports.append((rel_dir, name))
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


def _queue_page(queue: TaskQueue) -> str:
    jobs = queue.list()
    rows = "".join(
        "<tr>"
        f"<td><a href='/queue/{quote(job.id, safe='')}'>{_esc(job.id)}</a></td>"
        f"<td>{_esc(job.state)}</td><td>{_esc(job.kind)}</td><td>{_esc(job.created_at)}</td>"
        "</tr>"
        for job in jobs
    )
    form = (
        "<h2>Submit a run</h2>"
        "<form id='queue-form'>"
        "<label>Paper <input name='paper' required></label> "
        "<label>Repo <input name='repo' required></label> "
        "<label>Recipe <input name='recipe' placeholder='optional (auto-plan)'></label> "
        "<label>Backend <input name='backend' value='local'></label> "
        "<label>Domain <input name='domain' value='auto'></label> "
        "<label>Limit (min) <input name='limit_minutes' type='number' min='1'></label> "
        "<label><input name='gpu' type='checkbox'> GPU</label> "
        "<label>Output dir <input name='out_dir'></label> "
        "<button type='submit'>Submit</button></form>"
        "<p id='queue-error' style='color:#cf222e'></p>"
    )
    script = """
<script>
(function () {
  var body = document.getElementById('queue-body');
  function td(text) { var cell = document.createElement('td'); cell.textContent = text; return cell; }
  function render(jobs) {
    body.textContent = '';
    jobs.forEach(function (job) {
      var row = document.createElement('tr');
      var linkCell = td('');
      var link = document.createElement('a');
      link.href = '/queue/' + encodeURIComponent(job.id);
      link.textContent = job.id;
      linkCell.appendChild(link);
      row.appendChild(linkCell);
      row.appendChild(td(job.state));
      row.appendChild(td(job.kind));
      row.appendChild(td(job.created_at || ''));
      body.appendChild(row);
    });
  }
  function refresh() {
    fetch('/api/queue').then(function (response) { return response.json(); })
      .then(render).catch(function () {});
  }
  setInterval(refresh, 2000);
  refresh();

  var form = document.getElementById('queue-form');
  form.addEventListener('submit', function (event) {
    event.preventDefault();
    var data = new FormData(form);
    var payload = {
      paper: data.get('paper'), repo: data.get('repo'), recipe: data.get('recipe'),
      backend: data.get('backend') || 'local', domain: data.get('domain') || 'auto',
      gpu: data.has('gpu')
    };
    if (data.get('limit_minutes')) payload.limit_minutes = Number(data.get('limit_minutes'));
    if (data.get('out_dir')) payload.out_dir = data.get('out_dir');
    fetch('/api/queue', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(payload)
    }).then(function (response) {
      if (!response.ok) throw new Error('submit failed');
      return response.json();
    }).then(function (job) {
      window.location = '/queue/' + encodeURIComponent(job.id);
    }).catch(function (error) {
      document.getElementById('queue-error').textContent = error.message;
    });
  });
})();
</script>
"""
    body = (
        f"<p>{len(jobs)} queue job(s) under <code>{_esc(str(queue.root))}</code></p>"
        "<table><thead><tr><th>Job</th><th>State</th><th>Kind</th><th>Created</th></tr></thead>"
        f"<tbody id='queue-body'>{rows}</tbody></table>{form}{script}"
        "<p><a href='/'>Runs</a> · <a href='/tasks'>Tasks</a></p>"
    )
    return _page("PaperRepro queue", body)


def _queue_detail_page(queue: TaskQueue, job: QueueJob, events: list[dict[str, Any]]) -> str:
    job_url = json.dumps(f"/api/queue/{job.id}")
    logs_url = json.dumps(f"/api/queue/{job.id}/logs?tail=200")
    cancel_url = json.dumps(f"/api/queue/{job.id}/cancel")
    meta_rows = "".join(
        f"<tr><th>{_esc(key)}</th><td><code>{_esc(json.dumps(value, ensure_ascii=False, default=str))}</code></td></tr>"
        for key, value in job.metadata.items()
    )
    event_rows = "".join(
        "<tr>"
        f"<td>{_esc(event.get('ts', ''))}</td>"
        f"<td>{_esc(event.get('state', ''))}</td>"
        f"<td>{_esc(event.get('message', ''))}</td>"
        "</tr>"
        for event in events
    )
    logs = queue.logs(job.id)
    script = f"""
<script>
(function () {{
  var jobUrl = {job_url};
  var logsUrl = {logs_url};
  var cancelUrl = {cancel_url};
  var state = document.getElementById('queue-state');
  var eventBody = document.getElementById('queue-events');
  var logBox = document.getElementById('queue-logs');
  function td(text) {{ var cell = document.createElement('td'); cell.textContent = text; return cell; }}
  function refresh() {{
    fetch(jobUrl).then(function (response) {{ return response.json(); }})
      .then(function (job) {{
        state.textContent = job.state;
        eventBody.textContent = '';
        (job.events || []).forEach(function (event) {{
          var row = document.createElement('tr');
          row.appendChild(td(event.ts || ''));
          row.appendChild(td(event.state || ''));
          row.appendChild(td(event.message || ''));
          eventBody.appendChild(row);
        }});
      }}).catch(function () {{}});
    fetch(logsUrl)
      .then(function (response) {{ return response.json(); }})
      .then(function (data) {{ logBox.textContent = data.logs || ''; }}).catch(function () {{}});
  }}
  setInterval(refresh, 2000);
  refresh();
  document.getElementById('queue-cancel').addEventListener('click', function () {{
    fetch(cancelUrl, {{method: 'POST'}})
      .then(refresh).catch(function () {{}});
  }});
}})();
</script>
"""
    body = (
        f"<p>State: <strong id='queue-state'>{_esc(job.state)}</strong></p>"
        f"<p>Kind: <code>{_esc(job.kind)}</code> · Created: {_esc(job.created_at)}</p>"
        f"<button id='queue-cancel' type='button'>Cancel job</button>"
        f"<h2>Metadata</h2><table><tbody>{meta_rows}</tbody></table>"
        "<h2>Events</h2>"
        "<table><thead><tr><th>Time</th><th>State</th><th>Message</th></tr></thead>"
        f"<tbody id='queue-events'>{event_rows}</tbody></table>"
        f"<h2>Logs</h2><pre id='queue-logs'>{html.escape(logs, quote=False)}</pre>"
        f"{script}<p><a href='/queue'>All queue jobs</a></p>"
    )
    return _page(f"Queue job {job.id}", body)


def _queue_job_payload(queue: TaskQueue, job: QueueJob) -> dict[str, Any]:
    payload = job.to_dict()
    payload["events"] = queue.events(job.id)
    return payload


class _QueueServer(ThreadingHTTPServer):
    def __init__(self, address: Any, handler: Any, queue: TaskQueue) -> None:
        self.queue = queue
        super().__init__(address, handler)

    def server_close(self) -> None:
        try:
            self.queue.stop()
        finally:
            super().server_close()


def make_server(root: Path, port: int = 0, host: str = "127.0.0.1") -> ThreadingHTTPServer:
    if host not in {"127.0.0.1", "localhost"}:
        raise ValueError("the web view may only bind to 127.0.0.1 (or localhost)")
    root = Path(root).expanduser().resolve()
    queue_root = Path(os.environ.get("PAPERREPRO_QUEUE_DIR") or (root / ".queue")).expanduser().resolve()
    queue = TaskQueue(queue_root)
    queue.start()

    class Handler(BaseHTTPRequestHandler):
        server_version = "PaperReproWeb/1.0"

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return  # keep stdout clean

        def _send(self, body: str, status: int = 200, content_type: str = "text/html; charset=utf-8") -> None:
            payload = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(payload)

        def _is_loopback_host(self, value: str) -> bool:
            host_only = (value or "").strip().lower()
            if host_only.startswith("["):
                host_only = host_only.split("]", 1)[0] + "]"
            else:
                host_only = host_only.split(":", 1)[0]
            return host_only in {"127.0.0.1", "localhost", "[::1]", "::1"}

        def _check_request_origin(self) -> bool:
            """Defend against DNS rebinding and cross-origin CSRF POSTs."""
            host_hdr = self.headers.get("Host")
            origin = self.headers.get("Origin")
            bad_reason = ""
            if host_hdr and not self._is_loopback_host(host_hdr):
                bad_reason = "forbidden Host header"
            elif origin:
                parsed_host = (urlparse(origin).hostname or "").lower()
                if parsed_host not in {"127.0.0.1", "localhost", "::1"}:
                    bad_reason = "forbidden cross-origin request"
            if bad_reason:
                # Drain small unread POST bodies so Windows clients receive 403 instead of RST.
                try:
                    length = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    length = 0
                if 0 < length <= 65536:
                    try:
                        self.rfile.read(length)
                    except OSError:
                        pass
                self._send(bad_reason, 403)
                return False
            return True

        def _send_json(self, payload: Any, status: int = 200) -> None:
            self._send(
                json.dumps(payload, ensure_ascii=False, default=str),
                status=status,
                content_type="application/json; charset=utf-8",
            )

        def _job_or_404(self, job_id: str) -> QueueJob | None:
            if "/" in job_id or "\\" in job_id or not job_id:
                return None
            try:
                return queue.get(job_id)
            except (KeyError, ValueError, OSError):
                return None

        def _read_json_body(self) -> dict[str, Any] | None:
            content_type = self.headers.get("Content-Type", "")
            if content_type.split(";")[0].strip().lower() != "application/json":
                self._send("expected application/json", 415)
                return None
            length_header = self.headers.get("Content-Length")
            if length_header is None:
                self._send("Content-Length required", 411)
                return None
            try:
                length = int(length_header)
            except ValueError:
                self._send("invalid Content-Length", 400)
                return None
            if length < 0:
                self._send("invalid Content-Length", 400)
                return None
            if length > _MAX_BODY:
                self._send("request body too large", 413)
                return None
            raw = self.rfile.read(length)
            try:
                payload = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                self._send("invalid JSON body", 400)
                return None
            if not isinstance(payload, dict):
                self._send("JSON body must be an object", 400)
                return None
            return payload

        def do_GET(self) -> None:  # noqa: N802 - http.server API
            if not self._check_request_origin():
                return
            path = unquote(urlparse(self.path).path)

            if path in {"/", "/index.html"}:
                rows = index_rows(root)
                items = "".join(
                    f"<tr><td><a href='/run/{quote(str(r['name']), safe='')}'>{html.escape(r['name'])}</a></td>"
                    f"<td>{html.escape(str(r['status']))}</td>"
                    f"<td><code>{html.escape(json.dumps(r['metrics']))}</code></td></tr>"
                    for r in rows
                )
                body = (
                    f"<p>{len(rows)} run(s) under <code>{html.escape(str(root))}</code></p>"
                    "<table><thead><tr><th>Run</th><th>Status</th><th>Metrics</th></tr></thead>"
                    f"<tbody>{items}</tbody></table>"
                    "<p><a href='/queue'>Queue</a> · <a href='/tasks'>Tasks</a> · <a href='/reports'>Reports</a></p>"
                )
                return self._send(_page("PaperRepro runs", body))

            if path == "/api/runs":
                return self._send(
                    json.dumps(index_rows(root), indent=2),
                    content_type="application/json; charset=utf-8",
                )

            if path == "/api/queue":
                return self._send_json([job.to_dict() for job in queue.list()])

            if path.startswith("/api/queue/"):
                remainder = path[len("/api/queue/") :]
                if remainder.endswith("/logs"):
                    job_id = remainder[: -len("/logs")].strip("/")
                    if self._job_or_404(job_id) is None:
                        return self._send("not found", 404)
                    query = parse_qs(urlparse(self.path).query)
                    tail_value = query.get("tail", ["200"])[0]
                    try:
                        tail = int(tail_value)
                    except ValueError:
                        return self._send("invalid tail", 400)
                    if tail < 0 or tail > 10000:
                        return self._send("invalid tail", 400)
                    return self._send_json({"job_id": job_id, "logs": queue.logs(job_id, tail=tail)})
                if "/" in remainder:
                    return self._send("not found", 404)
                job = self._job_or_404(remainder)
                if job is None:
                    return self._send("not found", 404)
                return self._send_json(_queue_job_payload(queue, job))

            if path.startswith("/api/run/"):
                name = path[len("/api/run/") :].strip("/")
                if not _segment(name):
                    return self._send("not found", 404)
                target = _under(root, name)
                payload = target / "results.json" if target else None
                if payload is None or not payload.is_file():
                    return self._send("not found", 404)
                return self._send(
                    payload.read_text(encoding="utf-8"), content_type="application/json; charset=utf-8"
                )

            if path.startswith("/run/"):
                name = path[len("/run/") :].strip("/")
                if not _segment(name):
                    return self._send("not found", 404)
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
                if not _segment(name):
                    return self._send("not found", 404)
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
                if not isinstance(data, dict):
                    return self._send("not found", 404)
                return self._send(_compare_page(name, data))

            if path == "/queue":
                return self._send(_queue_page(queue))

            if path.startswith("/queue/"):
                remainder = path[len("/queue/") :]
                if "/" in remainder:
                    return self._send("not found", 404)
                job = self._job_or_404(remainder)
                if job is None:
                    return self._send("not found", 404)
                return self._send(_queue_detail_page(queue, job, queue.events(remainder)))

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
                first_seg = relative.replace("\\", "/").split("/", 1)[0]
                if first_seg in {".queue", ".paperrepro-venv", ".paperrepro-tmp"}:
                    return self._send("not found", 404)
                target = _under(root, relative)
                if target is None or not target.is_file() or target.suffix.lower() not in _MARKDOWN_SUFFIXES:
                    return self._send("not found", 404)
                try:
                    if target.stat().st_size > 5 * 1024 * 1024:
                        return self._send("file too large", 413)
                except OSError:
                    return self._send("not found", 404)
                text = target.read_text(encoding="utf-8", errors="replace")
                body = (
                    render_markdown(text)
                    if target.suffix.lower() == ".md"
                    else f"<pre>{html.escape(text)}</pre>"
                )
                return self._send(_page(target.name, body))

            return self._send("not found", 404)

        def do_POST(self) -> None:  # noqa: N802 - http.server API
            if not self._check_request_origin():
                return
            length_header = self.headers.get("Content-Length")
            if length_header is not None:
                try:
                    length = int(length_header)
                except ValueError:
                    return self._send("invalid Content-Length", 400)
                if length < 0:
                    return self._send("invalid Content-Length", 400)
                if length > _MAX_BODY:
                    return self._send("request body too large", 413)
            path = unquote(urlparse(self.path).path)

            if path == "/api/queue":
                payload = self._read_json_body()
                if payload is None:
                    return
                blocked = _BLOCKED_FIELDS.intersection(payload)
                if blocked:
                    self._send("command/argv/shell are not allowed: fixed argv only", 400)
                    return
                unknown = set(payload) - _SUBMIT_FIELDS
                if unknown:
                    self._send("unknown field(s): " + ", ".join(sorted(unknown)), 400)
                    return
                missing = [
                    key
                    for key in ("paper", "repo")
                    if not isinstance(payload.get(key), str) or not payload[key].strip()
                ]
                if missing:
                    self._send("missing or invalid field(s): " + ", ".join(missing), 400)
                    return
                if payload.get("recipe") is not None and (
                    not isinstance(payload["recipe"], str) or not payload["recipe"].strip()
                ):
                    self._send("recipe must be a non-empty string when provided", 400)
                    return

                kwargs: dict[str, Any] = {
                    "paper": payload["paper"],
                    "repo": payload["repo"],
                    "recipe": payload.get("recipe") or None,
                }
                for key in ("backend", "domain", "out_dir"):
                    if key in payload:
                        if not isinstance(payload[key], str):
                            self._send(f"{key} must be a string", 400)
                            return
                        kwargs[key] = payload[key]
                if "limit_minutes" in payload:
                    value = payload["limit_minutes"]
                    if isinstance(value, bool) or not isinstance(value, int):
                        self._send("limit_minutes must be an integer", 400)
                        return
                    kwargs["limit_minutes"] = value
                if "gpu" in payload:
                    if not isinstance(payload["gpu"], bool):
                        self._send("gpu must be a boolean", 400)
                        return
                    kwargs["gpu"] = payload["gpu"]
                if "auto" in payload:
                    if not isinstance(payload["auto"], bool):
                        self._send("auto must be a boolean", 400)
                        return
                    kwargs["auto"] = payload["auto"]

                try:
                    job = queue.submit_run(**kwargs)
                except (ValueError, OSError) as exc:
                    self._send(str(exc), 400)
                    return
                return self._send_json(job.to_dict(), status=201)

            if path.startswith("/api/queue/"):
                remainder = path[len("/api/queue/") :]
                if remainder.endswith("/cancel"):
                    job_id = remainder[: -len("/cancel")].strip("/")
                    if self._job_or_404(job_id) is None:
                        return self._send("not found", 404)
                    try:
                        job = queue.cancel(job_id)
                    except (KeyError, ValueError) as exc:
                        return self._send(str(exc), 404)
                    return self._send_json(job.to_dict())

            return self._send("not found", 404)

    return _QueueServer((host, port), Handler, queue=queue)


def serve(runs_dir: str | Path, port: int = 8765, host: str = "127.0.0.1") -> None:
    server = make_server(Path(runs_dir), port=port, host=host)
    url = f"http://{host}:{server.server_address[1]}/"
    print(f"PaperRepro web view: {url}")
    print(f"serving {Path(runs_dir).resolve()} (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        server.server_close()
