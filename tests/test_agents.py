"""Role agents, their registry and their orchestration integration."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from paperrepro.agents import (
    AgentContext,
    AgentRegistry,
    AgentResult,
    BaseAgent,
    CodeAnalysisAgent,
    ConsistencyAuditAgent,
    EnvironmentAgent,
    ExecutionAgent,
    ExperimentPlannerAgent,
    OrchestratorAgent,
    PaperAnalysisAgent,
    ResearchEvaluationAgent,
    ResultAnalysisAgent,
    default_registry,
)
from paperrepro.audit import ParamCheck
from paperrepro.execute.compare import ClaimOutcome
from paperrepro.execute.recipe import Recipe
from paperrepro.models import Claim, Evidence, PaperDoc, RepoScan
from paperrepro.orchestrator import Orchestrator, TaskStatus, TaskStore

EXPECTED_ROLES = {
    "orchestrator",
    "paper_analysis",
    "code_analysis",
    "consistency_audit",
    "experiment_planner",
    "environment",
    "execution",
    "result_analysis",
    "research_evaluation",
}


def _claim(**kwargs):
    values = {
        "id": "C01",
        "metric": "accuracy",
        "raw_metric": "Top-1 accuracy",
        "value": "91.2",
        "dataset": "ImageNet",
        "level": "E1",
    }
    values.update(kwargs)
    return Claim(**values)


class TestRoleAgents(unittest.TestCase):
    def test_paper_analysis_summarises_claims_with_paper_locations(self):
        claim = _claim(
            evidence=[
                Evidence(kind="paper", ref="Table 2 / row 'ours' / column 'Top-1'", text="91.2")
            ]
        )
        doc = PaperDoc(
            path="paper.md",
            format="markdown",
            title="TinyNet",
            sections={"Results": "Top-1 accuracy 91.2 on ImageNet."},
            text="TinyNet achieves Top-1 accuracy 91.2 on ImageNet.",
        )
        result = PaperAnalysisAgent().run(
            AgentContext(paper="paper.md", repo="repo", doc=doc, claims=[claim])
        )
        self.assertEqual(result.role, "paper_analysis")
        self.assertEqual(result.status, "OK")
        self.assertEqual(result.data["datasets"], ["ImageNet"])
        self.assertIn("accuracy", result.data["metrics"])
        self.assertTrue(any("Table 2" in item for item in result.evidence))
        self.assertTrue(any("Results" in item for item in result.evidence))

    def test_code_analysis_reports_entry_dependency_and_config_evidence(self):
        scan = RepoScan(
            root="repo",
            entry_points=["train.py:12"],
            config_files=["configs/base.yaml"],
            manifests={"requirements.txt": "torch==2.0\n# dev only\n"},
            warnings=["No seed reference found."],
        )
        result = CodeAnalysisAgent().run(
            AgentContext(paper="paper.md", repo="repo", scan=scan)
        )
        self.assertEqual(result.role, "code_analysis")
        self.assertEqual(result.status, "OK")
        self.assertIn("code: train.py:12", result.evidence)
        self.assertIn("config: configs/base.yaml", result.evidence)
        self.assertIn("requirements.txt: torch==2.0", result.data["dependencies"])
        self.assertTrue(any("No seed" in item for item in result.findings))

    def test_consistency_audit_flags_mismatch(self):
        rows = [
            ParamCheck("learning_rate", "0.1", "0.2", "MISMATCH", "Section 3", "config.py:12"),
            ParamCheck("batch_size", "32", "32", "MATCH", "Section 3", "config.py:13"),
        ]
        result = ConsistencyAuditAgent().run(
            AgentContext(paper="p", repo="r", prior={"audit": rows})
        )
        self.assertEqual(result.role, "consistency_audit")
        self.assertEqual(result.status, "MISMATCH")
        self.assertEqual(result.data["counts"], {"MATCH": 1, "MISMATCH": 1})
        self.assertTrue(any("learning_rate MISMATCH" in item for item in result.findings))
        self.assertIn("code: config.py:12", result.evidence)

        dynamic = AgentContext(paper="p", repo="r")
        dynamic.audit = rows
        self.assertEqual(ConsistencyAuditAgent().run(dynamic).status, "MISMATCH")

    def test_experiment_planner_never_invents_a_command(self):
        missing = ExperimentPlannerAgent().run(
            AgentContext(
                paper="p",
                repo="r",
                recipe=Recipe(name="draft", eval_cmd="", source="inferred"),
            )
        )
        self.assertEqual(missing.role, "experiment_planner")
        self.assertEqual(missing.status, "NEEDS_INPUT")
        self.assertIn("manual confirmation required", missing.summary)
        self.assertEqual(missing.data["eval_cmd"], "")

        ready = ExperimentPlannerAgent().run(
            AgentContext(
                paper="p",
                repo="r",
                recipe=Recipe(name="reviewed", eval_cmd="{python} evaluate.py", source="curated"),
            )
        )
        self.assertEqual(ready.status, "OK")
        self.assertEqual(ready.data["eval_cmd"], "{python} evaluate.py")
        self.assertFalse(ready.data["manual_confirmation"])

    def test_environment_recommends_without_changing_code(self):
        run = {
            "status": "error",
            "failure": "MISSING_WEIGHTS",
            "failure_detail": "checkpoint.pt not found",
            "metrics": {},
        }
        result = EnvironmentAgent().run(
            AgentContext(paper="p", repo="r", run=run, prior={"runner_status": "FAILED"})
        )
        self.assertEqual(result.role, "environment")
        self.assertEqual(result.status, "BLOCKED")
        self.assertFalse(result.data["code_changes"])
        self.assertTrue(any("external dependency" in item for item in result.findings))

    def test_execution_summarises_status_failure_and_metrics(self):
        run = SimpleNamespace(
            status="ok",
            failure="",
            failure_detail="",
            metrics={"accuracy": 0.912},
            recipe="reviewed",
            backend="local",
        )
        result = ExecutionAgent().run(AgentContext(paper="p", repo="r", run=run))
        self.assertEqual(result.role, "execution")
        self.assertEqual(result.status, "OK")
        self.assertEqual(result.data["metrics"], {"accuracy": 0.912})
        self.assertIn("1 metric", result.summary)
        self.assertTrue(any("accuracy=0.912" in item for item in result.evidence))

    def test_result_analysis_counts_matches_and_differences(self):
        outcomes = [
            ClaimOutcome("C01", "accuracy", "Top-1", "91.2", 91.2, 0.0, "MATCH"),
            ClaimOutcome("C02", "f1", "F1", "80.0", 70.0, -10.0, "MISMATCH"),
        ]
        result = ResultAnalysisAgent().run(
            AgentContext(paper="p", repo="r", outcomes=outcomes)
        )
        self.assertEqual(result.role, "result_analysis")
        self.assertEqual(result.status, "MISMATCH")
        self.assertEqual(result.data["counts"], {"MATCH": 1, "MISMATCH": 1})
        self.assertTrue(any("C02: MISMATCH" in item for item in result.findings))

    def test_research_evaluation_is_conservative_without_assessment(self):
        missing = ResearchEvaluationAgent().run(AgentContext(paper="p", repo="r"))
        self.assertEqual(missing.role, "research_evaluation")
        self.assertEqual(missing.status, "NOT_ASSESSED")
        self.assertEqual(missing.data["recommendation"], "CANNOT_ASSESS")

        claim = _claim()
        outcome = ClaimOutcome("C01", "accuracy", "Top-1", "91.2", 91.2, 0.0, "MATCH")
        assessment = SimpleNamespace(
            status="REPRODUCED",
            status_reason="all compared claims match",
            claims=[claim],
            outcomes=[outcome],
            findings=[],
            audit=[],
            seed_summary=None,
        )
        result = ResearchEvaluationAgent().run(
            AgentContext(paper="p", repo="r", prior={"assessment": assessment})
        )
        self.assertEqual(result.status, "OK")
        self.assertEqual(result.data["evaluation"]["reproducibility_status"], "REPRODUCED")
        self.assertTrue(result.data["evaluation"]["dimensions"])

    def test_orchestrator_agent_advises_without_overriding_runner(self):
        results = {
            "paper_analysis": AgentResult("paper_analysis", "OK", "claims=1", [], [], {}),
            "execution": AgentResult("execution", "OK", "run ok", [], [], {}),
        }
        blocked = OrchestratorAgent().run(
            AgentContext(
                paper="p",
                repo="r",
                prior={"runner_status": "BLOCKED", "agent_results": results},
            )
        )
        self.assertEqual(blocked.role, "orchestrator")
        self.assertEqual(blocked.status, "BLOCKED")
        self.assertEqual(blocked.data["next_step"], "BLOCKED")
        self.assertEqual(blocked.data["runner_status"], "BLOCKED")

        pending = OrchestratorAgent().run(
            AgentContext(paper="p", repo="r", prior={"agent_results": results})
        )
        self.assertEqual(pending.status, "CONTINUE")

        stopped = OrchestratorAgent().run(
            AgentContext(
                paper="p",
                repo="r",
                prior={"runner_status": "COMPLETED", "agent_results": results},
            )
        )
        self.assertEqual(stopped.status, "STOP")


class TestAgentRegistry(unittest.TestCase):
    def test_default_registry_registers_nine_roles(self):
        registry = AgentRegistry()
        self.assertEqual(set(registry.roles()), EXPECTED_ROLES)
        self.assertIs(default_registry().get("paper_analysis").__class__, PaperAnalysisAgent)

        results = registry.run_all(AgentContext(paper="p", repo="r"))
        self.assertEqual(set(results), EXPECTED_ROLES)
        for role, result in results.items():
            self.assertEqual(result.role, role)
            self.assertIsInstance(result, AgentResult)

    def test_register_can_replace_a_role_and_get_rejects_unknown_roles(self):
        class StubAgent(BaseAgent):
            role = "custom"

            def run(self, context: AgentContext) -> AgentResult:
                return self.result("OK", "custom ran")

        registry = AgentRegistry()
        self.assertIsInstance(registry.register(StubAgent()), StubAgent)
        self.assertEqual(registry.run_role("custom", AgentContext("p", "r")).summary, "custom ran")
        with self.assertRaises(KeyError):
            registry.get("missing")


class _ExplodingAgent(BaseAgent):
    role = "paper_analysis"

    def run(self, context: AgentContext) -> AgentResult:
        raise RuntimeError("bad evidence")


class TestOrchestratorAgentIntegration(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = TaskStore(Path(self.tmp.name))

    def tearDown(self):
        self.tmp.cleanup()

    def test_agent_events_and_metadata_are_recorded(self):
        calls = []

        def runner(task, attempt):
            calls.append((task.id, attempt))
            return SimpleNamespace(status="COMPLETED")

        task = self.store.create("paper.md", "repo", "out")
        orchestrator = Orchestrator(self.store, runner=runner)
        finished = orchestrator.run(task.id)

        self.assertEqual(finished.status, TaskStatus.COMPLETED)
        self.assertEqual(calls, [(task.id, 1)])
        events = self.store.events(task.id)
        agent_events = [event for event in events if event.state == "AGENT"]
        roles = {event.data["role"] for event in agent_events}
        self.assertTrue(
            {
                "paper_analysis",
                "code_analysis",
                "consistency_audit",
                "experiment_planner",
                "environment",
                "execution",
                "result_analysis",
                "research_evaluation",
                "orchestrator",
            }.issubset(roles)
        )
        for event in agent_events:
            payload = event.data["result"]
            self.assertEqual(payload["role"], event.data["role"])
            self.assertIn("status", payload)
            self.assertIn("summary", payload)
        summary = next(event for event in agent_events if event.data["role"] == "orchestrator")
        self.assertEqual(summary.data["result"]["status"], "STOP")
        self.assertIn("paper_analysis", finished.metadata["agents"])
        self.assertEqual(events[-1].state, "COMPLETED")

    def test_agent_failure_only_records_warning(self):
        registry = AgentRegistry()
        registry.register(_ExplodingAgent())
        calls = []

        def runner(task, attempt):
            calls.append(attempt)
            return SimpleNamespace(status="COMPLETED")

        task = self.store.create("paper.md", "repo", "out")
        orchestrator = Orchestrator(self.store, runner=runner, agents=registry)
        finished = orchestrator.run(task.id)

        self.assertEqual(finished.status, TaskStatus.COMPLETED)
        self.assertEqual(calls, [1])
        warning = next(
            event
            for event in self.store.events(task.id)
            if event.state == "AGENT" and event.data.get("role") == "paper_analysis"
        )
        self.assertEqual(warning.level, "warning")
        self.assertEqual(warning.data["result"]["status"], "WARNING")
        self.assertIn("RuntimeError", warning.data["result"]["summary"])


if __name__ == "__main__":
    unittest.main()
