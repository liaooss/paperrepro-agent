"""Benchmark scoring against human labels."""

import json
import tempfile
import unittest
from pathlib import Path

import helpers  # noqa: F401
from paperrepro.benchmark import evaluate_benchmark, render_benchmark_markdown


class TestBenchmark(unittest.TestCase):
    def test_scores_verdicts_and_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, status in (("ok", "REPRODUCED"), ("bad", "NOT_REPRODUCED")):
                directory = root / name
                directory.mkdir()
                (directory / "results.json").write_text(
                    json.dumps(
                        {
                            "status": status,
                            "viability": {"recommendation": "USE" if name == "ok" else "AVOID"},
                        }
                    ),
                    encoding="utf-8",
                )
            manifest = root / "manifest.json"
            manifest.write_text(
                json.dumps(
                    {
                        "cases": [
                            {
                                "name": "ok",
                                "domain": "nlp",
                                "result": "ok/results.json",
                                "expected": "REPRODUCED",
                                "expected_reference": "HIGHLY_RECOMMENDED",
                            },
                            {
                                "name": "bad",
                                "domain": "cv",
                                "result": "bad/results.json",
                                "expected": "BLOCKED",
                                "expected_reference": "CANNOT_ASSESS",
                            },
                        ]
                    }
                ),
                encoding="utf-8",
            )
            report = evaluate_benchmark(manifest)
            self.assertEqual(len(report.rows), 2)
            self.assertAlmostEqual(report.accuracy, 0.5)
            self.assertEqual(report.confusion["REPRODUCED"]["REPRODUCED"], 1)
            self.assertEqual(report.confusion["BLOCKED"]["NOT_REPRODUCED"], 1)
            self.assertAlmostEqual(report.precision["REPRODUCED"], 1.0)
            self.assertAlmostEqual(report.recall["REPRODUCED"], 1.0)
            markdown = render_benchmark_markdown(report)
            self.assertIn("Verdict accuracy", markdown)
            self.assertIn("Confusion matrix", markdown)

    def test_rejects_bad_label(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "results.json").write_text(json.dumps({"status": "REPRODUCED"}), encoding="utf-8")
            manifest = root / "manifest.json"
            manifest.write_text(
                json.dumps({"cases": [{"result": "results.json", "expected": "MAYBE"}]}),
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                evaluate_benchmark(manifest)


if __name__ == "__main__":
    unittest.main()
