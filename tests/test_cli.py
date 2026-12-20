"""Command line behaviour, exercised as a real process."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import helpers

ENV = dict(os.environ)
ENV["PYTHONPATH"] = str(helpers.SRC)
ENV["PYTHONIOENCODING"] = "utf-8"


def run_cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "paperrepro", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=ENV,
        cwd=str(helpers.ROOT),
        timeout=180,
    )


class TestAssessCommand(unittest.TestCase):
    def test_writes_three_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = run_cli(
                "assess",
                str(helpers.DEMO_PAPER),
                "--repo",
                str(helpers.DEMO_REPO),
                "--smoke",
                "--out",
                tmp,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            for name in ("report.md", "scorecard.json", "reproduction_plan.md"):
                self.assertTrue((Path(tmp) / name).exists(), name)
            self.assertIn("verdict", proc.stdout.lower())

    def test_json_output_is_parseable(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = run_cli(
                "assess",
                str(helpers.DEMO_PAPER),
                "--repo",
                str(helpers.DEMO_REPO),
                "--out",
                tmp,
                "--json",
                "--no-llm",
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertEqual(payload["schema"], "paperrepro/scorecard/v1")

    def test_quiet_suppresses_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = run_cli(
                "assess",
                str(helpers.DEMO_PAPER),
                "--repo",
                str(helpers.DEMO_REPO),
                "--out",
                tmp,
                "--quiet",
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stdout.strip(), "")

    def test_fail_on_trips_for_weak_verdict(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = run_cli(
                "assess",
                str(helpers.DEMO_PAPER),
                "--repo",
                str(helpers.DEMO_REPO),
                "--out",
                tmp,
                "--fail-on",
                "R3",
            )
            self.assertEqual(proc.returncode, 2, proc.stderr)

    def test_missing_paper_is_a_clean_error(self):
        proc = run_cli("assess", "nope.tex", "--repo", str(helpers.DEMO_REPO))
        self.assertEqual(proc.returncode, 1)
        self.assertIn("error", proc.stderr.lower())

    def test_bad_repo_path_is_a_clean_error(self):
        proc = run_cli("assess", str(helpers.DEMO_PAPER), "--repo", "does/not/exist")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("error", proc.stderr.lower())


class TestOtherCommands(unittest.TestCase):
    def test_rules_lists_catalogue(self):
        proc = run_cli("rules")
        self.assertEqual(proc.returncode, 0)
        self.assertIn("RC01", proc.stdout)
        self.assertIn("RC17", proc.stdout)

    def test_version(self):
        proc = run_cli("version")
        self.assertEqual(proc.returncode, 0)
        self.assertIn("paperrepro", proc.stdout)

    def test_help_without_args(self):
        proc = run_cli()
        self.assertEqual(proc.returncode, 0)
        self.assertIn("assess", proc.stdout)

    def test_data_must_be_no_or_existing_directory(self):
        proc = run_cli(
            "run",
            str(helpers.DEMO_PAPER),
            "--repo",
            str(helpers.DEMO_REPO),
            "--data",
            "does/not/exist",
            "--auto",
            "--plan-only",
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("--data", proc.stderr)

    def test_data_no_is_accepted_for_automatic_download(self):
        proc = run_cli(
            "run",
            str(helpers.DEMO_PAPER),
            "--repo",
            str(helpers.DEMO_REPO),
            "--data",
            "no",
            "--auto",
            "--plan-only",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("plan:", proc.stdout)

    def test_plan_only_shows_reuse_host_env(self):
        proc = run_cli(
            "run",
            str(helpers.DEMO_PAPER),
            "--repo",
            str(helpers.DEMO_REPO),
            "--auto",
            "--plan-only",
            "--reuse-host-env",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("reuse host site-packages", proc.stdout)

    def test_plan_only_with_recipe_does_not_execute(self):
        with tempfile.TemporaryDirectory() as tmp:
            recipe = Path(tmp) / "recipe.json"
            recipe.write_text(
                json.dumps({"name": "demo", "eval_cmd": "{python} -c \"print(1)\""}),
                encoding="utf-8",
            )
            out = Path(tmp) / "out"
            proc = run_cli(
                "run",
                str(helpers.DEMO_PAPER),
                "--repo",
                str(helpers.DEMO_REPO),
                "--recipe",
                str(recipe),
                "--plan-only",
                "--out",
                str(out),
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("plan: demo", proc.stdout)
            self.assertFalse(out.exists())

    def test_queue_list_is_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = run_cli("queue", "--root", tmp, "list")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("no jobs", proc.stdout)

    def test_queue_submit_validates_recipe(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = run_cli(
                "queue",
                "--root",
                tmp,
                "submit",
                str(helpers.DEMO_PAPER),
                "--repo",
                str(helpers.DEMO_REPO),
                "--recipe",
                str(Path(tmp) / "missing.json"),
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("error", proc.stderr.lower())

    def test_batch_reports_each_item(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp) / "batch.json"
            manifest.write_text(json.dumps([{"name": "broken"}]), encoding="utf-8")
            out = Path(tmp) / "batch-out"
            proc = run_cli("batch", str(manifest), "--out-root", str(out))
            self.assertEqual(proc.returncode, 3)
            payload = json.loads((out / "batch_results.json").read_text(encoding="utf-8"))
            self.assertEqual(payload[0]["name"], "broken")
            self.assertEqual(payload[0]["status"], "FAILED")

    def test_plan_only_with_auto_and_yes_does_not_execute(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            proc = run_cli(
                "run",
                str(helpers.DEMO_PAPER),
                "--repo",
                str(helpers.DEMO_REPO),
                "--auto",
                "--plan-only",
                "--yes",
                "--out",
                str(out),
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("plan:", proc.stdout)
            self.assertFalse((out / "results.json").exists())
            self.assertFalse((out / "artifacts").exists())


if __name__ == "__main__":
    unittest.main()
