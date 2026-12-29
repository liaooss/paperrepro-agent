"""Backend selection, and what happens when the requested isolation is unavailable.

The Docker *success* path cannot be exercised on a machine without a running
engine, but the *failure* path can - and it is the one a user hits first, so it
must produce an actionable message rather than a traceback.
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import helpers  # noqa: F401  (puts src/ on sys.path, registers temp cleanup)
from paperrepro.execute.backends import (
    BackendError,
    DockerBackend,
    LocalBackend,
    get_backend,
    substitute,
)
from paperrepro.execute.recipe import Recipe
from paperrepro.execute.runner import execute_recipe


def _recipe():
    return Recipe.from_dict({"name": "t", "eval_cmd": "true", "timeout_minutes": 5})


class TestSelection(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.work = Path(self.tmp.name)
        self.artifacts = self.work / "artifacts"

    def test_local_backend(self):
        backend = get_backend("local", self.work, _recipe(), self.artifacts)
        self.assertIsInstance(backend, LocalBackend)

    def test_unknown_backend(self):
        with self.assertRaises(BackendError):
            get_backend("kubernetes", self.work, _recipe(), self.artifacts)

    def test_missing_docker_cli_is_actionable(self):
        backend = get_backend("docker", self.work, _recipe(), self.artifacts)
        with mock.patch("shutil.which", return_value=None):
            with self.assertRaises(BackendError) as ctx:
                backend.prepare()
        message = str(ctx.exception)
        self.assertIn("Docker Desktop", message)
        self.assertIn("--backend local", message)

    def test_stopped_docker_daemon_is_actionable(self):
        backend = DockerBackend(self.work, _recipe(), self.artifacts)
        failed = mock.Mock(ok=False, tail=lambda _n=0: "Cannot connect to the Docker daemon")
        with mock.patch("shutil.which", return_value="docker"), mock.patch.object(
            backend, "_spawn", return_value=failed
        ):
            with self.assertRaises(BackendError) as ctx:
                backend.prepare()
        self.assertIn("daemon is not reachable", str(ctx.exception))

    def test_docker_env_values_are_shell_quoted(self):
        backend = DockerBackend(self.work, _recipe(), self.artifacts)
        ok = mock.Mock(ok=True, exit_code=0, duration_s=0.0, timed_out=False,
                        stdout="", stderr="")
        with mock.patch("shutil.which", return_value="docker"), mock.patch.object(
            backend, "_spawn", return_value=ok
        ) as spawn:
            backend.run("python -c 'print(1)'", 60, "env", env={"PYTHONPATH": "E:/my path/site-packages"})
        cmd = spawn.call_args.args[0]
        self.assertIsInstance(cmd, list)
        self.assertIn("PYTHONPATH=E:/my path/site-packages", cmd)
        self.assertIn("bash", cmd)
        self.assertIn("-lc", cmd)

    def test_image_name_is_deterministic(self):
        first = DockerBackend(self.work, _recipe(), self.artifacts).image
        second = DockerBackend(self.work, _recipe(), self.artifacts).image
        self.assertEqual(first, second)
        self.assertRegex(first, r"^paperrepro-[0-9a-f]{8}$")

    def test_registry_failure_is_recognised(self):
        from paperrepro.execute.backends import _is_registry_failure

        self.assertTrue(_is_registry_failure("failed to fetch oauth token: dial tcp ..."))
        self.assertTrue(_is_registry_failure("failed to solve: python:3.14-slim"))
        self.assertFalse(_is_registry_failure("ERROR: could not find setup.py"))


class TestLocalVenvEnsurepipQuirk(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.work = Path(self.tmp.name)
        self.artifacts = self.work / "artifacts"

    def _backend(self):
        return LocalBackend(self.work, _recipe(), self.artifacts)

    def _failed_result(self):
        return mock.Mock(ok=False, tail=lambda _n=0: "ensurepip WinError 5")

    def test_nonzero_venv_with_usable_pip_is_accepted(self):
        backend = self._backend()
        venv_dir = self.work / ".paperrepro-venv"
        interpreter = Path(backend._venv_python(venv_dir))

        def fake_spawn(cmd, cwd, timeout_s, env):
            if "-m pip --version" in cmd or "p.write_text('ok')" in cmd:
                return mock.Mock(ok=True)
            # Simulate the venv command leaving a usable interpreter behind.
            interpreter.parent.mkdir(parents=True, exist_ok=True)
            interpreter.touch()
            return self._failed_result()

        with mock.patch.object(backend, "_spawn", side_effect=fake_spawn), mock.patch.object(
            backend, "_record"
        ):
            backend.prepare()
        self.assertTrue(backend.prepared)
        self.assertEqual(backend.python_exe(), str(interpreter))

    def test_nonzero_venv_without_pip_still_fails(self):
        backend = self._backend()

        def fake_spawn(cmd, cwd, timeout_s, env):
            if "-m pip --version" in cmd:
                return mock.Mock(ok=False)
            return self._failed_result()

        with mock.patch("shutil.which", return_value=None), mock.patch.object(
            backend, "_spawn", side_effect=fake_spawn
        ), mock.patch.object(backend, "_record"):
            with self.assertRaises(BackendError) as ctx:
                backend.prepare()
        self.assertIn("could not create a virtualenv", str(ctx.exception))

    def test_venv_lives_next_to_artifacts_not_in_repository(self):
        out = self.work / "run"
        artifacts = out / "artifacts"
        backend = LocalBackend(self.work, _recipe(), artifacts)
        expected = Path(backend._venv_python(out / ".paperrepro-venv"))

        def fake_spawn(cmd, cwd, timeout_s, env):
            expected.parent.mkdir(parents=True, exist_ok=True)
            expected.touch()
            return mock.Mock(ok=True)

        with mock.patch.object(backend, "_spawn", side_effect=fake_spawn), mock.patch.object(
            backend, "_record"
        ):
            backend.prepare()
        self.assertEqual(backend.python_exe(), str(expected))
        self.assertFalse((self.work / ".paperrepro-venv").exists())

    def test_blocked_venv_interpreter_falls_back_to_host_python(self):
        backend = self._backend()
        venv_dir = self.work / ".paperrepro-venv"
        interpreter = Path(backend._venv_python(venv_dir))

        def fake_spawn(cmd, cwd, timeout_s, env):
            if "p.write_text('ok')" in cmd:
                return mock.Mock(ok=False)
            interpreter.parent.mkdir(parents=True, exist_ok=True)
            interpreter.touch()
            return mock.Mock(ok=True)

        with mock.patch.object(backend, "_spawn", side_effect=fake_spawn), mock.patch.object(
            backend, "_record"
        ):
            backend.prepare()
        self.assertEqual(backend.python_exe(), sys.executable)
        self.assertEqual(
            backend._process_env()["PYTHONPATH"],
            str(backend._venv_site_packages(venv_dir)),
        )

    def test_child_processes_get_run_local_temp_directory(self):
        backend = self._backend()
        tmp = self.work / ".paperrepro-tmp"
        env = backend._base_env()
        for key in ("TMPDIR", "TEMP", "TMP"):
            self.assertEqual(env[key], str(tmp))
        self.assertTrue(tmp.is_dir())

    def test_recipe_pythonpath_is_merged_with_venv_fallback(self):
        backend = self._backend()
        venv_site = str(self.work / "venv-site")
        backend._pythonpath = venv_site
        ok = mock.Mock(ok=True, exit_code=0, duration_s=0.0, timed_out=False,
                        stdout="", stderr="")
        with mock.patch.object(backend, "_spawn", return_value=ok) as spawn:
            backend.run("python -c 'print(1)'", 60, "env", env={"PYTHONPATH": "host-site"})
        child_env = spawn.call_args.args[3]
        self.assertEqual(
            child_env["PYTHONPATH"], os.pathsep.join(["host-site", venv_site])
        )

    def test_caches_live_in_run_directory_not_repository(self):
        out = self.work / "nested-run"
        backend = LocalBackend(self.work / "repo", _recipe(), out / "artifacts")
        env = backend._base_env()
        self.assertEqual(env["MPLCONFIGDIR"], str(out / ".mpl-cache"))
        self.assertEqual(env["HF_HOME"], str(out / ".hf-cache"))
        self.assertEqual(env["TORCH_HOME"], str(out / ".torch-cache"))
        self.assertEqual(Path(env["UV_CACHE_DIR"]), out.parent / ".uv-cache")
        self.assertTrue(Path(env["UV_CACHE_DIR"]).is_dir())
        self.assertEqual(env["UV_LINK_MODE"], "copy")


class TestUvFallback(unittest.TestCase):
    def test_pip_install_uses_uv_when_available(self):
        cmd = substitute('{pip} install -r requirements.txt', r"C:\venv\python.exe", uv="uv")
        self.assertEqual(
            cmd,
            '"uv" pip install --python "C:\\venv\\python.exe" -r requirements.txt',
        )

    def test_pip_install_falls_back_to_audited_python(self):
        cmd = substitute("{pip} install numpy", r"C:\venv\python.exe")
        self.assertEqual(cmd, '"C:\\venv\\python.exe" -m pip install numpy')


class TestRunnerReportsBackendFailure(unittest.TestCase):
    def test_docker_unavailable_becomes_a_clean_status(self):
        # CI runners ship a docker CLI, so the absence has to be simulated.
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            with mock.patch("shutil.which", return_value=None):
                run = execute_recipe(_recipe(), work, work / "out", backend_name="docker")
        self.assertEqual(run.status, "error")
        self.assertEqual(run.failure, "BACKEND_UNAVAILABLE")
        self.assertIn("docker", run.failure_detail.lower())


if __name__ == "__main__":
    unittest.main()
