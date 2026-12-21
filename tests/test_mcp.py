"""MCP protocol surface, exercised without spawning a process."""

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

import helpers  # noqa: F401
from paperrepro.execute.queue import TaskQueue
from paperrepro.mcp_server import EXEC_ENV, MCP_PROTOCOL_VERSION, PaperReproMCP

READ_ONLY_TOOLS = {
    "assess_paper",
    "list_runs",
    "get_run",
    "get_report",
    "list_tasks",
    "get_task",
    "get_task_events",
    "get_evaluation",
    "list_adapters",
    "get_plan",
    "get_run_status",
    "get_run_logs",
    "list_queue",
}
EXEC_TOOLS = {"start_run", "cancel_run"}
FORBIDDEN_ARGS = ("command", "cmd", "shell", "argv", "args", "script")


class _EnvMixin:
    def _patch_env(self):
        patcher = patch.dict(os.environ, {}, clear=False)
        patcher.start()
        os.environ.pop(EXEC_ENV, None)
        self.addCleanup(patcher.stop)


class TestProtocol(_EnvMixin, unittest.TestCase):
    def setUp(self):
        self._patch_env()
        self.server = PaperReproMCP()

    def test_initialize(self):
        response = self.server.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertEqual(response["result"]["protocolVersion"], MCP_PROTOCOL_VERSION)
        self.assertIn("tools", response["result"]["capabilities"])
        self.assertEqual(response["result"]["serverInfo"]["name"], "paperrepro")

    def test_ping(self):
        response = self.server.handle({"jsonrpc": "2.0", "id": 2, "method": "ping"})
        self.assertEqual(response["result"], {})

    def test_tools_list(self):
        response = self.server.handle({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})
        names = {tool["name"] for tool in response["result"]["tools"]}
        self.assertEqual(names, READ_ONLY_TOOLS)
        self.assertNotIn("start_run", names)
        for tool in response["result"]["tools"]:
            self.assertIn("inputSchema", tool)
            self.assertIn("description", tool)

    def test_unknown_method(self):
        response = self.server.handle({"jsonrpc": "2.0", "id": 4, "method": "nope"})
        self.assertEqual(response["error"]["code"], -32601)
        self.assertIsNone(response.get("result"))

    def test_unknown_tool(self):
        response = self.server.handle(
            {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "rm_rf"}}
        )
        self.assertEqual(response["error"]["code"], -32602)

    def test_notification_has_no_response(self):
        self.assertIsNone(self.server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}))


