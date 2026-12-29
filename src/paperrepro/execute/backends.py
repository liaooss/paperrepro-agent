"""Execution backends: where the release's commands actually run.

Isolation matters because research code is written for one machine and one
moment. A recipe that installs into the analyst's global environment can break
their machine, and can never be audited afterwards. Every backend therefore
builds a disposable environment and records every command it runs.
"""

from __future__ import annotations

import hashlib
import os
import shlex
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .recipe import Recipe

__all__ = [
    "Backend",
    "BackendError",
    "CommandResult",
    "LocalBackend",
    "CondaBackend",
    "DockerBackend",
    "get_backend",
    "substitute",
]


class BackendError(RuntimeError):
    """Raised when the requested isolation cannot be provided."""


@dataclass
class CommandResult:
    cmd: str
    exit_code: int
    duration_s: float
    stdout: str = ""
    stderr: str = ""
    log_path: str = ""
    timed_out: bool = False

    @property
    def ok(self) -> bool:
        return self.exit_code == 0 and not self.timed_out

    def tail(self, limit: int = 2000) -> str:
        text = (self.stdout or "") + ("\n" + self.stderr if self.stderr else "")
        return text[-limit:]

    def to_dict(self) -> dict[str, Any]:
        return {
            "cmd": self.cmd,
            "exit_code": self.exit_code,
            "duration_s": round(self.duration_s, 2),
            "timed_out": self.timed_out,
            "log_path": self.log_path,
        }


def substitute(cmd: str, python_exe: str, uv: str = "") -> str:
    """Expand ``{python}`` and ``{pip}`` with the audited interpreter.

    When ``uv`` is available, installs go through ``uv pip`` pointed at the
    audited interpreter. Some sandboxes deny the ``O_EXCL`` file creation that
    Python's ``tempfile`` uses, which breaks ``python -m pip`` before dependency
    resolution starts; uv uses its own installer and is unaffected.
    """
    if uv and cmd.startswith("{pip} install"):
        return f'"{uv}" pip install --python "{python_exe}"' + cmd[len("{pip} install") :]
    quoted = f'"{python_exe}"'
    return cmd.replace("{python}", quoted).replace("{pip}", f"{quoted} -m pip")


