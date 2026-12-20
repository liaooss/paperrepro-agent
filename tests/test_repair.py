"""Bounded repair: what it fixes, what it refuses to touch, and that it restores."""

import unittest
from pathlib import Path

import helpers
from paperrepro.execute.recipe import Recipe
from paperrepro.execute.repair import (
    RepairPolicy,
    plan_repair,
    restore,
    run_with_repair,
)
from paperrepro.execute.repair import _apply_patch
from paperrepro.execute.runner import CommandResult, RunResult


def _failed(kind: str, text: str = "") -> RunResult:
    run = RunResult(recipe="t", backend="local", status="failed", failure=kind)
    run.commands = [CommandResult(cmd="x", exit_code=1, duration_s=1.0, stdout=text)]
    return run


class TestPlan(unittest.TestCase):
    def setUp(self):
        self.repo = helpers.make_repo({"requirements.txt": "numpy==1.16.5\ntqdm\n"})
        self.addCleanup(helpers.cleanup, self.repo)

    def test_no_repair_for_successful_run(self):
        run = RunResult(recipe="t", backend="local", status="ok")
        self.assertIsNone(plan_repair(run, self.repo, RepairPolicy(), self.repo / "p"))

    def test_dead_pin_is_unpinned(self):
        run = _failed("ENV_CONFLICT", "ERROR: No matching distribution found for numpy==1.16.5")
        action = plan_repair(run, self.repo, RepairPolicy(), self.repo / "repairs")
        self.assertIsNotNone(action)
        self.assertEqual(action.strategy, "unpin")
        self.assertIn("numpy", (self.repo / "requirements.txt").read_text(encoding="utf-8"))
        self.assertNotIn("numpy==1.16.5", (self.repo / "requirements.txt").read_text(encoding="utf-8"))
        self.assertTrue(Path(action.patch_path).exists())
        self.assertTrue(Path(action.backup_path).exists())

    def test_version_satisfies_error_is_also_unpinned(self):
        run = _failed(
            "ENV_CONFLICT",
            "ERROR: Could not find a version that satisfies the requirement numpy==1.16.5",
        )
        action = plan_repair(run, self.repo, RepairPolicy(), self.repo / "repairs")
        self.assertIsNotNone(action)
        self.assertEqual(action.strategy, "unpin")
        self.assertNotIn(
            "numpy==1.16.5",
            (self.repo / "requirements.txt").read_text(encoding="utf-8"),
        )

    def test_restore_puts_the_file_back(self):
        run = _failed("ENV_CONFLICT", "No matching distribution found for numpy==1.16.5")
        action = plan_repair(run, self.repo, RepairPolicy(), self.repo / "repairs")
        restore([action], self.repo)
        self.assertIn("numpy==1.16.5", (self.repo / "requirements.txt").read_text(encoding="utf-8"))

    def test_missing_directory_inside_checkout_is_created(self):
        run = _failed("COMMAND_FAILED", "FileNotFoundError: [Errno 2] No such file or directory: 'out/results'")
        action = plan_repair(run, self.repo, RepairPolicy(), self.repo / "repairs")
        self.assertIsNotNone(action)
        self.assertEqual(action.strategy, "mkdir")
        self.assertTrue((self.repo / "out" / "results").exists())

    @unittest.skipIf(helpers.IS_WINDOWS is False, "path escaping differs per platform")
    def test_directory_outside_checkout_is_never_created(self):
        run = _failed("COMMAND_FAILED", "FileNotFoundError: 'C:/Windows/system32/repro-test'")
        self.assertIsNone(plan_repair(run, self.repo, RepairPolicy(), self.repo / "repairs"))

    def test_missing_weights_is_not_repaired(self):
        run = _failed("MISSING_WEIGHTS", "state_dict not found")
        self.assertIsNone(plan_repair(run, self.repo, RepairPolicy(), self.repo / "repairs"))

    def test_missing_module_installs_the_distribution(self):
        run = _failed("MISSING_MODULE", "ModuleNotFoundError: No module named 'sklearn'")
        action = plan_repair(run, self.repo, RepairPolicy(), self.repo / "repairs")
        self.assertIsNotNone(action)
        self.assertEqual(action.strategy, "install_module")
        self.assertEqual(action.recipe_patch["install"], ["{pip} install scikit-learn"])

    def test_missing_vcs_metadata_declares_neutral_version(self):
        run = _failed(
            "COMMAND_FAILED",
            "setuptools-scm error: source tarballs don't contain the necessary metadata",
        )
        action = plan_repair(run, self.repo, RepairPolicy(), self.repo / "repairs")
        self.assertIsNotNone(action)
        self.assertEqual(action.strategy, "pretend_version")
        self.assertEqual(
            action.recipe_patch["env"]["SETUPTOOLS_SCM_PRETEND_VERSION"], "0.0.0"
        )
        patched = _apply_patch(
            Recipe(name="t", eval_cmd="{python} main.py"), action.recipe_patch
        )
        self.assertEqual(patched.env["SETUPTOOLS_SCM_PRETEND_VERSION"], "0.0.0")

    def test_dead_pin_wins_over_successful_setuptools_scm_log(self):
        run = _failed("ENV_CONFLICT", "ERROR: No matching distribution found for numpy==1.16.5")
        run.commands.insert(0, CommandResult(
            cmd="pip install setuptools-scm", exit_code=0, duration_s=1.0,
            stdout="Collecting setuptools-scm\nSuccessfully installed setuptools-scm-8.0",
        ))
        action = plan_repair(run, self.repo, RepairPolicy(), self.repo / "repairs")
        self.assertIsNotNone(action)
        self.assertEqual(action.strategy, "unpin")

    def test_bare_setuptools_scm_mention_is_not_a_repair_signal(self):
        run = _failed("COMMAND_FAILED", "Collecting setuptools-scm")
        self.assertIsNone(plan_repair(run, self.repo, RepairPolicy(), self.repo / "repairs"))

    def test_timeout_extends_the_budget(self):
        run = _failed("TIMEOUT", "command timed out after 10 minutes")
        action = plan_repair(run, self.repo, RepairPolicy(), self.repo / "repairs")
        self.assertIsNotNone(action)
        self.assertEqual(action.strategy, "extend_timeout")
        self.assertEqual(action.recipe_patch["timeout_minutes"], "double")

    def test_network_timeout_still_extends_the_budget(self):
        # The runner classifies "operation timed out" as NETWORK, but a bounded
        # timeout retry is still the safe repair for an application-level stall.
        run = _failed("NETWORK", "Failed to download dataset: operation timed out")
        action = plan_repair(run, self.repo, RepairPolicy(), self.repo / "repairs")
        self.assertIsNotNone(action)
        self.assertEqual(action.strategy, "extend_timeout")

    def test_model_changes_are_never_repaired(self):
        run = _failed("COMMAND_FAILED", "accuracy 0.42 != 0.91: change the learning rate")
        self.assertIsNone(plan_repair(run, self.repo, RepairPolicy(), self.repo / "repairs"))

    def test_policy_can_disable_unpin(self):
        run = _failed("ENV_CONFLICT", "No matching distribution found for numpy==1.16.5")
        policy = RepairPolicy(allow_unpin=False)
        self.assertIsNone(plan_repair(run, self.repo, policy, self.repo / "repairs"))


