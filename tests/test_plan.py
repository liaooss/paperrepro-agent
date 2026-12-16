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
            self.assertIn("top two are tied", recipe.notes)
        finally:
            helpers.cleanup(repo)


if __name__ == "__main__":
    unittest.main()
