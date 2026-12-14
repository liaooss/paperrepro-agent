"""The read-only web view over run and task directories."""

import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

import helpers  # noqa: F401
from paperrepro.webapp import index_rows, make_server, render_markdown


class TestMarkdown(unittest.TestCase):
    def test_headings_and_tables(self):
        html = render_markdown("# Title\n\n| a | b |\n|---|---|\n| 1 | 2 |\n")
        self.assertIn("<h1>Title</h1>", html)
        self.assertIn("<th>a</th>", html)
        self.assertIn("<td>2</td>", html)

    def test_inline_code_and_bold(self):
        html = render_markdown("use `--smoke` and **cite** it")
        self.assertIn("<code>--smoke</code>", html)
        self.assertIn("<strong>cite</strong>", html)

    def test_code_block_is_escaped(self):
        html = render_markdown("```\n<script>alert(1)</script>\n```")
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("<script>", html)

    def test_lists_and_quotes(self):
        html = render_markdown("- one\n- two\n\n> note\n")
        self.assertEqual(html.count("<li>"), 2)
        self.assertIn("<blockquote>note</blockquote>", html)


class TestServer(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        run = self.root / "demo"
        run.mkdir()
        (run / "results.json").write_text(
            json.dumps(
                {
                    "status": "REPRODUCED",
                    "run": {"metrics": {"accuracy": 0.91}},
                    "outcomes": [
                        {
                            "claim_id": "C01",
                            "metric": "accuracy",
                            "paper_value": "91.3",
                            "measured": 91.06,
                            "delta": -0.24,
                            "status": "MATCH",
                        },
                        {
                            "claim_id": "C02",
                            "metric": "f1",
                            "paper_value": 0.88,
                            "measured": 0.71,
                            "delta": -0.17,
                            "status": "MISMATCH",
                        },
                    ],
                }
            ),
            encoding="utf-8",
        )
        (run / "run_report.md").write_text("# Demo run\n\n| metric | value |\n|---|---|\n| acc | 0.91 |\n")
        (run / "evaluation.md").write_text("# Evaluation\n\n**verdict**: reproducible\n")
        (self.root / "not-a-run").mkdir()

        tasks = self.root / "tasks" / "task-1"
        tasks.mkdir(parents=True)
        (tasks / "task.json").write_text(
            json.dumps(
                {
                    "id": "task-1",
                    "status": "RUNNING",
                    "paper": "paper.md",
                    "repo": "repo",
                    "attempts": 1,
                    "updated_at": "2026-12-11T00:01:00Z",
                    "metadata": {"note": "<script>alert(1)</script>"},
                }
            ),
            encoding="utf-8",
        )
        (tasks / "events.jsonl").write_text(
            "\n".join(
                [
                    json.dumps({"ts": "t0", "state": "PLANNING", "message": "plan ready"}),
                    json.dumps({"ts": "t1", "state": "RUNNING", "message": "run started", "data": {"attempts": 1}}),
                ]
            ),
            encoding="utf-8",
        )
        (tasks / "evaluation.md").write_text("# Task evaluation\n\nScore 4/5\n")

        (self.root / "paper.md").write_text("# Paper\n", encoding="utf-8")
        (self.root / "recipe.json").write_text("{}", encoding="utf-8")
        (self.root / "repo").mkdir()

        self.server = make_server(self.root, port=0)
        self.server.queue.stop()  # tests never run a real experiment
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def _get(self, path):
        with urllib.request.urlopen(self.base + path, timeout=10) as response:
            return response.status, response.read().decode("utf-8")

    def _status(self, path):
        try:
            with urllib.request.urlopen(self.base + path, timeout=10) as response:
                response.read()
                return response.status
        except urllib.error.HTTPError as exc:
            exc.close()
            return exc.code

    def _get_full(self, path):
        with urllib.request.urlopen(self.base + path, timeout=10) as response:
            return response.status, response.read().decode("utf-8"), response.headers

    def _post(self, path, payload=None, content_type="application/json"):
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        headers = {"Content-Type": content_type} if payload is not None else {}
        request = urllib.request.Request(self.base + path, data=data, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, response.read().decode("utf-8"), response.headers
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8")
            headers = exc.headers
            exc.close()
            return exc.code, body, headers

    def test_index_lists_runs(self):
        status, body = self._get("/")
        self.assertEqual(status, 200)
        self.assertIn("demo", body)
        self.assertNotIn("not-a-run", body)
        self.assertIn("/tasks", body)
        self.assertIn("/reports", body)

    def test_api_runs(self):
        status, body = self._get("/api/runs")
        self.assertEqual(status, 200)
        payload = json.loads(body)
        self.assertEqual(len(payload), 1)
        self.assertEqual(payload[0]["status"], "REPRODUCED")

    def test_run_page_renders_report(self):
        status, body = self._get("/run/demo")
        self.assertEqual(status, 200)
        self.assertIn("Demo run", body)
        self.assertIn("<table>", body)

    def test_unknown_run_is_404(self):
        self.assertEqual(self._status("/run/nope"), 404)

    def test_path_traversal_is_refused(self):
        self.assertEqual(self._status("/run/..%2F..%2Fetc"), 404)
        self.assertEqual(self._status("/tasks/..%2F..%2Fetc"), 404)
        self.assertEqual(self._status("/compare/..%2F..%2Fetc"), 404)
        self.assertEqual(self._status("/file/..%2F..%2Fetc%2Fpasswd"), 404)

    def test_tasks_list_and_detail(self):
        status, body = self._get("/tasks")
        self.assertEqual(status, 200)
        self.assertIn("task-1", body)
        self.assertIn("RUNNING", body)

        status, body = self._get("/tasks/task-1")
        self.assertEqual(status, 200)
        self.assertIn("task.json", body)
        self.assertIn("plan ready", body)
        self.assertIn("run started", body)
        self.assertIn("events.jsonl", body)

    def test_compare_page_has_table_and_svg(self):
        status, body = self._get("/compare/demo")
        self.assertEqual(status, 200)
        self.assertIn("C01", body)
        self.assertIn("91.3", body)
        self.assertIn("<svg", body)
        self.assertIn("<rect", body)
        self.assertIn("MISMATCH", body)

    def test_reports_center(self):
        status, body = self._get("/reports")
        self.assertEqual(status, 200)
        self.assertIn("run_report.md", body)
        self.assertIn("evaluation.md", body)
        self.assertIn("/file/demo/run_report.md", body)
        self.assertIn("/file/tasks/task-1/evaluation.md", body)

    def test_file_view_escapes_html(self):
        run_report = self.root / "demo" / "report.md"
        run_report.write_text("# XSS\n\n<script>alert(1)</script>\n", encoding="utf-8")
        status, body = self._get("/file/demo/report.md")
        self.assertEqual(status, 200)
        self.assertIn("&lt;script&gt;", body)
        self.assertNotIn("<script>", body)

        status, body = self._get("/tasks/task-1")
        self.assertEqual(status, 200)
        self.assertIn("&lt;script&gt;", body)
        self.assertNotIn("<script>alert(1)</script>", body)

    def test_queue_pages_auto_refresh(self):
        job = self.server.queue.submit(
            [sys.executable, "-c", "print(1)"],
            kind="run",
            metadata={"note": "<script>alert(1)</script>"},
        )
        status, body = self._get("/queue")
        self.assertEqual(status, 200)
        self.assertIn(job.id, body)
        self.assertIn("setInterval", body)
        self.assertIn("/api/queue", body)

        status, body = self._get(f"/queue/{job.id}")
        self.assertEqual(status, 200)
        self.assertIn("queue-state", body)
        self.assertIn(f"/api/queue/{job.id}/logs", body)
        self.assertIn("queue-cancel", body)
        self.assertIn("&lt;script&gt;", body)
        self.assertNotIn("<script>alert(1)</script>", body)

    def test_queue_api_list_detail_and_logs(self):
        job = self.server.queue.submit([sys.executable, "-c", "print(1)"], kind="run")
        log_path = self.server.queue.root / "jobs" / job.id / "output.log"
        log_path.write_text("alpha\nbeta\n", encoding="utf-8")

        status, body, headers = self._get_full("/api/queue")
        self.assertEqual(status, 200)
        self.assertTrue(headers["Content-Type"].startswith("application/json"))
        self.assertIn(job.id, {row["id"] for row in json.loads(body)})

        status, body, headers = self._get_full(f"/api/queue/{job.id}")
        self.assertEqual(status, 200)
        self.assertTrue(headers["Content-Type"].startswith("application/json"))
        detail = json.loads(body)
        self.assertEqual(detail["id"], job.id)
        self.assertIn("queued", [event["state"] for event in detail["events"]])

        status, body, headers = self._get_full(f"/api/queue/{job.id}/logs?tail=1")
        self.assertEqual(status, 200)
        self.assertTrue(headers["Content-Type"].startswith("application/json"))
        self.assertEqual(json.loads(body), {"job_id": job.id, "logs": "beta"})

    def test_post_queue_submits_fixed_argv(self):
        seen = {}

        def fake_submit_run(**kwargs):
            seen.update(kwargs)
            return self.server.queue.submit(
                [sys.executable, "-c", "print('ok')"],
                kind="run",
                metadata={"paper": kwargs["paper"]},
            )

        payload = {
            "paper": str(self.root / "paper.md"),
            "repo": str(self.root / "repo"),
            "recipe": str(self.root / "recipe.json"),
            "backend": "local",
            "domain": "auto",
            "gpu": False,
        }
        with mock.patch.object(self.server.queue, "submit_run", side_effect=fake_submit_run):
            status, body, headers = self._post("/api/queue", payload)
        self.assertEqual(status, 201, body)
        self.assertTrue(headers["Content-Type"].startswith("application/json"))
        job = json.loads(body)
        self.assertEqual(job["state"], "queued")
        self.assertEqual(seen["paper"], payload["paper"])
        self.assertEqual(seen["recipe"], payload["recipe"])
        status, listing, _ = self._get_full("/api/queue")
        self.assertEqual(status, 200)
        self.assertIn(job["id"], {row["id"] for row in json.loads(listing)})

    def test_post_queue_allows_autonomous_submission(self):
        seen = {}

        def fake_submit_run(**kwargs):
            seen.update(kwargs)
            return self.server.queue.submit(
                [sys.executable, "-c", "print('ok')"], kind="run"
            )

        payload = {
            "paper": str(self.root / "paper.md"),
            "repo": str(self.root / "repo"),
            "auto": True,
        }
        with mock.patch.object(self.server.queue, "submit_run", side_effect=fake_submit_run):
            status, body, _ = self._post("/api/queue", payload)
        self.assertEqual(status, 201, body)
        self.assertIsNone(seen.get("recipe"))
        self.assertTrue(seen.get("auto"))

    def test_post_queue_rejects_arbitrary_commands(self):
        for field in ("command", "argv", "shell"):
            payload = {
                "paper": str(self.root / "paper.md"),
                "repo": str(self.root / "repo"),
                "recipe": str(self.root / "recipe.json"),
                field: "echo unsafe",
            }
            status, body, _ = self._post("/api/queue", payload)
            self.assertEqual(status, 400, body)
            self.assertIn(field, body)
        self.assertEqual(self.server.queue.list(), [])

    def test_post_cancel_changes_state(self):
        job = self.server.queue.submit([sys.executable, "-c", "print(1)"], kind="run")
        status, body, headers = self._post(f"/api/queue/{job.id}/cancel")
        self.assertEqual(status, 200, body)
        self.assertTrue(headers["Content-Type"].startswith("application/json"))
        self.assertEqual(json.loads(body)["state"], "cancelled")
        status, body, _ = self._get_full(f"/api/queue/{job.id}")
        self.assertEqual(json.loads(body)["state"], "cancelled")

    def test_post_limits_and_unknown_paths(self):
        self.assertEqual(self._post("/api/runs", {})[0], 404)
        self.assertEqual(self._post("/api/queue/nope/cancel")[0], 404)
        oversized = {
            "paper": "x" * (1024 * 1024 + 10),
            "repo": str(self.root / "repo"),
            "recipe": str(self.root / "recipe.json"),
        }
        self.assertEqual(self._post("/api/queue", oversized)[0], 413)

    def test_queue_root_defaults_to_runs_dir(self):
        self.assertEqual(self.server.queue.root, (self.root / ".queue").resolve())

    def test_queue_root_env_override(self):
        override = self.root / "alternate-queue"
        with mock.patch.dict(os.environ, {"PAPERREPRO_QUEUE_DIR": str(override)}):
            server = make_server(self.root, port=0)
            try:
                self.assertEqual(server.queue.root, override.resolve())
            finally:
                server.server_close()

    def test_host_is_loopback_only(self):
        with self.assertRaises(ValueError):
            make_server(self.root, port=0, host="0.0.0.0")

    def test_index_rows_skips_non_runs(self):
        names = {row["name"] for row in index_rows(self.root)}
        self.assertEqual(names, {"demo"})


if __name__ == "__main__":
    unittest.main()
