from __future__ import annotations

from django.conf import settings
from gauntlet.celery_app import app as celery_app
from django.db.models import Count, F, Min, Q
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticatedOrReadOnly
from rest_framework.response import Response

from . import events
from .models import Problem, Submission, Verdict
from .ratelimit import TokenBucket
from .serializers import (
    ProblemDetailSerializer,
    ProblemListSerializer,
    SubmissionCreateSerializer,
    SubmissionDetailSerializer,
)


_rate_limiter = TokenBucket()


class ProblemViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Problem.objects.filter(is_public=True)
    permission_classes = (AllowAny,)
    lookup_field = "slug"

    def get_serializer_class(self):
        if self.action == "list":
            return ProblemListSerializer
        return ProblemDetailSerializer

    @action(detail=True, methods=["get"], url_path="leaderboard")
    def leaderboard(self, request, slug: str | None = None):
        """Top 50 users for this problem, ranked by best accepted runtime."""
        problem = self.get_object()
        rows = (
            Submission.objects
            .filter(problem=problem, overall_verdict="ACCEPTED")
            .values("user__username")
            .annotate(best_runtime_ms=Min("total_runtime_ms"))
            .order_by("best_runtime_ms")[:50]
        )
        return Response(list(rows))


class SubmissionViewSet(viewsets.ModelViewSet):
    permission_classes = (IsAuthenticatedOrReadOnly,)
    throttle_scope = "submissions"
    http_method_names = ("get", "post", "head", "options")

    def get_queryset(self):
        qs = Submission.objects.select_related("problem").prefetch_related("verdicts")
        if self.action == "list" and self.request.user.is_authenticated:
            qs = qs.filter(user=self.request.user)
        return qs

    def get_serializer_class(self):
        if self.action == "create":
            return SubmissionCreateSerializer
        return SubmissionDetailSerializer

    def create(self, request, *args, **kwargs):
        # Redis token bucket: defends the runner pool against bursts that
        # slip past DRF's per-process throttle counter.
        bucket_key = (
            f"user:{request.user.id}"
            if request.user.is_authenticated
            else f"ip:{self._client_ip(request)}"
        )
        decision = _rate_limiter.consume(bucket_key)
        if not decision.allowed:
            return Response(
                {"detail": "rate limit exceeded — slow down."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        submission = serializer.save(
            user=request.user if request.user.is_authenticated else None
        )

        events.publish(
            settings.KAFKA_TOPIC_SUBMISSION_CREATED,
            key=str(submission.id),
            payload={
                "submission_id": submission.id,
                "problem_id": submission.problem_id,
                "language": submission.language,
            },
        )

        # Fire-and-forget Celery dispatch. The runner picks it up.
        celery_app.send_task(
            "runner.execute_submission",
            kwargs={"submission_id": submission.id},
            queue="runner",
        )

        return Response(
            SubmissionDetailSerializer(submission).data,
            status=status.HTTP_201_CREATED,
        )

    @staticmethod
    def _client_ip(request) -> str:
        xff = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if xff:
            return xff.split(",")[0].strip()
        return request.META.get("REMOTE_ADDR", "0.0.0.0")
