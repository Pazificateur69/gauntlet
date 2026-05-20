"""Judge logic on top of the sandbox: run a submission against every test
case, write per-test verdicts and the overall verdict to the DB, stream
events as we go."""
from __future__ import annotations

import logging
from typing import Iterable

from django.db import transaction

from api_core.models import ExecutionLog, Submission, TestCase, Verdict

from . import events
from .sandbox import Sandbox, SandboxLimits, SandboxResult

logger = logging.getLogger(__name__)


_VERDICT_TO_OUTCOME = {
    "ACCEPTED": Verdict.Outcome.AC,
    "WRONG_ANSWER": Verdict.Outcome.WA,
    "TIME_LIMIT_EXCEEDED": Verdict.Outcome.TLE,
    "MEMORY_LIMIT_EXCEEDED": Verdict.Outcome.MLE,
    "RUNTIME_ERROR": Verdict.Outcome.RE,
    "COMPILATION_ERROR": Verdict.Outcome.CE,
    "INTERNAL_ERROR": Verdict.Outcome.IE,
}


def _normalize(out: bytes) -> bytes:
    """Trim trailing whitespace from each line, drop trailing empty lines.

    This is the typical relaxed comparison used by online judges. Without it,
    a single trailing newline mismatch tanks a perfectly correct submission."""
    lines = [line.rstrip() for line in out.splitlines()]
    while lines and not lines[-1]:
        lines.pop()
    return b"\n".join(lines)


def _compare(actual: bytes, expected: bytes) -> bool:
    return _normalize(actual) == _normalize(expected)


def judge(submission: Submission, *, sandbox: Sandbox | None = None) -> str:
    """Run `submission` against every test case for its problem. Returns the
    overall verdict string. Writes Verdict / ExecutionLog rows as side effects
    and emits live events on Kafka."""
    sandbox = sandbox or Sandbox()
    problem = submission.problem

    limits = SandboxLimits(
        wall_time_seconds=max(1.0, problem.time_limit_ms / 1000.0),
        cpu_time_seconds=max(1, int(problem.time_limit_ms / 1000) + 1),
        memory_bytes=problem.memory_limit_mb * 1024 * 1024,
    )

    test_cases: Iterable[TestCase] = (
        problem.test_cases.all().order_by("order", "id")
    )
    test_cases = list(test_cases)
    total = len(test_cases)

    submission.status = Submission.Status.RUNNING
    submission.save(update_fields=("status", "updated_at"))
    events.emit(submission.id, "compiling")

    passed = 0
    overall = "ACCEPTED"
    total_runtime = 0
    peak_mem = 0

    for index, tc in enumerate(test_cases, start=1):
        events.emit(submission.id, "test_started", index=index, of=total)

        result = sandbox.run(
            language=submission.language,
            source=submission.source.encode("utf-8"),
            stdin=tc.input_data.encode("utf-8"),
            limits=limits,
        )

        outcome = _result_to_outcome(result, expected=tc.expected_output.encode("utf-8"))

        with transaction.atomic():
            Verdict.objects.update_or_create(
                submission=submission,
                test_case=tc,
                defaults={
                    "outcome": _VERDICT_TO_OUTCOME[outcome],
                    "runtime_ms": result.runtime_ms,
                    "memory_bytes": result.peak_memory_bytes,
                },
            )
            ExecutionLog.objects.create(
                submission=submission,
                test_case=tc,
                stdout=result.stdout,
                stderr=result.stderr,
                exit_code=result.exit_code,
                detail=result.detail[:512],
            )

        events.emit(
            submission.id,
            "test_finished",
            index=index,
            of=total,
            verdict=_VERDICT_TO_OUTCOME[outcome].value,
            runtime_ms=result.runtime_ms,
        )

        total_runtime += result.runtime_ms or 0
        peak_mem = max(peak_mem, result.peak_memory_bytes or 0)

        if outcome == "ACCEPTED":
            passed += 1
            continue

        # Any non-AC verdict fails the submission overall. We stop early on
        # the first hard failure to save runner time, except we still run the
        # remaining sample tests for diagnostic UX.
        overall = overall if overall != "ACCEPTED" else outcome
        if not tc.is_sample:
            # Hidden test failure → stop; the user doesn't get to see hidden
            # outputs anyway.
            break

    score = int((passed / total) * 100) if total else 0

    submission.status = Submission.Status.COMPLETED
    submission.overall_verdict = overall
    submission.total_runtime_ms = total_runtime
    submission.peak_memory_bytes = peak_mem or None
    submission.score = score
    submission.save(
        update_fields=(
            "status",
            "overall_verdict",
            "total_runtime_ms",
            "peak_memory_bytes",
            "score",
            "updated_at",
        )
    )

    events.emit(submission.id, "completed", verdict=overall, score=score, passed=passed, of=total)
    return overall


def _result_to_outcome(result: SandboxResult, *, expected: bytes) -> str:
    """Map a SandboxResult to a judge outcome. AC vs WA is the only place we
    compare bytes."""
    if result.verdict != "ACCEPTED":
        return result.verdict
    return "ACCEPTED" if _compare(result.stdout, expected) else "WRONG_ANSWER"
