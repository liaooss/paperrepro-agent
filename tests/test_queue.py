"""Durable background task queue shared by MCP and the web view."""

import sys
import tempfile
import unittest
from pathlib import Path

import helpers  # noqa: F401
from paperrepro.execute.queue import TaskQueue


class TestTaskQueue(unittest.TestCase):
    def test_job_runs_and_streams_logs(self):
        with tempfile.TemporaryDirectory() as tmp:
            queue = TaskQueue(Path(tmp) / "queue")
            job = queue.submit(
                [sys.executable, "-c", "print('hello'); print('accuracy: 0.9')"],
                kind="test",
            )
            queue.start()
            try:
                final = queue.wait(job.id, timeout=20)
                self.assertEqual(final.state, "succeeded", final.error)
                self.assertEqual(final.returncode, 0)
                self.assertIn("hello", queue.logs(job.id))
                states = [event["state"] for event in queue.events(job.id)]
                self.assertIn("queued", states)
                self.assertIn("running", states)
                self.assertIn("succeeded", states)
            finally:
                queue.stop()

    def test_job_survives_a_new_queue_instance(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "queue"
            first = TaskQueue(root)
            job = first.submit([sys.executable, "-c", "print(1)"], kind="test")
            second = TaskQueue(root)
            self.assertEqual(second.get(job.id).argv, job.argv)
            self.assertEqual(len(second.list()), 1)

    def test_queued_job_can_be_cancelled(self):
        with tempfile.TemporaryDirectory() as tmp:
            queue = TaskQueue(Path(tmp) / "queue")
            job = queue.submit([sys.executable, "-c", "print(1)"], kind="test")
            cancelled = queue.cancel(job.id)
            self.assertEqual(cancelled.state, "cancelled")
            self.assertEqual(queue.get(job.id).state, "cancelled")

    def test_submit_run_passes_reuse_host_env(self):
        with tempfile.TemporaryDirectory() as tmp:
            paper = Path(tmp) / "paper.md"
            paper.write_text("# paper\n", encoding="utf-8")
            repo = Path(tmp) / "repo"
            repo.mkdir()
            queue = TaskQueue(Path(tmp) / "queue")
            job = queue.submit_run(str(paper), str(repo), reuse_host_env=True)
            self.assertIn("--reuse-host-env", job.argv)
            self.assertTrue(job.metadata["reuse_host_env"])

    def test_submit_run_rejects_host_env_with_docker(self):
        with tempfile.TemporaryDirectory() as tmp:
            paper = Path(tmp) / "paper.md"
            paper.write_text("# paper\n", encoding="utf-8")
            repo = Path(tmp) / "repo"
            repo.mkdir()
            queue = TaskQueue(Path(tmp) / "queue")
            with self.assertRaises(ValueError):
                queue.submit_run(str(paper), str(repo), backend="docker", reuse_host_env=True)

    def test_submit_run_validates_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            queue = TaskQueue(Path(tmp) / "queue")
            with self.assertRaises(ValueError):
                queue.submit_run("paper.md", str(tmp), str(Path(tmp) / "missing.json"))


if __name__ == "__main__":
    unittest.main()
