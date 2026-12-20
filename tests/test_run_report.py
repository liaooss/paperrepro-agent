"""Rendering of the executed-run report (comparison table + dataset inventory)."""

import unittest

import helpers  # noqa: F401
from paperrepro.execute.case import RunAssessment
from paperrepro.execute.compare import ClaimOutcome
from paperrepro.execute.datasets import DatasetRecord
from paperrepro.execute.recipe import Recipe
from paperrepro.execute.report import render_run_console, render_run_markdown
from paperrepro.execute.runner import RunResult
from paperrepro.execute.viability import Viability


def _assessment(records, outcomes):
    return RunAssessment(
        name="demo",
        paper="paper.pdf",
        repo="repo",
        recipe=Recipe(name="demo", eval_cmd="{python} main.py"),
        run=RunResult(recipe="demo", backend="local", status="failed", failure="NO_METRIC_PARSED"),
        outcomes=outcomes,
        viability=Viability(score=2.2, recommendation="do_not_use"),
        datasets=records,
        status="INSUFFICIENT_EVIDENCE",
        status_reason="no measurement",
    )


class TestRunReport(unittest.TestCase):
    def test_dataset_section_shows_public_and_non_public(self):
        records = [
            DatasetRecord("cifar10", "public", "public source", "https://example.org/a.tar.gz", "data"),
            DatasetRecord("mimic3", "non_public", "PhysioNet credentialed access"),
        ]
        text = render_run_markdown(_assessment(records, []))
        self.assertIn("## Datasets", text)
        self.assertIn("public (downloaded)", text)
        self.assertIn("non-public dataset", text)
        self.assertIn("PhysioNet credentialed access", text)
        self.assertIn("cannot be downloaded automatically", text)

    def test_dataset_section_distinguishes_user_and_cached_data(self):
        records = [
            DatasetRecord(
                "cifar10", "user_provided",
                "user-provided data root; no download attempted", "", r"E:\data\cifar10",
            ),
            DatasetRecord(
                "sst2", "public", "verified cache present; download skipped",
                "https://example.org/sst2.zip", "data",
            ),
        ]
        text = render_run_markdown(_assessment(records, []))
        self.assertIn("| cifar10 | user-provided |", text)
        self.assertIn("| sst2 | public (cached) |", text)
        self.assertIn(r"E:\data\cifar10", text)

    def test_report_separates_status_advice_and_research_value(self):
        text = render_run_markdown(_assessment([], []))
        self.assertIn("## How to read this report", text)
        self.assertIn("**Reproduction status**", text)
        self.assertIn("**Adoption recommendation**", text)
        self.assertIn("**Research-value evaluation**", text)
        self.assertIn("not a judgment of the paper's quality", text)
        self.assertIn("not scientific merit", text)

    def test_no_recommendation_says_only_viability_is_reported(self):
        text = render_run_markdown(_assessment([], []))
        self.assertIn("No adoption recommendation was generated", text)
        self.assertIn("only execution viability is reported", text)
        self.assertIn("## Recommendation", text)

    def test_console_report_states_the_reading_contract(self):
        text = render_run_console(_assessment([], []))
        self.assertIn("status=reproduction verdict", text)
        self.assertIn("advice=adoption guidance", text)
        self.assertIn("not research value", text)
        self.assertIn("advice    none generated; execution viability only", text)

    def test_comparison_table_has_note_column(self):
        outcome = ClaimOutcome(
            claim_id="C01",
            metric="accuracy",
            raw_metric="Accuracy",
            paper_value="91.3",
            measured=None,
            delta=None,
            status="NOT_RUN",
            note="the run did not report this metric",
        )
        text = render_run_markdown(_assessment([], [outcome]))
        self.assertIn("| Claim | Metric | Paper | Measured | Delta (points) | Status | Note |", text)
        self.assertIn("the run did not report this metric", text)
        self.assertIn("not run", text)


if __name__ == "__main__":
    unittest.main()
