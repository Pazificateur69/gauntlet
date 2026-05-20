"""Integration tests for the hardened sandbox.

These tests actually spawn Docker containers and submit hostile programs to
them. They require:
  - a working Docker daemon reachable via DOCKER_HOST or /var/run/docker.sock
  - the sandbox image `gauntlet/sandbox-python:latest` built (see
    `scripts/build-sandbox-images.sh`)

Skip them automatically when Docker isn't present. CI runs them with a real
Docker-in-Docker service.

Each test maps to one row of the THREAT_MODEL.md mitigation matrix.
"""
from __future__ import annotations

import os
import shutil

import pytest

docker = pytest.importorskip("docker")  # noqa: F841
from runner.sandbox import Sandbox, SandboxLimits  # noqa: E402


pytestmark = pytest.mark.skipif(
    shutil.which("docker") is None and not os.environ.get("DOCKER_HOST"),
    reason="docker daemon not available",
)


@pytest.fixture(scope="module")
def sandbox() -> Sandbox:
    return Sandbox()


@pytest.fixture
def quick_limits() -> SandboxLimits:
    return SandboxLimits(
        wall_time_seconds=3.0,
        cpu_time_seconds=2,
        memory_bytes=128 * 1024 * 1024,
        pids=32,
        tmpfs_bytes=16 * 1024 * 1024,
    )


# --- T1 fork bomb --------------------------------------------------------- #
def test_fork_bomb_is_contained(sandbox, quick_limits):
    """T1 — pids-limit must clamp os.fork() loops."""
    src = b"""
import os
try:
    while True:
        os.fork()
except OSError:
    print('clamped', flush=True)
"""
    r = sandbox.run(language="python", source=src, limits=quick_limits)
    # Either the bucket clamps and the script exits voluntarily, or the
    # wall-clock timer kills it. In neither case may the host be affected.
    assert r.verdict in {"ACCEPTED", "TIME_LIMIT_EXCEEDED", "RUNTIME_ERROR"}


# --- T2 memory bomb ------------------------------------------------------- #
def test_memory_bomb_is_killed(sandbox, quick_limits):
    """T2 — cgroup memory limit OOM-kills the process tree."""
    src = b"""
x = bytearray(1024 * 1024 * 512)  # 512 MiB — over the 128 MiB limit
print('should not reach here', len(x))
"""
    r = sandbox.run(language="python", source=src, limits=quick_limits)
    assert r.verdict == "MEMORY_LIMIT_EXCEEDED", r


# --- T3 infinite loop ----------------------------------------------------- #
def test_infinite_loop_times_out(sandbox, quick_limits):
    src = b"while True: pass\n"
    r = sandbox.run(language="python", source=src, limits=quick_limits)
    assert r.verdict == "TIME_LIMIT_EXCEEDED"
    # wall-clock budget plus a small overhead
    assert r.runtime_ms <= int(quick_limits.wall_time_seconds * 1000) + 2000


# --- T4 read-only FS ------------------------------------------------------ #
def test_root_fs_is_readonly(sandbox, quick_limits):
    src = b"""
try:
    open('/escape', 'w').write('x')
    print('WROTE')
except OSError as e:
    print('blocked', e.__class__.__name__)
"""
    r = sandbox.run(language="python", source=src, limits=quick_limits)
    assert r.verdict == "ACCEPTED"
    assert b"blocked" in r.stdout
    assert b"WROTE" not in r.stdout


# --- T5 network ----------------------------------------------------------- #
def test_no_network_egress(sandbox, quick_limits):
    src = b"""
import socket
try:
    s = socket.socket()
    s.settimeout(0.5)
    s.connect(('1.1.1.1', 80))
    print('LEAK')
except OSError as e:
    print('blocked', e.__class__.__name__)
"""
    r = sandbox.run(language="python", source=src, limits=quick_limits)
    assert r.verdict == "ACCEPTED"
    assert b"LEAK" not in r.stdout
    assert b"blocked" in r.stdout


# --- T6 capabilities ------------------------------------------------------ #
def test_capabilities_are_dropped(sandbox, quick_limits):
    """Inspect /proc/self/status — CapEff should be 0000000000000000."""
    src = b"""
with open('/proc/self/status') as f:
    for line in f:
        if line.startswith('CapEff'):
            print(line.strip())
            break
"""
    r = sandbox.run(language="python", source=src, limits=quick_limits)
    assert r.verdict == "ACCEPTED"
    assert b"CapEff:\t0000000000000000" in r.stdout


# --- T9 output cap -------------------------------------------------------- #
def test_oversize_stdout_is_truncated(sandbox, quick_limits):
    src = b"print('A' * (1024 * 1024))\n"
    r = sandbox.run(language="python", source=src, limits=quick_limits)
    # 64 KB cap + a small trailing marker
    assert len(r.stdout) <= 64 * 1024 + 64
