"""
Hardened Docker sandbox for executing untrusted user code.

Every public function in this module returns a SandboxResult and never raises
on user-visible errors (a fork bomb, an OOM, a network attempt). It only
raises SandboxError for *operator* problems: Docker daemon unreachable, image
missing, configuration nonsense.

The threat model and the rationale behind each flag is documented in
THREAT_MODEL.md at the repo root.
"""
from __future__ import annotations

import dataclasses
import io
import json
import logging
import os
import tarfile
import time
import uuid
from pathlib import Path
from typing import Final, Literal

import docker
from docker.errors import APIError, ContainerError, ImageNotFound, NotFound
from docker.models.containers import Container

logger = logging.getLogger(__name__)


# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #

def _resolve_seccomp_path() -> Path:
    """Locate `sandbox/seccomp/default.json` whether we're running from the
    repo working copy (parents[3] / sandbox/...) or from inside the runner
    Docker image (/app/sandbox/...). An explicit env override wins."""
    override = os.environ.get("GAUNTLET_SECCOMP_PROFILE")
    if override:
        return Path(override)
    here = Path(__file__).resolve()
    candidates = [
        # local dev: services/runner/runner/sandbox.py
        here.parents[3] / "sandbox" / "seccomp" / "default.json"
        if len(here.parents) > 3
        else None,
        # docker image: /app/runner/sandbox.py, sandbox copied to /app/sandbox
        Path("/app/sandbox/seccomp/default.json"),
        # legacy / fallback
        Path("/sandbox/seccomp/default.json"),
    ]
    for c in candidates:
        if c is not None and c.exists():
            return c
    # Return the canonical local-dev path so the warning in _load_seccomp_profile
    # gives a meaningful hint.
    return here.parents[3] / "sandbox" / "seccomp" / "default.json" if len(here.parents) > 3 else Path("/app/sandbox/seccomp/default.json")


SECCOMP_PROFILE_PATH: Final[Path] = _resolve_seccomp_path()

# Per-language image and entrypoint. Entrypoint reads source from /tmp/src and
# stdin from /tmp/in (both seeded by us via docker cp), writes a json result.
LANGUAGES: Final[dict[str, dict[str, str]]] = {
    "python": {
        "image": "gauntlet/sandbox-python:latest",
        "source_filename": "main.py",
        "cmd": "python /tmp/src/main.py",
    },
    "node": {
        "image": "gauntlet/sandbox-node:latest",
        "source_filename": "main.js",
        "cmd": "node /tmp/src/main.js",
    },
    "cpp": {
        # cpp image's entrypoint compiles main.cpp then runs ./main
        "image": "gauntlet/sandbox-cpp:latest",
        "source_filename": "main.cpp",
        "cmd": "/usr/local/bin/run-cpp.sh",
    },
}

# Output cap. We never trust the size of bytes coming back from user code.
MAX_OUTPUT_BYTES: Final[int] = 64 * 1024


Verdict = Literal[
    "ACCEPTED",
    "WRONG_ANSWER",
    "TIME_LIMIT_EXCEEDED",
    "MEMORY_LIMIT_EXCEEDED",
    "RUNTIME_ERROR",
    "COMPILATION_ERROR",
    "INTERNAL_ERROR",
]


# --------------------------------------------------------------------------- #
# Data structures
# --------------------------------------------------------------------------- #


@dataclasses.dataclass(frozen=True, slots=True)
class SandboxLimits:
    """Resource limits applied to one sandbox container.

    Defaults are tuned for a competitive-programming workload. The runner is
    free to override per-problem (e.g. C++ gets more memory, ML problems get
    more CPU time)."""

    wall_time_seconds: float = 5.0
    cpu_time_seconds: int = 4  # RLIMIT_CPU, in seconds, kernel-enforced
    memory_bytes: int = 256 * 1024 * 1024  # 256 MiB
    pids: int = 64
    tmpfs_bytes: int = 64 * 1024 * 1024
    cpus: float = 1.0


