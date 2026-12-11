"""MCP protocol surface, exercised without spawning a process."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

import helpers  # noqa: F401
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
}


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
        with patch("paperrepro.mcp_server.subprocess.run") as runner:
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
        self.recipe = self.root / "recipe.json"
        self.recipe.write_text(json.dumps({"name": "demo", "eval_cmd": "python eval.py", "metric": "accuracy"}), encoding="utf-8")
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

    def _call(self, server, name, args):
        return server.handle(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}}
        )

    def test_not_registered_by_default(self):
        server = PaperReproMCP()
        names = {t["name"] for t in server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})["result"]["tools"]}
        self.assertNotIn("start_run", names)
        response = self._call(server, "start_run", self.args)
        self.assertEqual(response["error"]["code"], -32602)
        self.assertIn("disabled", response["error"]["message"])

    def test_opt_in_requires_confirmation(self):
        os.environ[EXEC_ENV] = "1"
        server = PaperReproMCP()
        names = {t["name"] for t in server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})["result"]["tools"]}
        self.assertIn("start_run", names)
        for args in ({"recipe": "x", "paper": "p", "repo": "r"}, {**self.args, "confirm": False}):
            response = self._call(server, "start_run", args)
            self.assertEqual(response["error"]["code"], -32602)
            self.assertIn("confirm=true", response["error"]["message"])

    def test_rejects_arbitrary_command_and_unknown_args(self):
        os.environ[EXEC_ENV] = "1"
        server = PaperReproMCP()
        for extra in ({"command": "rm -rf /"}, {"shell": "true"}, {"whatever": 1}):
            response = self._call(server, "start_run", {**self.args, **extra})
            self.assertEqual(response["error"]["code"], -32602)

    def test_rejects_missing_files_and_bad_backend(self):
        os.environ[EXEC_ENV] = "1"
        server = PaperReproMCP()
        response = self._call(server, "start_run", {**self.args, "recipe": str(self.root / "missing.json")})
        self.assertEqual(response["error"]["code"], -32602)
        self.assertIn("recipe file not found", response["error"]["message"])
        response = self._call(server, "start_run", {**self.args, "backend": "sudo"})
        self.assertEqual(response["error"]["code"], -32602)

    def test_confirmed_run_uses_fixed_argv_and_logs_plan(self):
        os.environ[EXEC_ENV] = "1"
        server = PaperReproMCP()
        stderr = io.StringIO()
        with patch("paperrepro.mcp_server.subprocess.run") as runner, redirect_stderr(stderr):
            runner.return_value.returncode = 0
            runner.return_value.stdout = '{"status": "ok"}'
            runner.return_value.stderr = ""
            response = self._call(server, "start_run", {**self.args, "limit_minutes": 5})
        self.assertNotIn("error", response, response.get("error"))
        payload = response["result"]["structuredContent"]
        self.assertEqual(payload["returncode"], 0)
        argv = payload["argv"]
        self.assertEqual(argv[1:4], ["-m", "paperrepro", "run"])
        self.assertIn("--recipe", argv)
        self.assertNotIn("rm -rf /", argv)
        self.assertIn("plan:", stderr.getvalue())
        runner.assert_called_once()


if __name__ == "__main__":
    unittest.main()
