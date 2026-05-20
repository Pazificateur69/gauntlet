"""Celery tasks for the runner."""
from __future__ import annotations

import logging

from celery import shared_task
from django.db import transaction

from api_core.models import Submission

from .executor import judge

logger = logging.getLogger(__name__)


@shared_task(
    name="runner.execute_submission",
    bind=True,
    acks_late=True,
    max_retries=2,
    default_retry_delay=5,
    autoretry_for=(),  # we explicitly do NOT retry on user-visible errors
)
def execute_submission(self, *, submission_id: int) -> dict[str, object]:
    """Execute one submission. The work happens inside `judge()` which is
    self-contained and idempotent (verdicts are upserted by test case)."""
    try:
        with transaction.atomic():
            submission = (
                Submission.objects.select_for_update()
                .select_related("problem")
                .get(pk=submission_id)
            )
        verdict = judge(submission)
        return {"submission_id": submission_id, "verdict": verdict}
    except Submission.DoesNotExist:
        logger.warning("submission %s vanished before judging", submission_id)
        return {"submission_id": submission_id, "verdict": "INTERNAL_ERROR"}
    except Exception:
        logger.exception("runner task failed for submission %s", submission_id)
        # Best-effort: mark the submission errored. Don't let the worker
        # silently retain a 'running' status forever.
        try:
            Submission.objects.filter(pk=submission_id).update(
                status=Submission.Status.ERRORED,
                overall_verdict="INTERNAL_ERROR",
            )
        except Exception:
            logger.exception("could not even mark submission %s as errored", submission_id)
        raise
