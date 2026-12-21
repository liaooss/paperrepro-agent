"""Planning: inferring a runnable recipe from a repository."""

import tempfile
import unittest
from pathlib import Path

import helpers
from paperrepro.ingest.paper import load_paper
from paperrepro.ingest.repo import scan_repo
from paperrepro.plan import PlanError, infer_recipe

PAPER = """# A Paper

## 4 Experiments

We report 91.3 accuracy on SST-2.
"""


class TestInference(unittest.TestCase):
    def _repo(self, files):
        return helpers.make_repo(files)

    def test_readme_command_is_used(self):
        repo = self._repo(
            {
                "README.md": "# demo\n\n```bash\npip install -e .\npython evaluate.py --split test\n```\n",
                "pyproject.toml": "[project]\nname = 'x'\n",
                "evaluate.py": "import argparse\n\nif __name__ == '__main__':\n    pass\n",
            }
        )
        try:
            doc = load_paper(helpers._write_paper(PAPER))
            recipe = infer_recipe(doc, scan_repo(repo))
            self.assertIn("evaluate.py", recipe.eval_cmd)
            self.assertEqual(recipe.source, "inferred")
            self.assertIn("install -e .", recipe.install[0])
        finally:
            helpers.cleanup(repo)

    def test_nested_manifest_does_not_trigger_editable_install(self):
        """A vendored demo's pyproject is not the release's own manifest."""
        repo = self._repo({
            "README.md": "# demo\n```bash\npython main.py\n```\n",
            "main.py": "if __name__ == '__main__':\n    pass\n",
            "models/demo/pyproject.toml": "[project]\nname = 'demo'\n",
        })
        try:
            doc = load_paper(helpers._write_paper(PAPER))
            recipe = infer_recipe(doc, scan_repo(repo))
            self.assertEqual(recipe.install, [])
            self.assertIn("only in a subdirectory", recipe.notes)
        finally:
            helpers.cleanup(repo)

    def test_download_console_script_is_not_an_experiment_entry(self):
        repo = self._repo({
            "README.md": "# demo\n",
            "pyproject.toml": (
                "[project]\nname = 'x'\n"
                "[project.scripts]\n"
                "download-data = 'xcli:main'\n"
            ),
            "xcli.py": "def main():\n    print('download')\n",
        })
        try:
            doc = load_paper(helpers._write_paper(PAPER))
            with self.assertRaises(PlanError):
                infer_recipe(doc, scan_repo(repo))
        finally:
            helpers.cleanup(repo)

    def test_makefile_target_uses_word_boundaries(self):
        repo = self._repo({
            "README.md": "# demo\n",
            "Makefile": "latest:\n\tpython helper.py\n",
            "helper.py": "def load():\n    return 1\n",
        })
        try:
            doc = load_paper(helpers._write_paper(PAPER))
            with self.assertRaises(PlanError):
                infer_recipe(doc, scan_repo(repo))
        finally:
            helpers.cleanup(repo)

    def test_nested_makefile_does_not_override_root_readme_entry(self):
        repo = self._repo({
            "README.md": "# demo\n```bash\npython foo.py\n```\n",
            "foo.py": "if __name__ == '__main__':\n    pass\n",
            "models/demo/Makefile": "train:\n\tpython train.py\n",
            "models/demo/train.py": "if __name__ == '__main__':\n    pass\n",
        })
        try:
            doc = load_paper(helpers._write_paper(PAPER))
            recipe = infer_recipe(doc, scan_repo(repo))
            self.assertEqual(recipe.eval_cmd, "{python} foo.py")
        finally:
            helpers.cleanup(repo)

    def test_readme_checkpoint_downloads_become_data_steps(self):
        repo = self._repo({
            "README.md": """# demo
```bash
python main.py
huggingface-cli download org/model --include "best_model/model.pth" --local-dir .
HF_ENDPOINT=https://hf-mirror.com \\
hf download org/model --include "best_model/model.pth" --local-dir .
```
""",
            "main.py": "if __name__ == '__main__':\n    pass\n",
        })
        try:
            doc = load_paper(helpers._write_paper(PAPER))
            recipe = infer_recipe(doc, scan_repo(repo))
            downloads = [cmd for cmd in recipe.data if "huggingface_hub.cli" in cmd]
            self.assertEqual(len(downloads), 1)
            self.assertIn('org/model --include "model.pth" --local-dir best_model', downloads[0])
            self.assertIn("checkpoint download(s)", recipe.notes)
        finally:
            helpers.cleanup(repo)

    def test_checkpoint_downloads_follow_default_mode(self):
        repo = self._repo({
            "README.md": """# demo
```bash
python main.py
huggingface-cli download org/model --include "best_model/model_uni.pth" --local-dir .
huggingface-cli download org/model --include "best_model/model_multi.pth" --local-dir .
```
""",
            "main.py": (
                "import argparse\n"
                "p = argparse.ArgumentParser()\n"
                "p.add_argument('--mode', default='uni', choices=['uni', 'multi'])\n"
                "if __name__ == '__main__':\n    pass\n"
            ),
        })
        try:
            doc = load_paper(helpers._write_paper(PAPER))
            recipe = infer_recipe(doc, scan_repo(repo))
            downloads = [cmd for cmd in recipe.data if "huggingface_hub" in cmd]
            self.assertEqual(len(downloads), 1)
            self.assertIn('model_uni.pth', downloads[0])
        finally:
            helpers.cleanup(repo)

    def test_existing_checkpoint_is_not_redownloaded(self):
        repo = self._repo({
            "README.md": '# demo\n```bash\npython main.py\nhuggingface-cli download org/model --include "best_model/model.pth" --local-dir .\n```\n',
            "main.py": "if __name__ == '__main__':\n    pass\n",
            "best_model/model.pth": "already present",
        })
        try:
            doc = load_paper(helpers._write_paper(PAPER))
            recipe = infer_recipe(doc, scan_repo(repo))
            self.assertFalse(any("huggingface_hub" in cmd for cmd in recipe.data))
        finally:
            helpers.cleanup(repo)

    def test_readme_beats_deep_demo_entry_point(self):
        """A README command wins over a benchmark.py buried in bundled demos."""
        repo = self._repo({
            "README.md": "# demo\n```bash\npython main.py\n```\n",
            "pyproject.toml": "[project]\nname = 'x'\n",
            "main.py": "if __name__ == '__main__':\n    pass\n",
            "models/demo/nested/benchmark.py": "if __name__ == '__main__':\n    pass\n",
        })
        try:
            doc = load_paper(helpers._write_paper(PAPER))
            recipe = infer_recipe(doc, scan_repo(repo))
            self.assertEqual(recipe.eval_cmd, "{python} main.py")
            self.assertIn("chosen from README", recipe.notes)
        finally:
            helpers.cleanup(repo)

    def test_user_data_root_removes_matching_download_step(self):
        paper = "# A Paper\n\n## 4 Experiments\n\nWe evaluate on CIFAR-10 and report accuracy.\n"
        repo = self._repo({
            "README.md": "# demo\n```bash\npython main.py\n```\n",
            "main.py": "if __name__ == '__main__':\n    pass\n",
        })
        try:
            with tempfile.TemporaryDirectory() as root:
                (Path(root) / "cifar-10-batches-py").mkdir()
                doc = load_paper(helpers._write_paper(paper))
                with_root = infer_recipe(doc, scan_repo(repo), data_root=root)
                without_root = infer_recipe(doc, scan_repo(repo))
        finally:
            helpers.cleanup(repo)
        self.assertFalse(any("b64decode" in cmd for cmd in with_root.data))
        self.assertTrue(any("b64decode" in cmd for cmd in without_root.data))
        self.assertIn("taken from user data root", with_root.notes)

    def test_setup_lines_are_rejected(self):
        repo = self._repo(
            {
                "README.md": "# demo\n```bash\npython -m venv .venv\npython -m pytest tests\n```\n",
                "requirements.txt": "torch==2.1.0\n",
            }
        )
        try:
            doc = load_paper(helpers._write_paper(PAPER))
            with self.assertRaises(PlanError):
                infer_recipe(doc, scan_repo(repo))
        finally:
            helpers.cleanup(repo)

    def test_config_driven_entry_point(self):
        repo = self._repo(
            {
                "README.md": "# demo\n",
                "requirements.txt": "torch==2.1.0\n",
                "train.py": (
                    "import argparse\n"
                    "p = argparse.ArgumentParser()\n"
                    'p.add_argument("--config", default="configs/base.yaml")\n'
                    "if __name__ == '__main__':\n    pass\n"
                ),
                "configs/base.yaml": "lr: 0.1\n",
            }
        )
        try:
            doc = load_paper(helpers._write_paper(PAPER))
            recipe = infer_recipe(doc, scan_repo(repo))
            self.assertIn("--config", recipe.eval_cmd)
            self.assertIn("configs/base.yaml", recipe.eval_cmd)
        finally:
            helpers.cleanup(repo)

    def test_odd_named_entry_point_inferred_from_code(self):
        # A script whose name is not train/eval still becomes the entry point
        # fully automatically when its code has strong train/eval signals.
        repo = self._repo({
            "README.md": "# demo\n",
            "requirements.txt": "torch==2.1.0\n",
            "launch.py": (
                "import torch\n"
                "from torch.utils.data import DataLoader\n"
                "import argparse\n"
                "p = argparse.ArgumentParser()\n"
                'p.add_argument("--epochs", type=int, default=10)\n'
                "def main():\n"
                "    loader = DataLoader([])\n"
                "    for epoch in range(10):\n"
                "        loss.backward()\n"
                "        optimizer.step()\n"
                "if __name__ == '__main__':\n    main()\n"
            ),
        })
        try:
            doc = load_paper(helpers._write_paper(PAPER))
            recipe = infer_recipe(doc, scan_repo(repo))
            self.assertIn("launch.py", recipe.eval_cmd)
            self.assertTrue(any("code evidence" in n for n in recipe.notes.split("; ")))
        finally:
            helpers.cleanup(repo)

    def test_packaged_console_script_is_an_entry_point(self):
        # A repo with no README command but a pyproject console_script naming
        # the training module should plan without a hand-written recipe.
        repo = self._repo({
            "README.md": "# demo\n",
            "pyproject.toml": (
                "[project]\nname = 'x'\n"
                "[project.scripts]\n"
                "x-train = 'xtrain:main'\n"
            ),
            "xtrain.py": "import torch\nif __name__ == '__main__':\n    pass\n",
        })
        try:
            doc = load_paper(helpers._write_paper(PAPER))
            recipe = infer_recipe(doc, scan_repo(repo))
            self.assertIn("xtrain", recipe.eval_cmd)
        finally:
            helpers.cleanup(repo)

    def test_nested_packaged_console_script_keeps_package_path(self):
        repo = self._repo({
            "README.md": "# demo\n",
            "pyproject.toml": (
                "[project.scripts]\n"
                "mytrain = 'mypkg.cli:main'\n"
            ),
            "mypkg/cli.py": "import torch\nif __name__ == '__main__':\n    pass\n",
        })
        try:
            doc = load_paper(helpers._write_paper(PAPER))
            recipe = infer_recipe(doc, scan_repo(repo))
            self.assertIn("-m mypkg.cli", recipe.eval_cmd)
        finally:
            helpers.cleanup(repo)

    def test_makefile_eval_target_is_an_entry_point(self):
        repo = self._repo({
            "README.md": "# demo\n",
            "Makefile": "eval:\n\tpython evaluate.py\n",
            "evaluate.py": "import torch\nif __name__ == '__main__':\n    pass\n",
        })
        try:
            doc = load_paper(helpers._write_paper(PAPER))
            recipe = infer_recipe(doc, scan_repo(repo))
            self.assertIn("evaluate.py", recipe.eval_cmd)
        finally:
            helpers.cleanup(repo)

    def test_converter_scripts_are_not_experiments(self):
        repo = self._repo(
            {
                "README.md": "# demo\n",
                "requirements.txt": "torch==2.1.0\n",
                "convert_weights.py": "if __name__ == '__main__':\n    pass\n",
                "check_repo.py": "if __name__ == '__main__':\n    pass\n",
            }
        )
        try:
            doc = load_paper(helpers._write_paper(PAPER))
            with self.assertRaises(PlanError):
                infer_recipe(doc, scan_repo(repo))
        finally:
            helpers.cleanup(repo)

    def test_metric_comes_from_the_paper(self):
        repo = self._repo(
            {
                "README.md": "# demo\n```bash\npython eval.py\n```\n",
                "requirements.txt": "torch==2.1.0\n",
                "eval.py": "if __name__ == '__main__':\n    pass\n",
            }
        )
        try:
            doc = load_paper(helpers._write_paper(PAPER))
            recipe = infer_recipe(doc, scan_repo(repo))
            self.assertEqual(recipe.metric, "accuracy")
        finally:
            helpers.cleanup(repo)

    def test_metric_candidates_are_ranked_and_exposed(self):
        # Ranking is exposed so a reviewer can spot a suspicious winner (e.g.
        # an auxiliary metric that appears in more table rows than the headline).
        from paperrepro.plan.infer import _metric_candidates

        class _Claim:
            def __init__(self, metric, role):
                self.metric = metric
                self.role = role

        class _Doc:
            pass

        doc = _Doc()
        # Patch extract_claims at the module the helper calls.
        from unittest import mock

        claims = [
            _Claim("affiliation_f1", "paper"),
            _Claim("affiliation_f1", "paper"),
            _Claim("accuracy", "paper"),
            _Claim("accuracy", "code"),  # code-side claims are ignored
        ]
        with mock.patch("paperrepro.plan.infer.extract_claims", return_value=claims):
            ranked = _metric_candidates(doc)
        self.assertEqual(ranked, [("affiliation_f1", 2), ("accuracy", 1)])

    def test_inferred_notes_disclose_metric_candidates(self):
        # The generated recipe note must contain the ranked candidates and call
        # out a tie, so a wrong metric is visible at --plan-only time.
        from unittest import mock

        repo = self._repo(
            {
                "README.md": "# demo\n```bash\npython eval.py\n```\n",
                "requirements.txt": "torch==2.1.0\n",
                "eval.py": "if __name__ == '__main__':\n    pass\n",
            }
        )
        try:
            doc = load_paper(helpers._write_paper(PAPER))
            with mock.patch(
                "paperrepro.plan.infer._metric_candidates",
                return_value=[("affiliation_f1", 3), ("vus_pr", 3), ("accuracy", 1)],
            ):
                recipe = infer_recipe(doc, scan_repo(repo))
            self.assertIn("candidates:", recipe.notes)
            self.assertIn("affiliation_f1=3", recipe.notes)
            self.assertIn("vus_pr=3", recipe.notes)
            self.assertIn("tie", recipe.notes.lower())
        finally:
            helpers.cleanup(repo)

    def test_tied_metric_resolved_by_code_evidence(self):
        # A table-heavy paper names several metrics equally often. The one the
        # code actually computes wins the tie; a metric absent from code loses.
        from unittest import mock

        from paperrepro.plan.infer import _choose_metric

        repo = self._repo({
            "README.md": "# demo\n",
            "train.py": "import torch\nscores = [f1, accuracy]\nprint(f1)\n",
        })
        try:
            scan = scan_repo(repo)

            class _Claim:
                def __init__(self, metric):
                    self.metric = metric
                    self.role = "paper"

            claims = [
                _Claim("affiliation_f1"), _Claim("affiliation_f1"),
                _Claim("f1"), _Claim("f1"),
            ]
            doc = load_paper(helpers._write_paper(PAPER))
            with mock.patch("paperrepro.plan.infer.extract_claims", return_value=claims):
                metric, note = _choose_metric(doc, scan)
            self.assertEqual(metric, "f1")
            self.assertIn("code evidence", note)
        finally:
            helpers.cleanup(repo)

    def test_notebook_code_evidence_breaks_metric_tie(self):
        # scan_repo labels .ipynb as "notebook"; the tie-break must read it.
        repo = self._repo({
            "README.md": "# demo\n",
            "analysis.ipynb": '{"cells": [{"source": ["f1 = compute_f1()"]}]}\n',
        })
        try:
            scan = scan_repo(repo)

            class _Claim:
                def __init__(self, metric):
                    self.metric = metric
                    self.role = "paper"

            claims = [_Claim("accuracy"), _Claim("f1")]
            doc = load_paper(helpers._write_paper(PAPER))
            from unittest import mock
            from paperrepro.plan.infer import _choose_metric
            with mock.patch("paperrepro.plan.infer.extract_claims", return_value=claims):
                metric, note = _choose_metric(doc, scan)
            self.assertEqual(metric, "f1")
            self.assertIn("code evidence", note)
        finally:
            helpers.cleanup(repo)

    def test_choose_metric_uses_precomputed_candidates(self):
        from unittest import mock
        from paperrepro.plan.infer import _choose_metric

        with mock.patch("paperrepro.plan.infer.extract_claims") as extract:
            metric, note = _choose_metric(None, None, [("accuracy", 3)])
        self.assertEqual(metric, "accuracy")
        self.assertEqual(note, "")
        extract.assert_not_called()

    def test_derived_metric_beats_its_base_in_a_tie(self):
        from paperrepro.plan.infer import _choose_metric

        repo = self._repo({
            "README.md": "# demo\n",
            "train.py": "top5_accuracy = compute_top5()\n",
        })
        try:
            scan = scan_repo(repo)
            doc = load_paper(helpers._write_paper(PAPER))
            metric, note = _choose_metric(
                doc, scan, [("accuracy", 2), ("top5_accuracy", 2)]
            )
            self.assertEqual(metric, "top5_accuracy")
            self.assertIn("most specific", note)
        finally:
            helpers.cleanup(repo)

    def test_entry_point_without_main_guard_is_flagged(self):
        repo = self._repo({
            "README.md": "# demo\n",
            "main.py": "print('loading data')\n",
        })
        try:
            doc = load_paper(helpers._write_paper(PAPER))
            recipe = infer_recipe(doc, scan_repo(repo))
            self.assertIn("main.py", recipe.eval_cmd)
            notes = recipe.notes.split("; ")
            self.assertTrue(any("no __main__ guard" in n for n in notes))
        finally:
            helpers.cleanup(repo)

    def test_module_entry_point_warnings_resolve_source(self):
        repo = self._repo({
            "README.md": "# demo\n```bash\npython -m mypkg.cli\n```\n",
            "mypkg/cli.py": (
                "import torch\n"
                "device = torch.device('cuda')\n"
                "print('start')\n"
            ),
        })
        try:
            doc = load_paper(helpers._write_paper(PAPER))
            recipe = infer_recipe(doc, scan_repo(repo))
            self.assertIn("-m mypkg.cli", recipe.eval_cmd)
            notes = recipe.notes.split("; ")
            self.assertTrue(any("no __main__ guard" in n for n in notes))
            self.assertTrue(any("hard-codes CUDA" in n for n in notes))
        finally:
            helpers.cleanup(repo)

    def test_package_module_entry_point_warnings_resolve_init(self):
        repo = self._repo({
            "README.md": "# demo\n```bash\npython -m mypkg\n```\n",
            "mypkg/__init__.py": "device = torch.device('cuda')\nprint('start')\n",
        })
        try:
            doc = load_paper(helpers._write_paper(PAPER))
            recipe = infer_recipe(doc, scan_repo(repo))
            self.assertIn("-m mypkg", recipe.eval_cmd)
            notes = recipe.notes.split("; ")
            self.assertTrue(any("no __main__ guard" in n for n in notes))
            self.assertTrue(any("hard-codes CUDA" in n for n in notes))
        finally:
            helpers.cleanup(repo)

    def test_package_module_cuda_in_main_is_flagged(self):
        repo = self._repo({
            "README.md": "# demo\n```bash\npython -m mypkg\n```\n",
            "mypkg/__init__.py": "if __name__ == '__main__':\n    pass\n",
            "mypkg/__main__.py": (
                "import torch\n"
                "device = torch.device('cuda')\n"
                "print('start')\n"
            ),
        })
        try:
            doc = load_paper(helpers._write_paper(PAPER))
            recipe = infer_recipe(doc, scan_repo(repo))
            self.assertIn("-m mypkg", recipe.eval_cmd)
            notes = recipe.notes.split("; ")
            self.assertTrue(any("hard-codes CUDA" in n for n in notes))
        finally:
            helpers.cleanup(repo)

    def test_hard_coded_cuda_entry_point_is_flagged(self):
        repo = self._repo({
            "README.md": "# demo\n```bash\npython train.py\n```\n",
            "train.py": (
                "import torch\n"
                "device = torch.device('cuda')\n"
                "if __name__ == '__main__':\n    pass\n"
            ),
        })
        try:
            doc = load_paper(helpers._write_paper(PAPER))
            recipe = infer_recipe(doc, scan_repo(repo))
            notes = recipe.notes.split("; ")
            self.assertTrue(any("hard-codes CUDA" in n for n in notes))
        finally:
            helpers.cleanup(repo)

    def test_cuda_entry_point_is_ranked_below_a_clean_alternative(self):
        repo = self._repo({
            "README.md": "# demo\n```bash\npython main.py\npython demo.py\n```\n",
            "main.py": (
                "import torch\n"
                "device = torch.device('cuda')\n"
                "if __name__ == '__main__':\n    pass\n"
            ),
            "demo.py": "if __name__ == '__main__':\n    pass\n",
        })
        try:
            doc = load_paper(helpers._write_paper(PAPER))
            recipe = infer_recipe(doc, scan_repo(repo))
            self.assertIn("demo.py", recipe.eval_cmd)
            self.assertNotIn("main.py", recipe.eval_cmd)
        finally:
            helpers.cleanup(repo)


if __name__ == "__main__":
    unittest.main()