class TestTools(_EnvMixin, unittest.TestCase):
    def setUp(self):
        self._patch_env()
        self.server = PaperReproMCP()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.run = self.root / "demo-run"
        self.run.mkdir()
        (self.run / "results.json").write_text(
            json.dumps(
                {
                    "name": "demo",
                    "status": "REPRODUCED",
                    "status_reason": "all claims match",
                    "run": {"metrics": {"accuracy": 0.91}, "backend": "local", "duration_s": 60},
                    "viability": {"score": 4.3, "label": "use as a baseline"},
                    "recommendation": {"label": "use as a baseline"},
                    "outcomes": [
                        {
                            "claim_id": "C01",
                            "metric": "accuracy",
                            "paper_value": "91.3",
                            "measured": 91.06,
                            "delta": -0.24,
                            "status": "MATCH",
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        (self.run / "run_report.md").write_text("# Reproduction run\n\naccuracy 0.9106\n", encoding="utf-8")

    def _response(self, name, args):
        return self.server.handle(
            {"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": name, "arguments": args}}
        )

    def _call(self, name, args):
        return self._response(name, args)["result"]["content"][0]["text"]

    def test_list_runs(self):
        text = self._call("list_runs", {"runs_dir": str(self.root)})
        self.assertIn("demo-run", text)
        self.assertIn("REPRODUCED", text)
        self.assertEqual(self._response("list_runs", {"runs_dir": str(self.root)})["result"]["structuredContent"]["runs"][0]["status"], "REPRODUCED")

    def test_get_run(self):
        text = self._call("get_run", {"run_dir": str(self.run)})
        self.assertIn("REPRODUCED", text)
        self.assertIn("0.91", text)
        self.assertIn("use as a baseline", text)
        self.assertIn("C01", text)

    def test_get_report(self):
        text = self._call("get_report", {"run_dir": str(self.run)})
        self.assertIn("# Reproduction run", text)

    def test_missing_report_is_an_error(self):
        empty = self.root / "empty"
        empty.mkdir()
        response = self.server.handle(
            {
                "jsonrpc": "2.0",
                "id": 10,
                "method": "tools/call",
                "params": {"name": "get_report", "arguments": {"run_dir": str(empty)}},
            }
        )
        self.assertIn("error", response)

    def test_assess_requires_both_arguments(self):
        response = self.server.handle(
            {
                "jsonrpc": "2.0",
                "id": 11,
                "method": "tools/call",
                "params": {"name": "assess_paper", "arguments": {"paper": "x"}},
            }
        )
        self.assertEqual(response["error"]["code"], -32602)

    def test_assess_reports_none_when_there_are_no_claims(self):
        from types import SimpleNamespace

        fake = SimpleNamespace(
            scorecard=SimpleNamespace(verdict="R1", confidence=0.15, claims=[], findings=[]),
        )
        with patch("paperrepro.api.assess", return_value=fake):
            result = self.server._assess({"paper": "p.md", "repo": "r"})
        text = result["content"][0]["text"]
        self.assertIn("claims: none", text)
        self.assertNotIn("claims: \n", text)


class TestEvidenceTools(_EnvMixin, unittest.TestCase):
    def setUp(self):
        self._patch_env()
        self.server = PaperReproMCP()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.tasks_dir = self.root / "tasks"
        self.task_dir = self.tasks_dir / "task-1"
        self.task_dir.mkdir(parents=True)
        (self.task_dir / "task.json").write_text(
            json.dumps(
                {
                    "id": "task-1",
                    "paper": "paper.md",
                    "repo": "repo",
                    "out_dir": "runs/demo",
                    "status": "RUNNING",
                    "attempts": 2,
                    "created_at": "2026-12-11T00:00:00Z",
                    "updated_at": "2026-12-11T00:01:00Z",
                    "metadata": {"adapter": "nlp"},
                }
            ),
            encoding="utf-8",
        )
        (self.task_dir / "events.jsonl").write_text(
            "\n".join(
                [
                    json.dumps({"ts": "t0", "task_id": "task-1", "state": "PLANNING", "message": "plan ready"}),
                    json.dumps({"ts": "t1", "task_id": "task-1", "state": "RUNNING", "message": "run started", "level": "info", "data": {"attempts": 1}}),
                    "not-json",
                ]
            ),
            encoding="utf-8",
        )
        (self.task_dir / "plan.md").write_text("# Plan\n\n1. evaluate\n", encoding="utf-8")
        (self.task_dir / "evaluation.json").write_text(
            json.dumps({"evaluation": {"scores": {"reproducibility": 4}, "evidence": ["outcomes match"]}}),
            encoding="utf-8",
        )
        (self.tasks_dir / "adapters.json").write_text(
            json.dumps([{"name": "nlp", "domain": "nlp", "evidence": "paper mentions text"}]),
            encoding="utf-8",
        )
        self.run = self.root / "demo"
        self.run.mkdir()
        (self.run / "results.json").write_text(json.dumps({"status": "ok"}), encoding="utf-8")

    def _call(self, name, args):
        response = self.server.handle(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}}
        )
        self.assertNotIn("error", response, response.get("error"))
        return response["result"]

    def test_list_tasks_is_structured(self):
        result = self._call("list_tasks", {"tasks_dir": str(self.tasks_dir)})
        payload = result["structuredContent"]
        self.assertEqual(payload["tool"], "list_tasks")
        self.assertEqual(payload["count"], 1)
        self.assertEqual(payload["tasks"][0]["id"], "task-1")
        self.assertEqual(json.loads(result["content"][0]["text"]), payload)

    def test_get_task_and_events(self):
        task = self._call("get_task", {"task_id": "task-1", "tasks_dir": str(self.tasks_dir)})["structuredContent"]["task"]
        self.assertEqual(task["status"], "RUNNING")
        self.assertIn("task.json", " ".join(task["evidence_paths"]))
        events = self._call("get_task_events", {"task_id": "task-1", "tasks_dir": str(self.tasks_dir)})["structuredContent"]
        self.assertEqual(events["count"], 2)
        self.assertEqual(events["events"][0]["state"], "PLANNING")
        self.assertEqual(events["events"][1]["data"]["attempts"], 1)

    def test_get_evaluation_and_plan(self):
        evaluation = self._call("get_evaluation", {"task_id": "task-1", "tasks_dir": str(self.tasks_dir)})["structuredContent"]
        self.assertEqual(evaluation["evaluation"]["scores"]["reproducibility"], 4)
        plan = self._call("get_plan", {"task_id": "task-1", "tasks_dir": str(self.tasks_dir)})["structuredContent"]
        self.assertIn("evaluate", plan["plan"]["text"])

    def test_get_plan_from_recipe_does_not_execute(self):
        recipe = self.root / "recipe.json"
        recipe.write_text(json.dumps({"name": "demo", "eval_cmd": "python eval.py", "metric": "accuracy"}), encoding="utf-8")
        with patch("subprocess.run") as runner:
            plan = self._call("get_plan", {"recipe": str(recipe)})["structuredContent"]
        self.assertIn("python eval.py", plan["plan"]["text"])
        runner.assert_not_called()

    def test_list_adapters_reads_saved_evidence(self):
        adapters = self._call("list_adapters", {"tasks_dir": str(self.tasks_dir)})["structuredContent"]["adapters"]
        names = {a["name"] for a in adapters}
        self.assertIn("nlp", names)

    def test_path_traversal_is_rejected(self):
        response = self.server.handle(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": "get_task", "arguments": {"task_id": "../secret", "tasks_dir": str(self.tasks_dir)}},
            }
        )
        self.assertEqual(response["error"]["code"], -32602)
        message = response["error"]["message"]
        self.assertTrue("unsafe" in message or "escapes" in message, message)

    def test_missing_evaluation_has_clear_error(self):
        task = self.tasks_dir / "task-2"
        task.mkdir()
        response = self.server.handle(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "get_evaluation", "arguments": {"task_dir": str(task)}},
            }
        )
        self.assertEqual(response["error"]["code"], -32602)
        self.assertIn("no evaluation evidence", response["error"]["message"])


