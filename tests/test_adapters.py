"""Domain adapters: evidence-only inference and stdlib metric evaluation."""

from __future__ import annotations

import math
import unittest

import helpers  # noqa: F401
from paperrepro.adapters import (
    MANUAL_NOTE,
    DomainAdapter,
    ExperimentProfile,
    detect_domain,
    get_adapter,
    list_adapters,
)
from paperrepro.execute.recipe import Recipe
from paperrepro.models import CodeFile, PaperDoc, RepoScan


def paper(text: str, title: str = "Study") -> PaperDoc:
    return PaperDoc(path="paper.md", format="markdown", title=title, text=text)


def scan(
    text: str = "",
    *,
    files: tuple[tuple[str, str], ...] = (),
    manifests: dict[str, str] | None = None,
    readme: str = "",
) -> RepoScan:
    code_files = [
        CodeFile(path=path, lang="python", lines=len(body.splitlines()), text=body)
        for path, body in files
    ]
    return RepoScan(
        root="repo",
        files=code_files,
        manifests=manifests or {},
        readme=readme,
    )


DOMAIN_SAMPLES: tuple[tuple[str, str, PaperDoc, RepoScan], ...] = (
    (
        "computer_vision",
        "Image classification on ImageNet with a ResNet. We report Top-1 accuracy "
        "and train with a batch size of 256 for 90 epochs.",
        paper(
            "Image classification on ImageNet with a ResNet. We report Top-1 accuracy "
            "and train with a batch size of 256 for 90 epochs."
        ),
        scan(
            "from torchvision import transforms",
            files=(("src/vision/train.py", "import torchvision"),),
            manifests={"requirements.txt": "torchvision"},
            readme="ImageNet evaluation",
        ),
    ),
    (
        "nlp",
        "Natural language processing for text classification on SST-2 with BERT. "
        "We report macro-F1.",
        paper(
            "Natural language processing for text classification on SST-2 with BERT. "
            "We report macro-F1."
        ),
        scan(
            "from transformers import BertModel",
            files=(("src/nlp/train.py", "from transformers import BertModel"),),
            manifests={"requirements.txt": "transformers"},
            readme="BERT fine-tuning",
        ),
    ),
    (
        "time_series",
        "Time series forecasting on ETTh1. We report MAE and RMSE on the test split.",
        paper("Time series forecasting on ETTh1. We report MAE and RMSE on the test split."),
        scan(
            "from statsmodels.tsa import api",
            files=(("src/timeseries/informer.py", "statsmodels"),),
            manifests={"requirements.txt": "statsmodels"},
            readme="Time-series forecasts",
        ),
    ),
    (
        "graph_learning",
        "Graph neural network for node classification on Cora using message passing.",
        paper("Graph neural network for node classification on Cora."),
        scan(
            "import torch_geometric",
            files=(("src/graph/model.py", "torch_geometric"),),
            manifests={"requirements.txt": "torch_geometric"},
            readme="GNN training",
        ),
    ),
    (
        "scientific_ml",
        "Physics-informed neural network (PINN) for PDE solving. We evaluate RMSE "
        "on held-out collocation points from QM9.",
        paper(
            "Physics-informed neural network (PINN) for PDE solving. We evaluate RMSE "
            "on held-out collocation points from QM9."
        ),
        scan(
            "import jax",
            files=(("src/solver/pinn.py", "import jax"),),
            manifests={"requirements.txt": "jax"},
            readme="PINN solver",
        ),
    ),
)


class TestRegistry(unittest.TestCase):
    def test_list_and_get_adapters(self):
        names = list_adapters()
        self.assertEqual(
            names,
            [
                "computer_vision",
                "graph_learning",
                "nlp",
                "scientific_ml",
                "time_series",
            ],
        )
        for name in names:
            adapter = get_adapter(name)
            self.assertIsInstance(adapter, DomainAdapter)
            self.assertEqual(adapter.name, name)
        self.assertEqual(get_adapter("cv").name, "computer_vision")
        self.assertEqual(get_adapter("generic").name, "generic")
        with self.assertRaises(KeyError):
            get_adapter("not-a-domain")

    def test_detect_domain_for_each_domain(self):
        for expected, _, doc, repo in DOMAIN_SAMPLES:
            with self.subTest(domain=expected):
                self.assertEqual(detect_domain(doc, repo), expected)

    def test_detect_domain_unknown_is_generic(self):
        doc = paper(
            "A study of municipal bicycle lanes and procurement records. "
            "The discussion focuses on urban planning."
        )
        self.assertEqual(detect_domain(doc, scan()), "generic")


