"""Autonomous orchestration: models, persistence, state machine and agent loop."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import helpers  # noqa: F401
from paperrepro.orchestrator import Event, Orchestrator, Task, TaskStatus, TaskStore, Workflow


class TestModels(unittest.TestCase):
    def test_status_members_are_exact(self):
        self.assertEqual(
            [state.name for state in TaskStatus],
            [
                "PENDING",
                "ANALYZING",
                "PLANNING",
                "PREPARING",
                "RUNNING",
                "DIAGNOSING",
                "RETRYING",
                "COMPARING",
                "COMPLETED",
                "PARTIAL",
                "BLOCKED",
                "FAILED",
            ],
        )

    def test_task_roundtrip(self):
        task = Task(
            id="abc123",
            paper="paper.pdf",
            repo="repo",
            out_dir="out",
            status=TaskStatus.RUNNING,
            attempts=1,
            created_at="2026-01-01T00:00:00.000Z",
            updated_at="2026-01-02T00:00:00.000Z",
            metadata={"source": "test"},
        )
        payload = task.to_dict()
        self.assertEqual(payload["status"], "RUNNING")
        self.assertTrue(json.dumps(payload))  # plain JSON, no Enum leakage
        self.assertEqual(Task.from_dict(payload), task)

    def test_event_roundtrip(self):
        event = Event(
            ts="2026-01-01T00:00:00.000Z",
            task_id="abc123",
            state="DIAGNOSING",
            message="runner failed",
            level="warning",
            data={"error_type": "RuntimeError"},
        )
        self.assertEqual(Event.from_dict(event.to_dict()), event)


class TestStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = TaskStore(Path(self.tmp.name))

    def tearDown(self):
        self.tmp.cleanup()

    def test_create_save_load_and_list(self):
        first = self.store.create("p1", "r1", "o1", {"k": "v"})
        second = self.store.create("p2", "r2", "o2")
        self.assertNotEqual(first.id, second.id)
        self.assertEqual(len(first.id), 12)

        task_dir = self.store.root / "tasks" / first.id
        self.assertTrue((task_dir / "task.json").is_file())
        self.assertTrue((task_dir / "events.jsonl").is_file())
        self.assertEqual(self.store.load(first.id), first)
        self.assertEqual([task.id for task in self.store.list()], [first.id, second.id])
        with self.assertRaises(FileNotFoundError):
            self.store.load("missing")

    def test_events_are_appended_in_order(self):
        task = self.store.create("p", "r", "o")
        self.assertEqual([e.state for e in self.store.events(task.id)], ["PENDING"])
        self.store.append_event(task.id, "RUNNING", "runner invoked", attempt=1)
        self.store.append_event(task.id, "DIAGNOSING", "failed", level="warning", error="boom")
        events = self.store.events(task.id)
        self.assertEqual([e.state for e in events], ["PENDING", "RUNNING", "DIAGNOSING"])
        self.assertEqual(events[1].data, {"attempt": 1})
        self.assertEqual(events[2].level, "warning")
        self.assertEqual(events[2].data["error"], "boom")
        self.assertEqual(self.store.events("unknown"), [])

    def test_unsafe_task_ids_are_rejected(self):
        for bad in ("../escape", "a/b", "..", ""):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    self.store.load(bad)
                with self.assertRaises(ValueError):
                    self.store.append_event(bad, "RUNNING", "nope")
                with self.assertRaises(ValueError):
                    self.store.events(bad)
        self.assertFalse((self.store.root.parent / "escape").exists())


class TestWorkflow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = TaskStore(Path(self.tmp.name))
        self.workflow = Workflow()
        self.task = self.store.create("p", "r", "o")

    def tearDown(self):
        self.tmp.cleanup()

    def test_happy_path_and_retry_loop_are_legal(self):
        for target in (
            TaskStatus.ANALYZING,
            TaskStatus.PLANNING,
            TaskStatus.PREPARING,
            TaskStatus.RUNNING,
            TaskStatus.COMPARING,
        ):
            self.task = self.workflow.transition(self.task, target, self.store)
        self.task = self.workflow.transition(self.task, TaskStatus.COMPLETED, self.store)
        self.assertEqual(self.store.load(self.task.id).status, TaskStatus.COMPLETED)

        retry = self.store.create("p2", "r2", "o2")
        for target in (
            TaskStatus.ANALYZING,
            TaskStatus.PLANNING,
            TaskStatus.PREPARING,
            TaskStatus.RUNNING,
            TaskStatus.DIAGNOSING,
        ):
            retry = self.workflow.transition(retry, target, self.store)
        retry = self.workflow.transition(retry, TaskStatus.RETRYING, self.store, attempts=1)
        retry = self.workflow.transition(retry, TaskStatus.RUNNING, self.store)
        self.assertEqual(retry.attempts, 1)
        self.assertEqual(retry.status, TaskStatus.RUNNING)

    def test_illegal_transition_does_not_mutate_or_log(self):
        before = self.task.to_dict()
        events_before = self.store.events(self.task.id)
        with self.assertRaises(ValueError):
            self.workflow.transition(self.task, TaskStatus.COMPLETED, self.store, "illegal")
        self.assertEqual(self.task.to_dict(), before)
        self.assertEqual(self.store.events(self.task.id), events_before)
        self.assertEqual(self.store.load(self.task.id).status, TaskStatus.PENDING)

    def test_transition_records_event_attempts_and_level(self):
        self.task = self.workflow.transition(self.task, TaskStatus.ANALYZING, self.store, "start")
        self.task = self.workflow.transition(
            self.task,
            TaskStatus.PLANNING,
            self.store,
            "plan",
            level="warning",
            attempts=2,
            note="evidence",
        )
        event = self.store.events(self.task.id)[-1]
        self.assertEqual(event.state, "PLANNING")
        self.assertEqual(event.message, "plan")
        self.assertEqual(event.level, "warning")
        self.assertEqual(event.data, {"attempts": 2, "note": "evidence"})
        self.assertEqual(self.store.load(self.task.id).attempts, 2)
        self.assertTrue(self.workflow.is_terminal(self.task) is False)


class TestOrchestrator(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = TaskStore(Path(self.tmp.name))
        self.calls: list[tuple[str, int]] = []

    def tearDown(self):
        self.tmp.cleanup()

    def _runner(self, outcomes):
        queue = list(outcomes)

        def runner(task: Task, attempt: int):
            self.calls.append((task.id, attempt))
            outcome = queue.pop(0) if len(queue) > 1 else queue[0]
            if isinstance(outcome, BaseException):
                raise outcome
            return SimpleNamespace(status=outcome)

        return runner

    def _states(self, task: Task) -> list[str]:
        return [event.state for event in self.store.events(task.id)]

    def test_runner_success_completes(self):
        task = self.store.create("p", "r", "o")
        agent = Orchestrator(self.store, runner=self._runner(["COMPLETED"]))
        finished = agent.run(task.id)
        self.assertEqual(finished.status, TaskStatus.COMPLETED)
        self.assertEqual(finished.attempts, 0)
        self.assertEqual(self.calls, [(task.id, 1)])
        states = self._states(task)
        for expected in (
            "ANALYZING",
            "PLANNING",
            "PREPARING",
            "RUNNING",
            "COMPARING",
            "COMPLETED",
        ):
            self.assertIn(expected, states)
        self.assertEqual(self.store.load(task.id).status, TaskStatus.COMPLETED)

    def test_runner_partial_and_blocked_results(self):
        for label, expected in (("PARTIAL", TaskStatus.PARTIAL), ("BLOCKED", TaskStatus.BLOCKED)):
            with self.subTest(label=label):
                task = self.store.create("p", "r", "o")
                agent = Orchestrator(self.store, runner=self._runner([label]))
                finished = agent.run(task.id)
                self.assertEqual(finished.status, expected)
                self.assertEqual(finished.metadata["runner_status"], label)

    def test_one_failure_then_retry_succeeds(self):
        task = self.store.create("p", "r", "o")
        runner = self._runner([RuntimeError("boom"), "COMPLETED"])
        agent = Orchestrator(self.store, runner=runner, max_retries=1)
        finished = agent.run(task.id)
        self.assertEqual(finished.status, TaskStatus.COMPLETED)
        self.assertEqual(finished.attempts, 1)
        self.assertEqual(self.calls, [(task.id, 1), (task.id, 2)])
        states = self._states(task)
        self.assertEqual(sum(e.message == "runner invoked" for e in self.store.events(task.id)), 2)
        self.assertIn("DIAGNOSING", states)
        self.assertIn("RETRYING", states)
        failure_event = next(e for e in self.store.events(task.id) if e.state == "DIAGNOSING")
        self.assertEqual(failure_event.data["error_type"], "RuntimeError")
        self.assertEqual(failure_event.level, "warning")

    def test_retry_budget_exhausted_fails(self):
        task = self.store.create("p", "r", "o")
        runner = self._runner([RuntimeError("boom")])
        agent = Orchestrator(self.store, runner=runner, max_retries=1)
        finished = agent.run(task.id)
        self.assertEqual(finished.status, TaskStatus.FAILED)
        self.assertEqual(finished.attempts, 1)
        self.assertEqual(len(self.calls), 2)
        states = self._states(task)
        self.assertIn("DIAGNOSING", states)
        self.assertEqual(states.count("RETRYING"), 1)  # exactly one retry was allowed
        self.assertEqual(states[-1], "FAILED")

    def test_pause_records_event_without_state_change(self):
        task = self.store.create("p", "r", "o")
        agent = Orchestrator(self.store, runner=self._runner(["COMPLETED"]))
        paused = agent.pause(task.id)
        self.assertEqual(paused.status, TaskStatus.PENDING)
        self.assertEqual(self.store.load(task.id).status, TaskStatus.PENDING)
        event = self.store.events(task.id)[-1]
        self.assertEqual(event.state, "PAUSED")
        self.assertEqual(event.data["status"], "PENDING")

    def test_resume_continues_from_current_state(self):
        task = self.store.create("p", "r", "o")
        workflow = Workflow()
        task = workflow.transition(task, TaskStatus.ANALYZING, self.store)
        task = workflow.transition(task, TaskStatus.PLANNING, self.store)
        agent = Orchestrator(self.store, runner=self._runner(["COMPLETED"]))
        agent.pause(task.id)
        finished = agent.resume(task.id)
        self.assertEqual(finished.status, TaskStatus.COMPLETED)
        self.assertEqual(self.calls, [(task.id, 1)])
        states = self._states(task)
        self.assertIn("RESUMED", states)
        self.assertNotIn("ANALYZING", states[states.index("RESUMED") :])
        self.assertNotIn("PENDING", states[states.index("RESUMED") :])

    def test_resume_from_comparing_uses_recorded_result_status(self):
        task = self.store.create("p", "r", "o")
        workflow = Workflow()
        for target in (
            TaskStatus.ANALYZING,
            TaskStatus.PLANNING,
            TaskStatus.PREPARING,
            TaskStatus.RUNNING,
        ):
            task = workflow.transition(task, target, self.store)
        task.metadata["runner_status"] = "BLOCKED"
        task = workflow.transition(task, TaskStatus.COMPARING, self.store)
        agent = Orchestrator(self.store, runner=self._runner(["COMPLETED"]))
        finished = agent.resume(task.id)
        self.assertEqual(finished.status, TaskStatus.BLOCKED)
        self.assertEqual(self.calls, [])

    def test_missing_runner_fails_without_staying_running(self):
        task = self.store.create("p", "r", "o")
        agent = Orchestrator(self.store)
        finished = agent.run(task.id)
        self.assertEqual(finished.status, TaskStatus.FAILED)
        self.assertEqual(self.store.load(task.id).status, TaskStatus.FAILED)
        self.assertIn("DIAGNOSING", self._states(task))


if __name__ == "__main__":
    unittest.main()
