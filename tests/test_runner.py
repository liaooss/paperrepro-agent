"""Execution runner: command recording and failure classification."""

import io
import json
import os
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import helpers
from paperrepro.execute.backends import Backend
from paperrepro.execute.case import (
    _safe_extract,
    _select_claims,
    _with_target,
    clone_repo,
    fetch_paper,
    run_case,
)
from paperrepro.execute.recipe import Recipe
from paperrepro.models import Claim
from paperrepro.execute.runner import RunResult, classify_failure, execute_recipe


class TestBackendEnvironment(unittest.TestCase):
    def test_clean_env_strips_host_python_leakage(self):
        leaked = {
            "PYTHONPATH": r"E:\host\shim",
            "PYTHONHOME": r"E:\host\python",
            "PYTHONSTARTUP": r"E:\host\startup.py",
            "PYTHONUSERBASE": r"E:\host\userbase",
        }
        with mock.patch.dict("os.environ", leaked):
            env = Backend._clean_env()
        for key in leaked:
            self.assertNotIn(key, env)
        self.assertEqual(env.get("PYTHONUNBUFFERED"), os.environ.get("PYTHONUNBUFFERED"))


class TestClassification(unittest.TestCase):
    CASES = {
        "ENV_CONFLICT": 'ERROR: Could not find a version that satisfies the requirement torch==9.9',
        "MISSING_WEIGHTS": "FileNotFoundError: [Errno 2] No such file or directory: 'ckpt/model.pt'",
        "DATA_UNAVAILABLE": "requests.exceptions.HTTPError: 404 Client Error: Not Found for url",
        "OOM": "RuntimeError: CUDA out of memory. Tried to allocate 2.00 GiB",
        "NETWORK": "ConnectionError: Max retries exceeded with url",
    }

    def test_known_kinds(self):
        for expected, text in self.CASES.items():
            kind, line = classify_failure(text)
            self.assertEqual(kind, expected, text)
            self.assertTrue(line)

    def test_stdlib_404_is_data_unavailable(self):
        # urllib (standard library) reports a missing released asset as
        # "HTTP Error 404: Not Found", while requests says "404 Client Error".
        # Both mean the paper's data/checkpoint cannot be obtained.
        kind, line = classify_failure("urllib.error.HTTPError: HTTP Error 404: Not Found")
        self.assertEqual(kind, "DATA_UNAVAILABLE")
        self.assertTrue(line)

    def test_download_timeout_is_network_failure(self):
        kind, line = classify_failure(
            "error: Failed to download `numpy==2.5.5` cause: operation timed out"
        )
        self.assertEqual(kind, "NETWORK")
        self.assertTrue(line)

    def test_permission_error_is_not_data_unavailable(self):
        # Writing a result .pkl into a read-only dir is a local, fixable
        # problem - not missing data. It must not be reported as BLOCKED.
        text = (
            "Traceback (most recent call last):\n"
            "  File \"main.py\", line 361, in <module>\n"
            "PermissionError: [Errno 13] Permission denied: 'out/results.pkl'"
        )
        kind, line = classify_failure(text)
        self.assertEqual(kind, "PERMISSION_DENIED")
        self.assertIn("Permission denied", line)

    def test_unknown_kind(self):
        kind, line = classify_failure("Segmentation fault (core dumped)")
        self.assertEqual(kind, "COMMAND_FAILED")
        self.assertEqual(line, "")