class Backend:
    name = "base"
    isolation = "none"

    def __init__(self, workdir: Path, recipe: Recipe, artifacts: Path) -> None:
        self.workdir = Path(workdir)
        self.recipe = recipe
        self.artifacts = Path(artifacts)
        self._python = sys.executable
        self.prepared = False
        self._use_uv = False
        self._pythonpath = ""

    # -- interface -------------------------------------------------------- #
    def prepare(self) -> list[CommandResult]:
        raise NotImplementedError

    def python_exe(self) -> str:
        return self._python

    def run(self, cmd: str, timeout_s: int, log_name: str, env: dict[str, str] | None = None) -> CommandResult:
        raise NotImplementedError

    def close(self) -> None:
        return None

    # -- helpers ---------------------------------------------------------- #
    @staticmethod
    def _clean_env() -> dict[str, str]:
        """Environment for child Python processes, free of host PYTHON* leakage.

        An injected ``PYTHONPATH`` (editors, sandbox shims) makes a venv's
        interpreter import the host's stdlib instead of its own, which breaks
        pip with misleading temp-directory errors. Strip those variables for
        every process the tool spawns.
        """
        env = os.environ.copy()
        for key in ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "PYTHONUSERBASE"):
            env.pop(key, None)
        return env

    def _base_env(self) -> dict[str, str]:
        """Caches and temporary files live inside the run directory.

        Two reasons: the analyst's home is often read-only to the sandbox, and a
        shared cache makes "it worked yesterday" impossible to audit. Sandboxes
        also commonly deny writes to the system temp directory, which makes pip
        fail before it can report a real dependency problem.
        """
        run_dir = self.artifacts.parent
        tmp = run_dir / ".paperrepro-tmp"
        tmp.mkdir(parents=True, exist_ok=True)
        # Share the uv download cache across sibling runs; otherwise every
        # reproduction re-downloads large wheels after a flaky network hiccup.
        # `parents[2]` could land above the workspace for a shallow output
        # root, where the sandbox denies writes; one level up is still shared
        # but stays inside the user-selected output area.
        cache_root = self.artifacts.parents[1] if len(self.artifacts.parents) > 1 else run_dir
        uv_cache = cache_root / ".uv-cache"
        uv_cache.mkdir(parents=True, exist_ok=True)
        return {
            "PYTHONUNBUFFERED": "1",
            "PYTHONIOENCODING": "utf-8",
            "HF_HUB_DISABLE_TELEMETRY": "1",
            "UV_CACHE_DIR": str(uv_cache),
            "UV_LINK_MODE": "copy",
            "HF_HOME": str(run_dir / ".hf-cache"),
            "HF_HUB_CACHE": str(run_dir / ".hf-cache" / "hub"),
            "TORCH_HOME": str(run_dir / ".torch-cache"),
            "MPLCONFIGDIR": str(run_dir / ".mpl-cache"),
            "TRANSFORMERS_CACHE": str(run_dir / ".hf-cache" / "hub"),
            "TMPDIR": str(tmp),
            "TEMP": str(tmp),
            "TMP": str(tmp),
        }

    def _process_env(self) -> dict[str, str]:
        """Environment used for every child process the backend spawns."""
        env = self._clean_env()
        env.update(self._base_env())
        if self._pythonpath:
            env["PYTHONPATH"] = self._pythonpath
        return env

    def _record(self, result: CommandResult, log_name: str) -> CommandResult:
        self.artifacts.mkdir(parents=True, exist_ok=True)
        path = self.artifacts / f"{log_name}.log"
        body = [
            f"$ {result.cmd}",
            f"exit={result.exit_code} duration={result.duration_s:.1f}s timed_out={result.timed_out}",
            "",
            result.stdout or "",
            ("[stderr]\n" + result.stderr) if result.stderr else "",
        ]
        path.write_text("\n".join(body), encoding="utf-8")
        result.log_path = str(path)
        return result

    @staticmethod
    def _spawn(
        cmd: str | list[str], cwd: Path, timeout_s: int, env: dict[str, str] | None
    ) -> CommandResult:
        started = time.time()
        use_shell = isinstance(cmd, str)
        display_cmd = cmd if isinstance(cmd, str) else " ".join(shlex.quote(str(a)) for a in cmd)
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(cwd),
                shell=use_shell,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=max(1, timeout_s),
                env=env,
            )
            return CommandResult(
                cmd=display_cmd,
                exit_code=proc.returncode,
                duration_s=time.time() - started,
                stdout=proc.stdout or "",
                stderr=proc.stderr or "",
            )
        except subprocess.TimeoutExpired as exc:
            out = exc.stdout or ""
            err = exc.stderr or ""
            if isinstance(out, bytes):
                out = out.decode("utf-8", "replace")
            if isinstance(err, bytes):
                err = err.decode("utf-8", "replace")
            return CommandResult(
                cmd=display_cmd,
                exit_code=124,
                duration_s=time.time() - started,
                stdout=out,
                stderr=err,
                timed_out=True,
            )


