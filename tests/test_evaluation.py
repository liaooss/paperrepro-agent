"""Research-reference evaluation layer."""

import copy
import unittest

import helpers  # noqa: F401
from paperrepro.audit.config_audit import ParamCheck
from paperrepro.evaluation import (
    DIMENSION_NAMES,
    MAX_SCORE,
    RECOMMENDATIONS,
    evaluate,
    render_evaluation_markdown,
)
from paperrepro.execute.case import RunAssessment
from paperrepro.execute.compare import ClaimOutcome
from paperrepro.execute.recipe import Recipe
from paperrepro.execute.runner import RunResult
from paperrepro.execute.seeds import SeedSummary
from paperrepro.execute.viability import Viability
from paperrepro.models import Claim, Evidence


def _claim(cid="C01", level="E1", value="91.3"):
    return Claim(
        id=cid,
        metric="accuracy",
        raw_metric="Accuracy",
        value=value,
        dataset="SST-2",
        role="paper",
        level=level,
        evidence=[Evidence(kind="paper", ref="Table 1")],
        code_evidence=[Evidence(kind="code", ref="evaluate.py:12")],
    )


def _outcome(cid="C01", status="MATCH", measured=91.3, delta=0.0):
    return ClaimOutcome(
        claim_id=cid,
        metric="accuracy",
        raw_metric="Accuracy",
        paper_value="91.3",
        measured=measured,
        delta=delta,
        status=status,
    )


def _audit(status="MATCH", code_value="32"):
    return ParamCheck(
        param="batch_size",
        paper_value="32",
        code_value=code_value,
        status=status,
        paper_ref="Section 3: \"batch size 32\"",
        code_ref="config.py:8",
    )


def _assessment(
    status="REPRODUCED",
    outcomes=None,
    claims=None,
    audit=None,
    findings=None,
    seed_summary=None,
    run=None,
):
    outcomes = [_outcome()] if outcomes is None else outcomes
    claims = [_claim()] if claims is None else claims
    audit = [_audit()] if audit is None else audit
    findings = [] if findings is None else findings
    run = run or RunResult(
        recipe="case",
        backend="local",
        status="ok",
        metrics={"accuracy": 91.3},
        duration_s=600.0,
        disk_gb=1.0,
    )
    recipe = Recipe(
        name="case",
        eval_cmd="{python} evaluate.py",
        seeds=list(getattr(seed_summary, "seeds", []) or []),
    )
    return RunAssessment(
        name="case",
        paper="paper.pdf",
        repo="repo",
        recipe=recipe,
        run=run,
        outcomes=outcomes,
        viability=Viability(score=5.0, recommendation="USE"),
        claims=claims,
        findings=findings,
        audit=audit,
        seed_summary=seed_summary,
        status=status,
        status_reason="assembled for evaluation test",
    )


