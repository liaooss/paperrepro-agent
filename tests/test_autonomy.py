"""Autonomous planning: grounded LLM proposals with a deterministic fallback."""

import json
import tempfile
import unittest
from pathlib import Path

import helpers  # noqa: F401
from paperrepro.config import Settings
from paperrepro.execute.recipe import Recipe
from paperrepro.ingest.paper import load_paper
from paperrepro.ingest.repo import scan_repo
from paperrepro.models import Claim, Evidence
from paperrepro.plan import PlanError, PlanResult, autonomous_plan


class _FakeClient:
    def __init__(self, proposal):
        self.proposal = proposal
        self.available = True

    def plan_recipe(self, evidence, claims):
        return self.proposal


def _context():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "evaluate.py").write_text("print('accuracy: 0.91')\n", encoding="utf-8")
        (root / "requirements.txt").write_text("numpy\n", encoding="utf-8")
        (root / "paper.md").write_text(
            "# Paper\n\n## Results\n\n| Method | Accuracy |\n|---|---|\n| ours | 91.3 |\n",
            encoding="utf-8",
        )
        doc = load_paper(root / "paper.md")
        scan = scan_repo(root)
        claims = [
            Claim(
                id="C01",
                metric="accuracy",
                raw_metric="Accuracy",
                value="91.3",
                evidence=[Evidence(kind="paper", ref="Table 1", text="ours 91.3")],
            )
        ]
        yield root, doc, scan, claims


class TestAutonomousPlanning(unittest.TestCase):
    def test_grounded_llm_proposal_is_used(self):
        for root, doc, scan, claims in _context():
            proposal = {
                "eval_cmd": "{python} evaluate.py",
                "install": ["{pip} install -r requirements.txt"],
                "data": [],
                "metric": "accuracy",
                "metric_regex": "accuracy:\\s*(?P<value>\\d+\\.\\d+)",
                "timeout_minutes": 45,
                "tolerance_abs": 1.0,
                "target": {"value": "91.3", "source": "Table 1"},
                "rationale": "evaluate.py prints the headline accuracy",
                "evidence": ["evaluate.py exists", "requirements.txt exists"],
            }
            result = autonomous_plan(
                doc, scan, claims, name="demo", settings=Settings(), llm=_FakeClient(proposal)
            )
            self.assertIsInstance(result, PlanResult)
            self.assertEqual(result.source, "llm")
            self.assertTrue(result.llm_used)
            self.assertEqual(result.recipe.eval_cmd, "{python} evaluate.py")
            self.assertEqual(result.recipe.metric, "accuracy")
            self.assertEqual(result.recipe.target["value"], "91.3")
            self.assertIn("evaluate.py", " ".join(result.evidence))

    def test_ungrounded_proposal_falls_back_to_deterministic(self):
        for root, doc, scan, claims in _context():
            proposal = {"eval_cmd": "{python} nonexistent.py", "metric": "accuracy"}
            result = autonomous_plan(
                doc, scan, claims, settings=Settings(), llm=_FakeClient(proposal)
            )
            self.assertEqual(result.source, "inferred")
            self.assertFalse(result.llm_used)
            self.assertTrue(any("not grounded" in w for w in result.warnings))

    def test_unsafe_command_is_rejected(self):
        for root, doc, scan, claims in _context():
            proposal = {"eval_cmd": "{python} evaluate.py; rm -rf /", "metric": "accuracy"}
            result = autonomous_plan(
                doc, scan, claims, settings=Settings(), llm=_FakeClient(proposal)
            )
            self.assertEqual(result.source, "inferred")

    def test_no_llm_falls_back_by_default(self):
        for root, doc, scan, claims in _context():
            client = _FakeClient(None)
            client.available = False
            result = autonomous_plan(
                doc, scan, claims, settings=Settings(), llm=client
            )
            self.assertEqual(result.source, "inferred")
            self.assertTrue(any("no LLM" in w for w in result.warnings))

    def test_llm_required_raises_when_unavailable(self):
        for root, doc, scan, claims in _context():
            client = _FakeClient(None)
            client.available = False
            settings = Settings(autonomy_llm_required=True)
            with self.assertRaises(PlanError):
                autonomous_plan(doc, scan, claims, settings=settings, llm=client)

    def test_plan_result_serialises(self):
        for root, doc, scan, claims in _context():
            result = autonomous_plan(doc, scan, claims, settings=Settings())
            data = result.to_dict()
            self.assertIn("source", data)
            self.assertIn("recipe", data)
            self.assertEqual(data["recipe"]["name"], "auto")


if __name__ == "__main__":
    unittest.main()