class TestAdapterBehaviour(unittest.TestCase):
    def _profile(self, name: str) -> ExperimentProfile:
        for expected, _, doc, repo in DOMAIN_SAMPLES:
            if expected == name:
                return get_adapter(name).identify(doc, repo)
        raise AssertionError(f"no sample for {name}")

    def _check_profile(self, name: str, task: str, dataset: str):
        profile = self._profile(name)
        self.assertEqual(profile.domain, name)
        self.assertEqual(profile.task_type, task)
        self.assertIn(dataset, profile.datasets)
        self.assertGreaterEqual(profile.confidence, 0.5)
        self.assertTrue(any("paper text mentions" in n for n in profile.notes))
        self.assertTrue(profile.training_hints or profile.data_hints)

    def _check_augment(self, name: str):
        profile = self._profile(name)
        recipe = Recipe(
            name="case",
            eval_cmd="{python} evaluate.py --split dev",
            install=["{pip} install -r requirements.txt"],
            data=["{python} prepare.py"],
            metric="rmse",
            notes="curated note",
            env={"CUDA_VISIBLE_DEVICES": "0"},
            harness_dir="harness",
        )
        augmented = get_adapter(name).augment_recipe(recipe, profile)
        self.assertEqual(augmented.eval_cmd, recipe.eval_cmd)
        self.assertEqual(augmented.install, recipe.install)
        self.assertEqual(augmented.data, recipe.data)
        self.assertEqual(augmented.env, recipe.env)
        self.assertEqual(augmented.harness_dir, recipe.harness_dir)
        self.assertEqual(recipe.metric, "rmse")
        self.assertEqual(recipe.notes, "curated note")
        self.assertEqual(recipe.target, {})
        self.assertIn("curated note", augmented.notes)
        self.assertIn(f"domain adapter: {name}", augmented.notes)
        self.assertTrue(augmented.target)

    def test_computer_vision_identify_augment_evaluate(self):
        self._check_profile("computer_vision", "image_classification", "imagenet")
        self._check_augment("computer_vision")
        profile = self._profile("computer_vision")
        self.assertEqual(profile.training_hints.get("batch_size"), "256")
        self.assertEqual(profile.training_hints.get("epochs"), "90")
        result = get_adapter("computer_vision").evaluate(
            [1.0, 0.0, 1.0, 1.0], [1.0, 0.0, 0.0, 1.0], "accuracy"
        )
        self.assertEqual(result, {"accuracy": 0.75})

    def test_nlp_identify_augment_evaluate(self):
        self._check_profile("nlp", "text_classification", "sst2")
        self._check_augment("nlp")
        profile = self._profile("nlp")
        self.assertIn("f1", profile.metrics)
        self.assertEqual(
            get_adapter("nlp").augment_recipe(
                Recipe(name="n", eval_cmd="run", metric="rmse"), profile
            ).metric,
            "f1",
        )
        result = get_adapter("nlp").evaluate(
            [0.0, 1.0, 1.0, 0.0], [0.0, 1.0, 0.0, 0.0], "macro-f1"
        )
        self.assertAlmostEqual(result["f1"], 11 / 15)

    def test_time_series_identify_augment_evaluate(self):
        self._check_profile("time_series", "time_series_forecasting", "etth1")
        self._check_augment("time_series")
        result = get_adapter("time_series").evaluate(
            [1.0, 2.0, 3.0], [1.0, 4.0, 5.0], "mae"
        )
        self.assertAlmostEqual(result["mae"], 4 / 3)

    def test_graph_learning_identify_augment_evaluate(self):
        self._check_profile("graph_learning", "node_classification", "cora")
        self._check_augment("graph_learning")
        result = get_adapter("graph_learning").evaluate(
            [0.1, 0.4, 0.35, 0.8], [0.0, 0.0, 1.0, 1.0], "auroc"
        )
        self.assertEqual(result, {"auroc": 0.75})
        self.assertIn("binary ranking", get_adapter("graph_learning").last_note)

    def test_scientific_ml_identify_augment_evaluate(self):
        self._check_profile("scientific_ml", "pde_solving", "qm9")
        self._check_augment("scientific_ml")
        result = get_adapter("scientific_ml").evaluate(
            [1.0, 2.0, 3.0], [1.0, 2.0, 5.0], "rmse"
        )
        self.assertAlmostEqual(result["rmse"], math.sqrt(4 / 3))

    def test_shared_metrics_for_every_adapter(self):
        for name in list_adapters():
            adapter = get_adapter(name)
            with self.subTest(adapter=name):
                self.assertEqual(
                    adapter.evaluate([1, 0, 1], [1, 0, 1], "accuracy"),
                    {"accuracy": 1.0},
                )
                self.assertAlmostEqual(
                    adapter.evaluate([0, 1, 1, 0], [0, 1, 0, 0], "micro-f1")["f1"],
                    0.75,
                )
                self.assertAlmostEqual(
                    adapter.evaluate([1, 2, 3], [1, 4, 5], "rmse")["rmse"],
                    math.sqrt(8 / 3),
                )
                self.assertEqual(
                    adapter.evaluate([1, 2, 3], [1, 2, 3], "r2"), {"r2": 1.0}
                )

    def test_unsupported_metric_is_empty_and_noted(self):
        for name in list_adapters():
            adapter = get_adapter(name)
            with self.subTest(adapter=name):
                self.assertEqual(adapter.evaluate([1.0], [1.0], "bleu"), {})
                self.assertIn(MANUAL_NOTE, adapter.last_note)

    def test_unsupported_profile_metric_is_noted_in_recipe(self):
        adapter = get_adapter("nlp")
        profile = ExperimentProfile(
            domain="nlp", task_type="machine_translation", metrics=["bleu"], confidence=0.9
        )
        recipe = Recipe(name="t", eval_cmd="run", metric="accuracy")
        augmented = adapter.augment_recipe(recipe, profile)
        self.assertEqual(augmented.metric, "accuracy")
        self.assertIn("no stdlib evaluator for bleu", augmented.notes)

    def test_invalid_eval_inputs_are_not_silent(self):
        adapter = get_adapter("time_series")
        self.assertEqual(adapter.evaluate([], [], "mae"), {})
        self.assertIn(MANUAL_NOTE, adapter.last_note)
        self.assertEqual(adapter.evaluate([1.0], [0.0, 1.0], "mae"), {})
        self.assertEqual(adapter.evaluate(["x"], [1.0], "mae"), {})


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