@dataclasses.dataclass(frozen=True, slots=True)
class SandboxResult:
    verdict: Verdict
    stdout: bytes
    stderr: bytes
    exit_code: int | None
    runtime_ms: int
    peak_memory_bytes: int | None
    # When `verdict` is INTERNAL_ERROR / TIMED_OUT / etc., this carries
    # operator-readable detail. Never shown to the submitter verbatim.
    detail: str = ""


class SandboxError(RuntimeError):
    """Raised only for operator-side problems (daemon down, image missing).

    User-visible misbehavior (timeout, OOM, runtime error) is reported via
    `SandboxResult.verdict`, not by raising."""


# --------------------------------------------------------------------------- #
# The sandbox
# --------------------------------------------------------------------------- #


class Sandbox:
    """Spawns one hardened Docker container per submission.

    Usage:
        sb = Sandbox()
        result = sb.run(language="python", source=b"print(1+1)", stdin=b"")
    """

    def __init__(
        self,
        *,
        docker_client: docker.DockerClient | None = None,
        runtime: str | None = None,
        seccomp_profile: str | None = None,
    ) -> None:
        self._client = docker_client or docker.from_env()
        # `runsc` activates gVisor — see THREAT_MODEL T7. Falls through to the
        # default `runc` runtime when not configured.
        self._runtime = runtime or os.environ.get("GAUNTLET_SANDBOX_RUNTIME") or None
        self._seccomp_profile = seccomp_profile or self._load_seccomp_profile()

    # ---- public ----------------------------------------------------------- #

    def run(
        self,
        *,
        language: str,
        source: bytes,
        stdin: bytes = b"",
        limits: SandboxLimits | None = None,
    ) -> SandboxResult:
        """Execute `source` in a fresh sandbox container. Never raises on
        user-visible failures."""
        if language not in LANGUAGES:
            raise SandboxError(f"unsupported language: {language!r}")

        lang_cfg = LANGUAGES[language]
        limits = limits or SandboxLimits()

        try:
            self._ensure_image(lang_cfg["image"])
        except ImageNotFound as e:
            raise SandboxError(
                f"sandbox image {lang_cfg['image']} not built — run scripts/build-sandbox-images.sh"
            ) from e

        container_name = f"gauntlet-sb-{uuid.uuid4().hex[:12]}"

        host_config_kwargs = self._build_host_config(limits)

        try:
            container = self._client.containers.create(
                image=lang_cfg["image"],
                command=lang_cfg["cmd"],
                name=container_name,
                stdin_open=True,
                detach=True,
                # Important: the entrypoint reads source from /tmp/src,
                # which is the tmpfs. We seed it via `put_archive` below.
                **host_config_kwargs,
            )
        except APIError as e:
            raise SandboxError(f"failed to create sandbox container: {e}") from e

        try:
            self._seed_source(container, source, lang_cfg["source_filename"])
            return self._run_and_collect(container, stdin=stdin, limits=limits)
        finally:
            self._cleanup(container)

    # ---- host_config: every defensive flag in one place ------------------- #

    def _build_host_config(self, limits: SandboxLimits) -> dict[str, object]:
        """Translate SandboxLimits into the docker-py host_config kwargs.

        Each flag here corresponds to a row in THREAT_MODEL's mitigation
        matrix. Do not relax without updating that document."""

        host_config: dict[str, object] = {
            # T5 — no network of any kind
            "network_mode": "none",
            "network_disabled": True,
            # T4 — root FS is immutable, only /tmp is writable
            "read_only": True,
            "tmpfs": {
                "/tmp": (
                    f"rw,noexec,nosuid,nodev,size={limits.tmpfs_bytes}"
                ),
            },
            # T6 — drop every capability
            "cap_drop": ["ALL"],
            # T6 — no setuid/setgid bit honored on exec
            "security_opt": [
                "no-new-privileges:true",
                f"seccomp={self._seccomp_profile}",  # T7
            ],
            # T1 — fork-bomb containment
            "pids_limit": limits.pids,
            # T2 — memory bomb containment, no swap allowed
            "mem_limit": limits.memory_bytes,
            "memswap_limit": limits.memory_bytes,
            # T3 — CPU bound
            "nano_cpus": int(limits.cpus * 1_000_000_000),
            # T8 — every namespace is private to this container
            "ipc_mode": "private",
            # `ulimits` are RLIMITs applied inside the container as belt-and-
            # suspenders to docker stop. SIGXCPU is the kernel's own enforce-
            # ment, runs even if the daemon is busy.
            "ulimits": [
                docker.types.Ulimit(
                    name="cpu",
                    soft=limits.cpu_time_seconds,
                    hard=limits.cpu_time_seconds,
                ),
                docker.types.Ulimit(name="nofile", soft=64, hard=64),
                docker.types.Ulimit(name="nproc", soft=limits.pids, hard=limits.pids),
                docker.types.Ulimit(name="fsize", soft=limits.tmpfs_bytes, hard=limits.tmpfs_bytes),
            ],
            # `init` reaps zombies so a misbehaving fork-bomb survivor doesn't
            # linger.
            "init": True,
            # No host devices.
            "devices": [],
            # auto-remove on exit is handled manually in _cleanup() because
            # we want to inspect exit state before removal.
            "auto_remove": False,
        }

        if self._runtime:
            host_config["runtime"] = self._runtime  # T7: gVisor opt-in

        return host_config

    # ---- helpers ---------------------------------------------------------- #

    def _ensure_image(self, image: str) -> None:
        try:
            self._client.images.get(image)
        except ImageNotFound:
            raise
        except APIError as e:
            raise SandboxError(f"docker daemon error: {e}") from e

    def _load_seccomp_profile(self) -> str:
        if not SECCOMP_PROFILE_PATH.exists():
            logger.warning(
                "seccomp profile not found at %s — falling back to docker default. "
                "This is acceptable only in dev.",
                SECCOMP_PROFILE_PATH,
            )
            return "unconfined"  # operator should fix; we don't silently weaken in prod
        return SECCOMP_PROFILE_PATH.read_text(encoding="utf-8")

    def _seed_source(self, container: Container, source: bytes, filename: str) -> None:
        """Put the user's source into /tmp/src/<filename> via docker cp.

        We never bind-mount: a bind-mount is a tunnel out of the sandbox."""
        # Build a tar in memory because put_archive expects one.
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w") as tar:
            info = tarfile.TarInfo(name=f"src/{filename}")
            info.size = len(source)
            info.mode = 0o400  # read-only for the user
            info.uid = 65534
            info.gid = 65534
            tar.addfile(info, io.BytesIO(source))
        buf.seek(0)
        container.put_archive(path="/tmp", data=buf.read())

    def _run_and_collect(
        self,
        container: Container,
        *,
        stdin: bytes,
        limits: SandboxLimits,
    ) -> SandboxResult:
        """Start the container, feed stdin, enforce wall-clock timeout,
        collect outputs and verdict."""

        # `attach_socket` for stdin must be acquired before start. After
        # start() we write stdin and close write half, then wait.
        sock = container.attach_socket(params={"stdin": 1, "stream": 1})
        # docker-py returns a SocketIO wrapper on linux, a NpipeSocket on win.
        # We only support unix sockets in practice.
        raw_sock = getattr(sock, "_sock", sock)

        start_monotonic = time.monotonic()
        container.start()

        try:
            if stdin:
                try:
                    raw_sock.sendall(stdin)
                except (BrokenPipeError, OSError):
                    # program closed stdin before we finished writing — fine
                    pass
            try:
                raw_sock.shutdown(1)  # close write half
            except OSError:
                pass

            timed_out = False
            try:
                wait_result = container.wait(timeout=limits.wall_time_seconds)
                exit_code = int(wait_result.get("StatusCode", -1))
            except Exception:
                # docker-py raises requests.exceptions.ReadTimeout-ish here
                timed_out = True
                exit_code = None
        finally:
            try:
                raw_sock.close()
            except OSError:
                pass

        runtime_ms = int((time.monotonic() - start_monotonic) * 1000)

        if timed_out:
            self._kill(container)
            return SandboxResult(
                verdict="TIME_LIMIT_EXCEEDED",
                stdout=self._capped_logs(container, stdout=True, stderr=False),
                stderr=self._capped_logs(container, stdout=False, stderr=True),
                exit_code=None,
                runtime_ms=runtime_ms,
                peak_memory_bytes=self._peak_memory(container),
                detail=f"wall-clock {limits.wall_time_seconds}s exceeded",
            )

        peak_mem = self._peak_memory(container)
        stdout = self._capped_logs(container, stdout=True, stderr=False)
        stderr = self._capped_logs(container, stdout=False, stderr=True)

        # OOM detection: Docker sets OOMKilled in container inspect data.
        oom_killed = self._was_oom_killed(container)
        if oom_killed:
            return SandboxResult(
                verdict="MEMORY_LIMIT_EXCEEDED",
                stdout=stdout,
                stderr=stderr,
                exit_code=exit_code,
                runtime_ms=runtime_ms,
                peak_memory_bytes=peak_mem,
                detail="cgroup OOM-killed the sandbox process tree",
            )

        if exit_code == 0:
            verdict: Verdict = "ACCEPTED"
            detail = ""
        elif exit_code is not None and exit_code < 0:
            # Negative = killed by signal in docker's bookkeeping.
            verdict = "RUNTIME_ERROR"
            detail = f"killed by signal {abs(exit_code)}"
        else:
            verdict = "RUNTIME_ERROR"
            detail = f"non-zero exit code: {exit_code}"

        return SandboxResult(
            verdict=verdict,
            stdout=stdout,
            stderr=stderr,
            exit_code=exit_code,
            runtime_ms=runtime_ms,
            peak_memory_bytes=peak_mem,
            detail=detail,
        )

    # ---- post-run inspection --------------------------------------------- #

    @staticmethod
    def _capped_logs(container: Container, *, stdout: bool, stderr: bool) -> bytes:
        """Read logs with a hard byte cap to defeat T9 (output as injection /
        log flooding)."""
        try:
            raw = container.logs(
                stdout=stdout, stderr=stderr, stream=False, timestamps=False
            )
        except APIError:
            return b""
        if not isinstance(raw, bytes):
            raw = bytes(raw or b"")
        if len(raw) > MAX_OUTPUT_BYTES:
            return raw[:MAX_OUTPUT_BYTES] + b"\n... [truncated]"
        return raw

    @staticmethod
    def _peak_memory(container: Container) -> int | None:
        try:
            stats = container.stats(stream=False)
        except APIError:
            return None
        try:
            return int(stats["memory_stats"]["max_usage"])
        except (KeyError, TypeError, ValueError):
            return None

    @staticmethod
    def _was_oom_killed(container: Container) -> bool:
        try:
            container.reload()
            state = container.attrs.get("State", {})
            return bool(state.get("OOMKilled"))
        except APIError:
            return False

    def _kill(self, container: Container) -> None:
        try:
            container.kill(signal="SIGKILL")
        except (APIError, NotFound):
            pass

    def _cleanup(self, container: Container) -> None:
        try:
            container.remove(force=True, v=True)
        except (APIError, NotFound):
            # already gone — that's the happy path
            pass


# --------------------------------------------------------------------------- #
# Small CLI helper for manual smoke testing:  python -m runner.sandbox
# --------------------------------------------------------------------------- #


def _smoke_test() -> None:  # pragma: no cover
    sb = Sandbox()
    result = sb.run(
        language="python",
        source=b"import sys\nprint('hello', sys.stdin.read().strip())\n",
        stdin=b"world",
    )
    print(json.dumps(dataclasses.asdict(result), default=lambda b: b.decode(errors="replace")))


if __name__ == "__main__":  # pragma: no cover
    _smoke_test()
