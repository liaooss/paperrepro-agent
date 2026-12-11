"""Diagnosis, conservative rename patches and their repair-loop integration."""

import unittest
from pathlib import Path
from unittest import mock

import helpers
from paperrepro.diagnosis import (
    Diagnosis,
    Patch,
    classify,
    find_root_cause,
    propose_api_rename,
    validate_patch,
)
from paperrepro.execute.recipe import Recipe
from paperrepro.execute.repair import RepairPolicy, plan_repair, run_with_repair
from paperrepro.execute.runner import CommandResult, RunResult


def _failed(kind: str, text: str) -> RunResult:
    run = RunResult(recipe="t", backend="local", status="failed", failure=kind)
    run.commands = [CommandResult(cmd="x", exit_code=1, duration_s=1.0, stdout=text)]
    return run


class TestClassify(unittest.TestCase):
    CASES = {
        "ENV_CONFLICT": "ERROR: No matching distribution found for numpy==1.16.5",
        "MISSING_WEIGHTS": "FileNotFoundError: [Errno 2] No such file or directory: 'ckpt/model.pt'",
        "DATA_UNAVAILABLE": "requests.exceptions.HTTPError: 404 Client Error: Not Found",
        "OOM": "RuntimeError: CUDA out of memory. Tried to allocate 2.00 GiB",
        "NETWORK": "ConnectionError: Max retries exceeded with url",
        "TIMEOUT": "stopped after 5 min (limit)",
        "NO_METRIC_PARSED": "the evaluation ran but printed no value matching the recipe",
        "BACKEND_UNAVAILABLE": "BackendError: unknown backend 'kubernetes'",
        "API_RENAME": "ImportError: cannot import name 'Imputer' from 'sklearn.preprocessing'",
        "SYNTAX_ERROR": "  File 'train.py', line 2\n    def f(:\nSyntaxError: invalid syntax",
        "MISSING_MODULE": "ModuleNotFoundError: No module named 'thinc'",
    }

    def test_all_kinds_are_classified_with_original_evidence(self):
        for expected, text in self.CASES.items():
            with self.subTest(expected=expected):
                dx = classify(text)
                self.assertEqual(dx.kind, expected)
                self.assertTrue(dx.reason)
                self.assertTrue(dx.suggested_strategy)
                self.assertIn(dx.evidence, text.splitlines())

    def test_unknown_text_is_command_failed(self):
        dx = classify("Segmentation fault (core dumped)")
        self.assertEqual(dx.kind, "COMMAND_FAILED")
        self.assertEqual(dx.evidence, "")

    def test_import_error_without_module_is_api_rename(self):
        dx = classify("ImportError: cannot import name 'mystery'")
        self.assertEqual(dx.kind, "API_RENAME")
        self.assertIn("mystery", dx.evidence)


class TestRootCause(unittest.TestCase):
    TEXT = "ImportError: cannot import name 'train_test_split' from 'sklearn.cross_validation'"

    def test_repo_evidence_supports_the_rename(self):
        repo = helpers.make_repo({"train.py": "from sklearn.cross_validation import train_test_split\n"})
        self.addCleanup(helpers.cleanup, repo)
        dx = find_root_cause(self.TEXT, repo)
        self.assertEqual(dx.kind, "API_RENAME")
        self.assertEqual(dx.suggested_strategy, "api_rename")
        self.assertIn("train.py", dx.reason)
        self.assertIn(dx.evidence, self.TEXT.splitlines())

    def test_no_repo_evidence_downgrades_the_claim(self):
        repo = helpers.make_repo({"train.py": "print('unrelated')\n"})
        self.addCleanup(helpers.cleanup, repo)
        dx = find_root_cause(self.TEXT, repo)
        self.assertEqual(dx.kind, "COMMAND_FAILED")
        self.assertEqual(dx.suggested_strategy, "manual_review")

    def test_non_api_failures_are_passed_through(self):
        repo = helpers.make_repo({})
        self.addCleanup(helpers.cleanup, repo)
        dx = find_root_cause("RuntimeError: CUDA out of memory", repo)
        self.assertEqual(dx.kind, "OOM")