class TestExecute(unittest.TestCase):
    def _workdir(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return Path(tmp.name)

    def test_metric_is_parsed_and_logged(self):
        work = self._workdir()
        out = work / "out"
        recipe = Recipe.from_dict(
            {
                "name": "smoke",
                "eval_cmd": '{python} -c "print(\'accuracy: 0.9130\')"',
                "metric": "accuracy",
                "metric_regex": r"accuracy:\s*(?P<value>\d+\.\d+)",
                "timeout_minutes": 5,
            }
        )
        run = execute_recipe(recipe, work, out, backend_name="local")
        self.assertEqual(run.status, "ok", run.failure_detail)
        self.assertAlmostEqual(run.metrics["accuracy"], 0.913)
        self.assertTrue((out / "run.json").exists())
        self.assertTrue((out / "commands.jsonl").exists())
        self.assertTrue(Path(run.commands[-1].log_path).exists())

    def test_failure_is_classified_and_recorded(self):
        work = self._workdir()
        recipe = Recipe.from_dict(
            {
                "name": "fails",
                "eval_cmd": '{python} -c "import sys; print(\'boom\'); sys.exit(4)"',
                "timeout_minutes": 5,
            }
        )
        run = execute_recipe(recipe, work, work / "out", backend_name="local")
        self.assertEqual(run.status, "failed")
        self.assertEqual(run.failure, "COMMAND_FAILED")
        self.assertEqual(run.commands[-1].exit_code, 4)

    def test_no_metric_is_a_failure_not_a_pass(self):
        work = self._workdir()
        recipe = Recipe.from_dict(
            {"name": "silent", "eval_cmd": '{python} -c "print(\'done\')"', "timeout_minutes": 5}
        )
        run = execute_recipe(recipe, work, work / "out", backend_name="local")
        self.assertEqual(run.status, "failed")
        self.assertEqual(run.failure, "NO_METRIC_PARSED")

    def test_unknown_backend(self):
        work = self._workdir()
        recipe = Recipe.from_dict({"name": "x", "eval_cmd": "true"})
        run = execute_recipe(recipe, work, work / "out", backend_name="kubernetes")
        self.assertEqual(run.status, "error")
        self.assertEqual(run.failure, "BACKEND_UNAVAILABLE")

    def test_install_runs_before_data(self):
        work = self._workdir()
        recipe = Recipe.from_dict(
            {
                "name": "order",
                "install": ['{python} -c "print(1)"'],
                "data": ['{python} -c "print(2)"'],
                "eval_cmd": '{python} -c "print(\'accuracy: 0.913\')"',
                "metric": "accuracy",
                "metric_regex": r"accuracy:\s*(?P<value>\d+\.\d+)",
                "timeout_minutes": 5,
            }
        )
        run = execute_recipe(recipe, work, work / "out", backend_name="local")
        self.assertEqual(run.status, "ok", run.failure_detail)
        labels = [Path(c.log_path).name for c in run.commands]
        self.assertLess(labels.index("01-install.log"), labels.index("01-data.log"))
        self.assertLess(labels.index("01-data.log"), labels.index("99-eval.log"))


class TestRunCaseWiring(unittest.TestCase):
    def test_executed_claims_are_linked_to_repository_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            recipe_path = work / "recipe.json"
            recipe_path.write_text(
                json.dumps({"name": "demo", "eval_cmd": "true", "metric": "accuracy"}),
                encoding="utf-8",
            )
            fake_run = RunResult(
                recipe="demo", backend="local", status="ok", metrics={"accuracy": 72.3}
            )
            with mock.patch(
                "paperrepro.execute.case.run_with_repair", return_value=(fake_run, [], None)
            ):
                assessment = run_case(
                    str(helpers.DEMO_PAPER),
                    str(helpers.DEMO_REPO),
                    work / "out",
                    recipe_path=recipe_path,
                )

            levels = {claim.id: claim.level for claim in assessment.claims}
            self.assertEqual(levels["C01"], "E2")
            rc17 = [f.detail for f in assessment.findings if f.rule_id == "RC17"]
            self.assertFalse(any("C01" in detail for detail in rc17))
            self.assertIn("Static risk findings", assessment.markdown)
            self.assertTrue(assessment.to_dict()["smoke"]["enabled"])

    def test_adapter_metrics_are_read_without_overwriting_log_metrics(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            out = work / "out"
            out.mkdir()
            (out / "metrics.json").write_text(
                json.dumps({"accuracy": 91.3, "f1": 0.1}), encoding="utf-8"
            )
            recipe_path = work / "recipe.json"
            recipe_path.write_text(
                json.dumps({"name": "demo", "eval_cmd": "true", "metric": "accuracy"}),
                encoding="utf-8",
            )
            fake_run = RunResult(
                recipe="demo", backend="local", status="ok", metrics={"f1": 0.5}
            )
            with mock.patch(
                "paperrepro.execute.case.run_with_repair", return_value=(fake_run, [], None)
            ):
                assessment = run_case(
                    str(helpers.DEMO_PAPER),
                    str(helpers.DEMO_REPO),
                    out,
                    recipe_path=recipe_path,
                    domain="computer_vision",
                )
            self.assertAlmostEqual(assessment.adapter_metrics["accuracy"], 0.913)
            self.assertAlmostEqual(assessment.run.metrics["accuracy"], 0.913)
            self.assertAlmostEqual(assessment.run.metrics["f1"], 0.5)
            self.assertAlmostEqual(
                assessment.to_dict()["adapter_metrics"]["accuracy"], 0.913
            )

    def test_missing_artifacts_are_noted_instead_of_raising(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            out = work / "out"
            out.mkdir()
            recipe_path = work / "recipe.json"
            recipe_path.write_text(
                json.dumps({"name": "demo", "eval_cmd": "true", "metric": "mae"}),
                encoding="utf-8",
            )
            fake_run = RunResult(recipe="demo", backend="local", status="ok", metrics={})
            with mock.patch(
                "paperrepro.execute.case.run_with_repair", return_value=(fake_run, [], None)
            ):
                assessment = run_case(
                    str(helpers.DEMO_PAPER),
                    str(helpers.DEMO_REPO),
                    out,
                    recipe_path=recipe_path,
                    domain="time_series",
                )
            self.assertEqual(assessment.adapter_metrics, {})
            self.assertTrue(
                any("no numeric evidence" in note for note in assessment.domain_profile.notes)
            )


class TestAcquisitionSafety(unittest.TestCase):
    def test_pdf_without_pdf_suffix_is_saved_as_pdf(self):
        class Response(io.BytesIO):
            headers = {"Content-Type": "application/pdf"}

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            with mock.patch(
                "paperrepro.execute.case.urllib.request.urlopen",
                return_value=Response(b"%PDF-1.7\n%fake"),
            ):
                path = fetch_paper("https://example.org/paper?id=123", dest)
            self.assertEqual(path.name, "paper.pdf")
            self.assertTrue(path.read_bytes().startswith(b"%PDF-"))

    def test_tar_member_outside_destination_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "bad.tar"
            payload = b"escaped"
            with tarfile.open(archive, "w") as tar:
                info = tarfile.TarInfo("../escape.txt")
                info.size = len(payload)
                tar.addfile(info, io.BytesIO(payload))
            with tarfile.open(archive) as tar:
                with self.assertRaises(RuntimeError):
                    _safe_extract(tar, Path(tmp) / "out")
            self.assertFalse((Path(tmp) / "escape.txt").exists())


class TestRepoAcquisition(unittest.TestCase):
    def test_git_clone_timeout_falls_back_to_tarball(self):
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
            payload = b"tarball fallback"
            info = tarfile.TarInfo("repo-main/README.md")
            info.size = len(payload)
            archive.addfile(info, io.BytesIO(payload))

        class Response(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "repo"
            with mock.patch(
                "subprocess.run",
                side_effect=subprocess.TimeoutExpired(["git", "clone"], 120),
            ), mock.patch(
                "urllib.request.urlopen", return_value=Response(buffer.getvalue())
            ):
                path = clone_repo("https://github.com/octo/repo.git", dest)
            self.assertTrue((path / "README.md").read_bytes().startswith(b"tarball"))
            self.assertTrue((path / ".paperrepro-commit").read_text().startswith("tarball:"))


class TestTargetClaim(unittest.TestCase):
    def test_explicit_target_survives_unrelated_auto_claim(self):
        claims = [
            Claim(id="C01", metric="accuracy", raw_metric="2-hop Acc.", value="10.0")
        ]
        recipe = Recipe(
            name="demo",
            eval_cmd="{python} main.py",
            target={"metric": "accuracy", "value": "81.0", "source": "Table 2"},
        )
        merged = _with_target(claims, recipe)
        self.assertEqual(len(merged), 2)
        self.assertEqual(merged[0].value, "81.0")
        self.assertEqual(merged[0].role, "paper")
        self.assertEqual(merged[0].id, "TARGET")

    def test_identical_target_is_not_duplicated(self):
        claims = [
            Claim(id="T01", metric="accuracy", raw_metric="Accuracy", value="81.0")
        ]
        recipe = Recipe(
            name="demo",
            eval_cmd="{python} main.py",
            target={"metric": "accuracy", "value": "81.0"},
        )
        merged = _with_target(claims, recipe)
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0].value, "81.0")
        self.assertEqual(merged[0].id, "TARGET")

    def test_target_id_avoids_existing_table_ids(self):
        claims = [
            Claim(id="T01", metric="f1", raw_metric="F1", value="0.5"),
            Claim(id="T02", metric="accuracy", raw_metric="Acc", value="10.0"),
        ]
        recipe = Recipe(
            name="demo",
            eval_cmd="{python} main.py",
            target={"metric": "accuracy", "value": "81.0"},
        )
        merged = _with_target(claims, recipe)
        self.assertEqual(merged[0].id, "TARGET")

    def test_claim_ids_filter_out_auto_extracted_noise(self):
        claims = [
            Claim(id="T01", metric="accuracy", raw_metric="Accuracy", value="81.0"),
            Claim(id="C01", metric="accuracy", raw_metric="2-hop Acc.", value="10.0"),
        ]
        recipe = Recipe(name="demo", eval_cmd="{python} main.py", claim_ids=["T01"])
        selected = _select_claims(claims, recipe)
        self.assertEqual([claim.id for claim in selected], ["T01"])

    def test_claim_ids_cannot_select_an_auto_claim_instead_of_the_target(self):
        # Regression: auto extraction started numbering inferred table claims
        # T01..., which collided with old recipes that used claim_ids=["T01"]
        # to select their explicit target. The curated value must win.
        claims = [
            Claim(id="T01", metric="accuracy", raw_metric="2-hop Acc.", value="10.0")
        ]
        recipe = Recipe(
            name="demo",
            eval_cmd="{python} main.py",
            claim_ids=["T01"],
            target={"metric": "accuracy", "value": "81.0", "source": "Table 2"},
        )
        selected = _select_claims(_with_target(claims, recipe), recipe)
        self.assertEqual(len(selected), 1)
        self.assertEqual(selected[0].id, "TARGET")
        self.assertEqual(selected[0].value, "81.0")


if __name__ == "__main__":
    unittest.main()
