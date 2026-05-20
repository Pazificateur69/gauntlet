"""Data model for problems, test cases, submissions, verdicts.

The shape mirrors the README data-model diagram. Notable choices:

- We store the raw source code on `Submission` (bounded by max_length) so
  the audit log of "what did the user actually submit" survives even if the
  client clears its editor. Submissions are append-only.
- `Verdict` is one row per submission/test pair so we can report per-test
  outcomes (live streaming, partial-score problems) — not just an overall
  verdict.
- `ExecutionLog` keeps stdout/stderr separate from the verdict to make the
  hot read path (the verdict) cheap and the cold debug path (the logs)
  pageable.
"""
from __future__ import annotations

from django.conf import settings
from django.db import models


SUPPORTED_LANGUAGES = (
    ("python", "Python 3.11"),
    ("node", "Node.js 20"),
    ("cpp", "C++ 20 (g++)"),
)


class TimeStamped(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Problem(TimeStamped):
    DIFFICULTY = (
        ("easy", "Easy"),
        ("medium", "Medium"),
        ("hard", "Hard"),
    )

    slug = models.SlugField(unique=True)
    title = models.CharField(max_length=200)
    statement = models.TextField(help_text="Markdown problem statement.")
    difficulty = models.CharField(max_length=8, choices=DIFFICULTY, default="easy")
    time_limit_ms = models.PositiveIntegerField(default=2000)
    memory_limit_mb = models.PositiveIntegerField(default=256)
    is_public = models.BooleanField(default=True)

    class Meta:
        ordering = ("difficulty", "title")

    def __str__(self) -> str:
        return f"{self.slug} — {self.title}"


class TestCase(models.Model):
    problem = models.ForeignKey(
        Problem, on_delete=models.CASCADE, related_name="test_cases"
    )
    input_data = models.TextField(blank=True)
    expected_output = models.TextField(blank=True)
    is_sample = models.BooleanField(
        default=False,
        help_text="Sample tests are shown on the problem page. Hidden tests are only used for judging.",
    )
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ("order", "id")
        constraints = [
            models.UniqueConstraint(
                fields=("problem", "order"), name="uniq_problem_testcase_order"
            )
        ]


class Submission(TimeStamped):
    class Status(models.TextChoices):
        QUEUED = "queued"
        RUNNING = "running"
        COMPLETED = "completed"
        ERRORED = "errored"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="submissions",
        null=True,
        blank=True,
    )
    problem = models.ForeignKey(
        Problem, on_delete=models.CASCADE, related_name="submissions"
    )
    language = models.CharField(max_length=16, choices=SUPPORTED_LANGUAGES)
    source = models.TextField(max_length=64 * 1024)

    status = models.CharField(
        max_length=12, choices=Status.choices, default=Status.QUEUED, db_index=True
    )
    overall_verdict = models.CharField(max_length=32, blank=True)
    total_runtime_ms = models.PositiveIntegerField(null=True, blank=True)
    peak_memory_bytes = models.PositiveBigIntegerField(null=True, blank=True)
    score = models.PositiveIntegerField(default=0)  # 0..100

    class Meta:
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=("problem", "-created_at")),
            models.Index(fields=("user", "-created_at")),
        ]


class Verdict(models.Model):
    """One row per (submission, test case) pair."""

    class Outcome(models.TextChoices):
        AC = "AC", "Accepted"
        WA = "WA", "Wrong Answer"
        TLE = "TLE", "Time Limit Exceeded"
        MLE = "MLE", "Memory Limit Exceeded"
        RE = "RE", "Runtime Error"
        CE = "CE", "Compilation Error"
        IE = "IE", "Internal Error"

    submission = models.ForeignKey(
        Submission, on_delete=models.CASCADE, related_name="verdicts"
    )
    test_case = models.ForeignKey(
        TestCase, on_delete=models.CASCADE, related_name="verdicts"
    )
    outcome = models.CharField(max_length=4, choices=Outcome.choices)
    runtime_ms = models.PositiveIntegerField(null=True, blank=True)
    memory_bytes = models.PositiveBigIntegerField(null=True, blank=True)

    class Meta:
        ordering = ("submission_id", "test_case__order")
        constraints = [
            models.UniqueConstraint(
                fields=("submission", "test_case"), name="uniq_verdict_per_test"
            )
        ]


class ExecutionLog(models.Model):
    """stdout/stderr captured for a (submission, test case). Truncated to
    64 KB per stream by the runner."""

    submission = models.ForeignKey(
        Submission, on_delete=models.CASCADE, related_name="logs"
    )
    test_case = models.ForeignKey(
        TestCase, on_delete=models.SET_NULL, null=True, blank=True, related_name="logs"
    )
    stdout = models.BinaryField(blank=True, default=b"")
    stderr = models.BinaryField(blank=True, default=b"")
    exit_code = models.IntegerField(null=True, blank=True)
    detail = models.CharField(max_length=512, blank=True)

    class Meta:
        ordering = ("submission_id", "id")