class TestPatches(unittest.TestCase):
    def test_known_rename_is_patched_with_backup_and_diff(self):
        repo = helpers.make_repo(
            {"train.py": "from sklearn.externals.joblib import dump\n\ndump(x, 'x.pkl')\n"}
        )
        self.addCleanup(helpers.cleanup, repo)
        text = "ImportError: cannot import name 'dump' from 'sklearn.externals.joblib'"
        patch = propose_api_rename(repo, classify(text), patch_dir=repo / "repairs")
        self.assertIsNotNone(patch)
        self.assertEqual(patch.path, "train.py")
        self.assertIn("from joblib import dump", patch.new_text)
        self.assertIn("dump(x, 'x.pkl')", patch.new_text)  # call site untouched
        self.assertIn("--- a/train.py", patch.unified_diff)
        self.assertTrue(Path(patch.patch_path).exists())
        self.assertTrue(Path(patch.backup_path).exists())
        self.assertEqual(
            Path(patch.backup_path).read_text(encoding="utf-8"), patch.old_text
        )
        self.assertTrue(validate_patch(repo, patch))

    def test_unmapped_symbol_is_not_patched(self):
        repo = helpers.make_repo({"train.py": "from mystery.module import widget\n"})
        self.addCleanup(helpers.cleanup, repo)
        text = "ImportError: cannot import name 'widget' from 'mystery.module'"
        self.assertIsNone(propose_api_rename(repo, classify(text), patch_dir=repo / "repairs"))

    def test_mapped_symbol_without_source_text_is_not_patched(self):
        repo = helpers.make_repo({"train.py": "print('nothing to rename')\n"})
        self.addCleanup(helpers.cleanup, repo)
        text = "ImportError: cannot import name 'dump' from 'sklearn.externals.joblib'"
        self.assertIsNone(propose_api_rename(repo, classify(text), patch_dir=repo / "repairs"))

    def test_truncated_traceback_is_not_patched(self):
        repo = helpers.make_repo({"train.py": "from joblib import dump\n"})
        self.addCleanup(helpers.cleanup, repo)
        self.assertIsNone(
            propose_api_rename(
                repo,
                classify("ImportError: cannot import name 'dump'"),
                patch_dir=repo / "repairs",
            )
        )

    def test_validation_rejects_escape_and_bad_syntax(self):
        repo = helpers.make_repo({"ok.py": "x = 1\n"})
        self.addCleanup(helpers.cleanup, repo)
        escape = Patch("../escape.py", "--- a/x\n+++ b/x\n", "x = 1\n", "x = 2\n", "escape")
        self.assertFalse(validate_patch(repo, escape))
        broken = Patch(
            "ok.py", "--- a/ok.py\n+++ b/ok.py\n@@ -1 +1 @@\n-x = 1\n+def f(:\n",
            "x = 1\n",
            "def f(:\n",
            "would not compile",
        )
        self.assertFalse(validate_patch(repo, broken))


class TestRepairIntegration(unittest.TestCase):
    def test_api_rename_is_applied_measured_and_restored(self):
        repo = helpers.make_repo(
            {
                "legacy/__init__.py": "",
                "legacy/oldapi.py": "value = 1\n",
                "legacy/newapi.py": "helper = lambda: 0.75\n",
                "eval.py": """
                    try:
                        from legacy.oldapi import helper
                    except ImportError as exc:
                        print("ImportError: " + str(exc))
                        raise SystemExit(1)
                    print("accuracy: 0.75")
                """,
            }
        )
        self.addCleanup(helpers.cleanup, repo)
        recipe = Recipe.from_dict(
            {"name": "rename-me", "eval_cmd": "{python} eval.py", "timeout_minutes": 5}
        )
        test_map = {
            "entries": [
                {
                    "module": "legacy.oldapi",
                    "old": "helper",
                    "new": "helper",
                    "new_module": "legacy.newapi",
                }
            ]
        }
        with mock.patch(
            "paperrepro.diagnosis.repairs._load_symbol_map", return_value=test_map
        ):
            final, actions, original = run_with_repair(
                recipe, repo, repo / "out", policy=RepairPolicy(max_attempts=2)
            )

        self.assertEqual(original.status, "failed", original.failure_detail)
        self.assertEqual(len(actions), 1)
        self.assertEqual(actions[0].strategy, "api_rename")
        self.assertEqual(actions[0].attempt, 1)
        self.assertTrue(actions[0].ok)
        self.assertTrue(Path(actions[0].patch_path).exists())
        self.assertTrue(Path(actions[0].backup_path).exists())
        self.assertEqual(final.status, "ok", final.failure_detail)
        self.assertAlmostEqual(final.metrics["accuracy"], 0.75)
        self.assertTrue((repo / "out" / "attempt-2" / "run.json").exists())
        self.assertIn("from legacy.oldapi import helper", (repo / "eval.py").read_text(encoding="utf-8"))

    def test_policy_can_disable_api_rename(self):
        repo = helpers.make_repo({"eval.py": "from sklearn.externals.joblib import dump\n"})
        self.addCleanup(helpers.cleanup, repo)
        run = _failed(
            "COMMAND_FAILED",
            "ImportError: cannot import name 'dump' from 'sklearn.externals.joblib'",
        )
        action = plan_repair(run, repo, RepairPolicy(allow_api_rename=False), repo / "repairs")
        self.assertIsNone(action)
        self.assertIn("sklearn.externals", (repo / "eval.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