class LocalBackend(Backend):
    """A virtualenv under the run directory. No containers, no network tricks."""

    name = "local"
    isolation = "venv"

    def prepare(self) -> list[CommandResult]:
        # Keep the environment beside this run's artifacts, not inside the
        # paper's repository. A stale venv in the checkout (often built by a
        # different Python) would otherwise be reused silently.
        venv_dir = self.artifacts.parent / ".paperrepro-venv"
        if not venv_dir.exists():
            # A venv interpreter may be denied the sandbox's O_EXCL file
            # creation, which breaks ensurepip inside that venv. When uv is
            # available, create the interpreter without pip and let uv install
            # into it from the outside. Otherwise keep the standard path.
            uv = shutil.which("uv")
            self._use_uv = bool(uv)
            create_cmd = (
                f'"{sys.executable}" -m venv --without-pip "{venv_dir}"'
                if uv
                else f'"{sys.executable}" -m venv "{venv_dir}"'
            )
            result = self._spawn(
                create_cmd,
                self.workdir,
                600,
                self._process_env(),
            )
            self._record(result, "00-create-venv")
            if not result.ok:
                # Some sandboxed hosts make ensurepip's temp-directory cleanup
                # fail with WinError 5 after pip is already installed in the
                # venv. A venv whose interpreter can still run pip is usable;
                # with uv, a usable interpreter alone is enough.
                probe_python = self._venv_python(venv_dir)
                if not Path(probe_python).exists():
                    raise BackendError(f"could not create a virtualenv: {result.tail(400)}")
                if not self._use_uv:
                    pip_probe = self._spawn(
                        f'"{probe_python}" -m pip --version', self.workdir, 60, self._process_env()
                    )
                    if not pip_probe.ok:
                        raise BackendError(f"could not create a virtualenv: {result.tail(400)}")
                note = (
                    "[paperrepro] virtualenv creation exited non-zero but the "
                    "interpreter is usable; continuing.\n"
                )
                log = self.artifacts / "00-create-venv.log"
                if log.exists():
                    log.write_text(note + log.read_text(encoding="utf-8"), encoding="utf-8")
        venv_python = self._venv_python(venv_dir)
        if not Path(venv_python).exists():
            raise BackendError(f"virtualenv has no interpreter at {venv_python}")
        # When reusing an existing venv created with --without-pip, remember
        # to install via uv on subsequent runs (e.g. repair attempts).
        if not self._use_uv and shutil.which("uv"):
            pip_probe = self._spawn(
                f'"{venv_python}" -m pip --version', self.workdir, 30, self._process_env()
            )
            if not pip_probe.ok:
                self._use_uv = True
        # Some machines let a venv be created but block that copied python.exe
        # from writing into the paper's checkout. Keep the isolated packages,
        # but execute with the host interpreter that owns the same stdlib.
        probe = self.workdir / ".paperrepro-write-probe"
        script = (
            "from pathlib import Path; "
            f"p = Path({probe.as_posix()!r}); "
            "p.unlink(missing_ok=True); p.write_text('ok'); p.unlink()"
        )
        write_probe = self._spawn(
            f'"{venv_python}" -c "{script}"', self.workdir, 60, self._process_env()
        )
        if write_probe.ok:
            self._python = venv_python
        else:
            self._python = sys.executable
            self._pythonpath = str(self._venv_site_packages(venv_dir))
        self.prepared = True
        return []

    @staticmethod
    def _venv_python(venv_dir: Path) -> str:
        if os.name == "nt":
            return str(venv_dir / "Scripts" / "python.exe")
        return str(venv_dir / "bin" / "python")

    @staticmethod
    def _venv_site_packages(venv_dir: Path) -> str:
        if os.name == "nt":
            return str(venv_dir / "Lib" / "site-packages")
        candidates = sorted((venv_dir / "lib").glob("python*/site-packages"))
        return str(candidates[0]) if candidates else str(venv_dir / "lib" / "site-packages")

    def run(self, cmd: str, timeout_s: int, log_name: str, env: dict[str, str] | None = None) -> CommandResult:
        merged = _merge_env(self._process_env(), env)
        result = self._spawn(
            substitute(cmd, self._python, uv=shutil.which("uv") if self._use_uv else ""),
            self.workdir,
            timeout_s,
            merged,
        )
        return self._record(result, log_name)