class TestStartRun(_EnvMixin, unittest.TestCase):
    def setUp(self):
        self._patch_env()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.queue_dir = self.root / "queue"
        os.environ["PAPERREPRO_QUEUE_DIR"] = str(self.queue_dir)
        self.recipe = self.root / "recipe.json"
        self.recipe.write_text(
            json.dumps({"name": "demo", "eval_cmd": "python eval.py", "metric": "accuracy"}),
            encoding="utf-8",
        )
        self.paper = self.root / "paper.md"
        self.paper.write_text("# Paper\n", encoding="utf-8")
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.args = {
            "confirm": True,
            "recipe": str(self.recipe),
            "paper": str(self.paper),
            "repo": str(self.repo),
        }
        self.server = PaperReproMCP()

    def _call(self, server, name, args):
        return server.handle(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}}
        )

    def _result(self, server, name, args):
        response = self._call(server, name, args)
        self.assertNotIn("error", response, response.get("error"))
        result = response["result"]
        self.assertEqual(json.loads(result["content"][0]["text"]), result["structuredContent"])
        return result["structuredContent"]

    def _names(self, server):
        response = server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        return {tool["name"] for tool in response["result"]["tools"]}

    def test_execution_tools_are_not_registered_by_default(self):
        self.assertEqual(self._names(self.server), READ_ONLY_TOOLS)
        for name, args in (
            ("start_run", self.args),
            ("cancel_run", {"job_id": "a" * 12, "confirm": True}),
        ):
            response = self._call(self.server, name, args)
            self.assertEqual(response["error"]["code"], -32602)
            self.assertIn("disabled", response["error"]["message"])

    def test_opt_in_registers_execution_tools_and_validates_inputs(self):
        os.environ[EXEC_ENV] = "1"
        server = PaperReproMCP()
        self.assertEqual(self._names(server), READ_ONLY_TOOLS | EXEC_TOOLS)
        # start_run no longer needs confirm=true, but still validates inputs.
        for name, args, expected in (
            ("start_run", {"recipe": "x", "paper": "p", "repo": "r"}, "recipe file not found"),
            ("start_run", {"paper": "p", "repo": "r"}, "repo directory not found"),
            ("cancel_run", {"job_id": "a" * 12}, "confirm=true"),
            ("cancel_run", {"job_id": "a" * 12, "confirm": False}, "confirm=true"),
        ):
            response = self._call(server, name, args)
            self.assertEqual(response["error"]["code"], -32602)
            self.assertIn(expected, response["error"]["message"])

    def test_rejects_arbitrary_commands_and_unknown_args(self):
        os.environ[EXEC_ENV] = "1"
        server = PaperReproMCP()
        for key in FORBIDDEN_ARGS:
            response = self._call(server, "start_run", {**self.args, key: "rm -rf /"})
            self.assertEqual(response["error"]["code"], -32602)
            self.assertIn("arbitrary command", response["error"]["message"])
        for extra in ({"whatever": 1}, {"shell": "true"}):
            response = self._call(server, "start_run", {**self.args, **extra})
            self.assertEqual(response["error"]["code"], -32602)
        response = self._call(
            server, "cancel_run", {"job_id": "a" * 12, "confirm": True, "command": "rm -rf /"}
        )
        self.assertEqual(response["error"]["code"], -32602)

    def test_rejects_missing_files_and_invalid_options(self):
        os.environ[EXEC_ENV] = "1"
        server = PaperReproMCP()
        cases = (
            ({**self.args, "recipe": str(self.root / "missing.json")}, "recipe file not found"),
            ({**self.args, "paper": str(self.root / "missing.md")}, "paper file not found"),
            ({**self.args, "repo": str(self.root / "missing-repo")}, "repo directory not found"),
            ({**self.args, "backend": "sudo"}, "unsupported backend"),
            ({**self.args, "limit_minutes": 0}, "limit_minutes"),
            ({**self.args, "gpu": "yes"}, "gpu must be a boolean"),
        )
        for args, expected in cases:
            response = self._call(server, "start_run", args)
            self.assertEqual(response["error"]["code"], -32602, response)
            self.assertIn(expected, response["error"]["message"])

    def test_confirmed_run_queues_job_without_blocking(self):
        os.environ[EXEC_ENV] = "1"
        server = PaperReproMCP()
        stderr = io.StringIO()
        with patch.object(TaskQueue, "start") as starter, redirect_stderr(stderr):
            payload = self._result(
                server,
                "start_run",
                {**self.args, "limit_minutes": 5, "gpu": True},
            )
        self.assertEqual(payload["tool"], "start_run")
        self.assertFalse(payload["autonomous"])
        self.assertNotIn("confirmed", payload)
        self.assertEqual(payload["state"], "queued")
        self.assertTrue(payload["queued"])
        self.assertTrue(payload["job_id"])
        self.assertEqual(payload["id"], payload["job_id"])
        self.assertEqual(payload["queue_root"], str(self.queue_dir.resolve()))
        self.assertTrue(payload["out_dir"])
        self.assertIn("plan:", stderr.getvalue())
        argv = payload["argv"]
        self.assertEqual(argv[1:4], ["-m", "paperrepro", "run"])
        self.assertIn("--recipe", argv)
        self.assertIn("--limit-minutes", argv)
        self.assertIn("--gpu", argv)
        self.assertNotIn("rm -rf /", argv)
        for key in ("stdout", "stderr", "returncode"):
            self.assertNotIn(key, payload)
        starter.assert_called_once()

        queue = TaskQueue(self.queue_dir)
        jobs = queue.list()
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].id, payload["job_id"])
        self.assertEqual(jobs[0].state, "queued")

    def test_autonomous_start_run_without_recipe(self):
        os.environ[EXEC_ENV] = "1"
        server = PaperReproMCP()
        stderr = io.StringIO()
        with patch.object(TaskQueue, "start") as starter, redirect_stderr(stderr):
            payload = self._result(
                server,
                "start_run",
                {"paper": str(self.paper), "repo": str(self.repo)},
            )
        self.assertTrue(payload["autonomous"])
        self.assertNotIn("--recipe", payload["argv"])
        self.assertIn("autonomous planning", payload["plan"])
        self.assertEqual(payload["state"], "queued")
        starter.assert_called_once()

    def test_status_logs_list_and_cancel(self):
        os.environ[EXEC_ENV] = "1"
        server = PaperReproMCP()
        queue = TaskQueue(self.queue_dir)
        job = queue.submit([sys.executable, "-c", "print('hello')"], kind="run")
        (self.queue_dir / "jobs" / job.id / "output.log").write_text("alpha\nbeta\n", encoding="utf-8")

        status = self._result(server, "get_run_status", {"job_id": job.id})
        self.assertEqual(status["id"], job.id)
        self.assertEqual(status["state"], "queued")
        self.assertNotIn("events", status)
        with_events = self._result(server, "get_run_status", {"job_id": job.id, "include_events": True})
        self.assertIn("queued", [event["state"] for event in with_events["events"]])

        logs = self._result(server, "get_run_logs", {"job_id": job.id, "tail": 1})
        self.assertEqual(logs["job_id"], job.id)
        self.assertEqual(logs["logs"], "beta")
        self.assertIn("queued", [event["state"] for event in logs["events_summary"]])
        self.assertGreaterEqual(logs["event_count"], 1)

        listing = self._result(server, "list_queue", {})
        self.assertEqual(listing["queue_root"], str(self.queue_dir.resolve()))
        self.assertEqual(listing["count"], 1)
        self.assertEqual(listing["jobs"][0]["id"], job.id)

        cancelled = self._result(server, "cancel_run", {"job_id": job.id, "confirm": True})
        self.assertEqual(cancelled["id"], job.id)
        self.assertEqual(cancelled["state"], "cancelled")
        self.assertEqual(queue.get(job.id).state, "cancelled")
        self.assertIn("cancelled", [event["state"] for event in queue.events(job.id)])

    def test_queue_root_is_shared_between_server_instances(self):
        queue = TaskQueue(self.queue_dir)
        job = queue.submit([sys.executable, "-c", "print(1)"], kind="run")
        read_only_server = PaperReproMCP()
        second_server = PaperReproMCP()
        for server in (read_only_server, second_server):
            status = self._result(server, "get_run_status", {"job_id": job.id})
            self.assertEqual(status["id"], job.id)
            self.assertEqual(self._result(server, "list_queue", {})["count"], 1)

    def test_bad_job_ids_and_log_arguments_are_rejected(self):
        os.environ[EXEC_ENV] = "1"
        server = PaperReproMCP()
        for name, args in (
            ("get_run_status", {"job_id": "../secret"}),
            ("get_run_logs", {"job_id": "missing-job"}),
            ("get_run_logs", {"job_id": "a" * 12, "tail": -1}),
            ("cancel_run", {"job_id": "../secret", "confirm": True}),
        ):
            response = self._call(server, name, args)
            self.assertEqual(response["error"]["code"], -32602, response)


if __name__ == "__main__":
    unittest.main()