class TestLoop(unittest.TestCase):
    def test_missing_directory_is_repaired_and_measured(self):
        work = helpers.make_repo({"main.py": "print('unused')\n"})
        self.addCleanup(helpers.cleanup, work)
        recipe = Recipe.from_dict(
            {
                "name": "repair-me",
                "eval_cmd": (
                    '{python} -c "open(\'results/out.txt\',\'w\').write(\'1\'); '
                    "print('accuracy: 0.75')\""
                ),
                "metric": "accuracy",
                "timeout_minutes": 5,
            }
        )
        final, actions, original = run_with_repair(
            recipe, work, work / "out", backend_name="local", policy=RepairPolicy(max_attempts=2)
        )
        self.assertEqual(original.status, "failed")
        self.assertEqual(len(actions), 1)
        self.assertEqual(actions[0].strategy, "mkdir")
        self.assertTrue(actions[0].ok)
        self.assertEqual(final.status, "ok", final.failure_detail)
        self.assertAlmostEqual(final.metrics["accuracy"], 0.75)

    def test_repair_disabled_returns_the_original_failure(self):
        work = helpers.make_repo({"main.py": "print('unused')\n"})
        self.addCleanup(helpers.cleanup, work)
        recipe = Recipe.from_dict(
            {
                "name": "no-repair",
                "eval_cmd": '{python} -c "open(\'gone/x.txt\',\'w\').write(\'1\')"',
                "timeout_minutes": 5,
            }
        )
        final, actions, original = run_with_repair(
            recipe, work, work / "out", backend_name="local", policy=RepairPolicy(enabled=False)
        )
        self.assertEqual(actions, [])
        self.assertIsNone(original)
        self.assertEqual(final.status, "failed")


class TestRecipePatch(unittest.TestCase):
    def test_patch_only_touches_environment_fields(self):
        recipe = Recipe.from_dict(
            {
                "name": "demo",
                "eval_cmd": "{python} evaluate.py",
                "install": ["{pip} install -r requirements.txt"],
                "metric": "accuracy",
                "timeout_minutes": 30,
            }
        )
        patched = _apply_patch(
            recipe, {"install": ["{pip} install tqdm"], "timeout_minutes": "double"}
        )
        self.assertEqual(patched.eval_cmd, recipe.eval_cmd)
        self.assertEqual(patched.metric, recipe.metric)
        self.assertEqual(patched.timeout_minutes, 60)
        self.assertEqual(
            patched.install,
            ["{pip} install -r requirements.txt", "{pip} install tqdm"],
        )
        self.assertEqual(recipe.install, ["{pip} install -r requirements.txt"])


if __name__ == "__main__":
    unittest.main()