class CondaBackend(Backend):
    """A conda environment at a fixed prefix. Useful for pinned Python versions."""

    name = "conda"
    isolation = "conda"

    def _conda(self) -> str:
        for candidate in (os.environ.get("CONDA_EXE"), shutil.which("conda"), shutil.which("conda.bat")):
            if candidate and Path(candidate).exists():
                return str(candidate)
        default = Path(sys.prefix) / "Scripts" / "conda.exe"
        if default.exists():
            return str(default)
        raise BackendError("conda not found; use --backend local or --backend docker")

    def prepare(self) -> list[CommandResult]:
        conda = self._conda()
        env_dir = self.workdir / ".paperrepro-conda"
        if not env_dir.exists():
            result = self._spawn(
                f'"{conda}" create -p "{env_dir}" "python={self.recipe.python}" -y',
                self.workdir,
                1800,
                self._process_env(),
            )
            self._record(result, "00-create-conda-env")
            if not result.ok:
                raise BackendError(f"conda could not create the environment: {result.tail(600)}")
        self._python = str(env_dir / ("python.exe" if os.name == "nt" else "bin/python"))
        if not Path(self._python).exists():
            raise BackendError(f"conda environment has no interpreter at {self._python}")
        self.prepared = True
        return []

    def run(self, cmd: str, timeout_s: int, log_name: str, env: dict[str, str] | None = None) -> CommandResult:
        merged = _merge_env(self._process_env(), env)
        result = self._spawn(
            substitute(cmd, self._python),
            self.workdir,
            timeout_s,
            merged,
        )
        return self._record(result, log_name)