class TestResearchEvaluation(unittest.TestCase):
    def _dimension(self, evaluation, name):
        return next(d for d in evaluation.dimensions if d.name == name)

    def test_public_shape_and_principles(self):
        evaluation = evaluate(_assessment())
        self.assertEqual([d.name for d in evaluation.dimensions], list(DIMENSION_NAMES))
        self.assertTrue(all(d.max_score == MAX_SCORE for d in evaluation.dimensions))
        self.assertIn(evaluation.reproducibility_status, {"REPRODUCED", "PARTIALLY_REPRODUCED", "NOT_REPRODUCED", "BLOCKED", "INSUFFICIENT_EVIDENCE"})
        self.assertIn(evaluation.recommendation, RECOMMENDATIONS)
        self.assertIn("复现成功不等于学术价值高", evaluation.rationale)
        self.assertIn("无法复现不等于无价值", evaluation.rationale)
        self.assertIn("不能声称统计显著", evaluation.rationale)
        self.assertTrue(evaluation.evidence)
        data = evaluation.to_dict()
        self.assertEqual(data["scores"]["research_value"], self._dimension(evaluation, "research_value").score)
        self.assertEqual(data["dimensions"][0]["name"], "reproducibility")

    def test_successful_reproduction_is_highly_recommended(self):
        evaluation = evaluate(_assessment())
        self.assertEqual(evaluation.reproducibility_status, "REPRODUCED")
        self.assertEqual(evaluation.recommendation, "HIGHLY_RECOMMENDED")
        self.assertGreaterEqual(self._dimension(evaluation, "reproducibility").score, 4.5)

    def test_partial_reproduction_is_conditional(self):
        claims = [_claim("C01"), _claim("C02")]
        outcomes = [_outcome("C01"), _outcome("C02", "MISMATCH", 86.3, -5.0)]
        evaluation = evaluate(
            _assessment("PARTIALLY_REPRODUCED", outcomes=outcomes, claims=claims)
        )
        self.assertEqual(evaluation.reproducibility_status, "PARTIALLY_REPRODUCED")
        self.assertEqual(evaluation.recommendation, "CONDITIONAL_RECOMMENDED")
        reproducibility = self._dimension(evaluation, "reproducibility").score
        self.assertGreater(reproducibility, 1.0)
        self.assertLess(reproducibility, 5.0)

    def test_clear_inconsistency_is_cautious(self):
        claims = [_claim("C01", level="X")]
        outcomes = [_outcome("C01", "MISMATCH", 80.0, -11.3)]
        audit = [_audit(status="MISMATCH", code_value="64")]
        evaluation = evaluate(
            _assessment(
                "NOT_REPRODUCED",
                outcomes=outcomes,
                claims=claims,
                audit=audit,
            )
        )
        self.assertEqual(evaluation.recommendation, "CAUTIOUS")
        self.assertLess(self._dimension(evaluation, "reproducibility").score, 2.0)
        self.assertIn("无法复现不等于无价值", evaluation.rationale)

    def test_blocked_and_no_evidence_cannot_assess(self):
        blocked_run = RunResult(
            recipe="case",
            backend="local",
            status="failed",
            failure="MISSING_WEIGHTS",
            failure_detail="weights.pt missing",
        )
        blocked = evaluate(
            _assessment(
                "BLOCKED",
                outcomes=[],
                claims=[_claim()],
                audit=[],
                run=blocked_run,
            )
        )
        self.assertEqual(blocked.reproducibility_status, "BLOCKED")
        self.assertEqual(blocked.recommendation, "CANNOT_ASSESS")
        self.assertTrue(any("MISSING_WEIGHTS" in item for item in blocked.evidence))

        no_evidence_run = RunResult(recipe="case", backend="local", status="ok", metrics={})
        insufficient = evaluate(
            _assessment(
                "INSUFFICIENT_EVIDENCE",
                outcomes=[],
                claims=[],
                audit=[],
                run=no_evidence_run,
            )
        )
        self.assertEqual(insufficient.reproducibility_status, "INSUFFICIENT_EVIDENCE")
        self.assertEqual(insufficient.recommendation, "CANNOT_ASSESS")

    def test_seed_summary_path_records_stability(self):
        seeds = SeedSummary(
            seeds=[1, 2, 3],
            per_seed={1: {"accuracy": 91.31}, 2: {"accuracy": 91.30}, 3: {"accuracy": 91.28}},
            mean={"accuracy": 91.2967},
            std={"accuracy": 0.0153},
            ok=3,
            total=3,
        )
        evaluation = evaluate(_assessment(seed_summary=seeds))
        stability = self._dimension(evaluation, "result_stability")
        self.assertGreaterEqual(stability.score, 4.0)
        self.assertTrue(any("std" in item for item in stability.evidence))
        self.assertIn("no statistical significance claim", evaluation.uncertainty.lower())

    def test_no_seed_path_does_not_claim_significance(self):
        evaluation = evaluate(_assessment(seed_summary=None))
        stability = self._dimension(evaluation, "result_stability")
        self.assertLess(stability.score, 2.0)
        self.assertIn(
            "no standard deviation or multi-seed spread is available",
            evaluation.uncertainty.lower(),
        )
        self.assertIn("cannot claim statistical significance", evaluation.uncertainty.lower())

    def test_reproducibility_and_research_value_are_independent(self):
        good = _assessment()
        failed = copy.deepcopy(good)
        failed.status = "NOT_REPRODUCED"
        failed.status_reason = "the measured value disagrees"
        failed.outcomes = [_outcome("C01", "MISMATCH", measured=80.0, delta=-11.3)]
        failed.run.metrics = {"accuracy": 80.0}

        good_evaluation = evaluate(good)
        failed_evaluation = evaluate(failed)

        self.assertGreater(
            self._dimension(good_evaluation, "reproducibility").score,
            self._dimension(failed_evaluation, "reproducibility").score,
        )
        self.assertEqual(
            self._dimension(good_evaluation, "research_value").score,
            self._dimension(failed_evaluation, "research_value").score,
        )
        self.assertIn("复现成功不等于学术价值高", failed_evaluation.rationale)

    def test_markdown_report_contains_all_sections(self):
        evaluation = evaluate(_assessment())
        markdown = render_evaluation_markdown(evaluation)
        for name in DIMENSION_NAMES:
            self.assertIn(name, markdown)
        for heading in ("Conclusion", "Recommendation", "Uncertainty", "Evidence"):
            self.assertIn(heading, markdown)
        self.assertIn(evaluation.reproducibility_status, markdown)
        self.assertIn(evaluation.recommendation, markdown)
        self.assertTrue(all(0 <= d.score <= MAX_SCORE for d in evaluation.dimensions))


if __name__ == "__main__":
    unittest.main()