class DockerBackend(Backend):
    """A per-recipe image built from the release's own directory.

    The image is built once per recipe (``docker build``), so ``pip install`` in
    the recipe becomes part of the image and later commands reuse it.
    """

    name = "docker"
    isolation = "container"

    def _docker(self) -> str:
        exe = shutil.which("docker")
        if not exe:
            raise BackendError(
                "docker not found. Install Docker Desktop (needs administrator) and make sure "
                "`docker info` succeeds, or use --backend local."
            )
        probe = self._spawn(f'"{exe}" info --format "{{{{.ServerVersion}}}}"', self.workdir, 60, os.environ.copy())
        if not probe.ok:
            raise BackendError(
                "the Docker daemon is not reachable. Start Docker Desktop, then retry; "
                f"probe said: {probe.tail(300)}"
            )
        return exe

    def __init__(self, workdir: Path, recipe: Recipe, artifacts: Path, gpu: bool = False) -> None:
        super().__init__(workdir, recipe, artifacts)
        self.gpu = gpu
        # Deterministic name: Python's str hash is salted per process, which
        # would rebuild the image on every run.
        digest = hashlib.sha1(recipe.name.encode("utf-8")).hexdigest()[:8]
        self.image = f"paperrepro-{digest}"

    def prepare(self) -> list[CommandResult]:
        docker = self._docker()
        # Recipe commands use {python}/{pip} placeholders; inside an image both
        # resolve to the image's own interpreter.
        steps = "\n".join(f"RUN {substitute(cmd, 'python')}" for cmd in self.recipe.install)
        dockerfile = (
            f"FROM python:{self.recipe.python}-slim\n"
            "ENV DEBIAN_FRONTEND=noninteractive PYTHONUNBUFFERED=1\n"
            "RUN apt-get update && apt-get install -y --no-install-recommends git curl \\\n"
            "    && rm -rf /var/lib/apt/lists/*\n"
            "WORKDIR /work\n"
            f"COPY . /work\n"
            f"{steps}\n"
        )
        (self.workdir / "Dockerfile.paperrepro").write_text(dockerfile, encoding="utf-8")

        # Keep the build context sane: a transformed checkout can carry a venv,
        # a git history and model caches, none of which belong in an image.
        ignore = self.workdir / ".dockerignore"
        ignore.write_text(
            "\n".join(
                [
                    ".git",
                    ".paperrepro-venv",
                    ".paperrepro-harness",
                    ".paperrepro-conda",
                    ".hf-cache",
                    ".torch-cache",
                    ".mpl-cache",
                    "data",
                    "__pycache__",
                    "*.pyc",
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        build = self._build(docker, os.environ.copy())
        build = self._record(build, "00-docker-build")
        if not build.ok and _is_registry_failure(build.tail(4000)):
            # BuildKit resolves the base image over its own network stack; on
            # some networks that path fails while `docker pull` works. The
            # legacy builder uses the local image store, so retry once there.
            legacy_env = os.environ.copy()
            legacy_env["DOCKER_BUILDKIT"] = "0"
            build = self._record(self._build(docker, legacy_env), "00-docker-build-legacy")
        if not build.ok:
            raise BackendError(f"docker build failed: {build.tail(800)}")
        self._python = "python"
        self.prepared = True
        return [build]

    def _build(self, docker: str, env: dict[str, str]) -> CommandResult:
        dockerfile = (self.workdir / "Dockerfile.paperrepro").as_posix()
        context = self.workdir.as_posix()
        return self._spawn(
            f'"{docker}" build -f "{dockerfile}" -t {self.image} "{context}"',
            self.workdir,
            3600,
            env,
        )

    def run(self, cmd: str, timeout_s: int, log_name: str, env: dict[str, str] | None = None) -> CommandResult:
        docker = shutil.which("docker") or "docker"
        extra = {
            "HF_HOME": "/work/.hf-cache",
            "HF_HUB_CACHE": "/work/.hf-cache/hub",
            "TORCH_HOME": "/work/.torch-cache",
            "PYTHONUNBUFFERED": "1",
        }
        extra.update(env or {})
        # Pass an argv list (shell=False) so spaces, quotes and Windows paths
        # cannot break or inject into the host shell (cmd.exe or /bin/sh).
        argv: list[str] = [docker, "run", "--rm"]
        if self.gpu:
            argv.extend(["--gpus", "all"])
        argv.extend(["-v", f"{self.workdir.as_posix()}:/work", "-w", "/work"])
        for key, value in extra.items():
            argv.extend(["-e", f"{key}={value}"])
        argv.extend([self.image, "bash", "-lc", substitute(cmd, "python")])
        result = self._spawn(argv, self.workdir, timeout_s, os.environ.copy())
        return self._record(result, log_name)


def _merge_env(base: dict[str, str], extra: dict[str, str] | None) -> dict[str, str]:
    """Overlay recipe env without losing a venv fallback's PYTHONPATH."""
    merged = dict(base)
    if not extra:
        return merged
    for key, value in extra.items():
        if key.upper() == "PYTHONPATH" and merged.get("PYTHONPATH"):
            parts: list[str] = []
            for chunk in (value, merged["PYTHONPATH"]):
                for part in str(chunk).split(os.pathsep):
                    if part and part not in parts:
                        parts.append(part)
            merged["PYTHONPATH"] = os.pathsep.join(parts)
        else:
            merged[key] = value
    return merged


def _is_registry_failure(text: str) -> bool:
    """A base-image fetch failure, as opposed to a build that actually broke."""
    lowered = (text or "").lower()
    markers = (
        "failed to fetch oauth token",
        "failed to resolve source metadata",
        "failed to solve",
        "no such host",
        "dial tcp",
        "tls handshake timeout",
    )
    return any(marker in lowered for marker in markers)


def get_backend(name: str, workdir: Path, recipe: Recipe, artifacts: Path, gpu: bool = False) -> Backend:
    name = (name or "local").lower()
    if name == "local":
        return LocalBackend(workdir, recipe, artifacts)
    if name == "conda":
        return CondaBackend(workdir, recipe, artifacts)
    if name == "docker":
        return DockerBackend(workdir, recipe, artifacts, gpu=gpu)
    raise BackendError(f"unknown backend '{name}' (choose local, conda or docker)")
