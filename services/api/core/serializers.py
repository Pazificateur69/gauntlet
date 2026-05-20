from __future__ import annotations

from rest_framework import serializers

from .models import ExecutionLog, Problem, Submission, TestCase, Verdict


class TestCaseSerializer(serializers.ModelSerializer):
    class Meta:
        model = TestCase
        fields = ("id", "input_data", "expected_output", "is_sample", "order")


class PublicTestCaseSerializer(serializers.ModelSerializer):
    """Sample test cases as exposed on the public problem page. Hidden tests
    are filtered out at the view layer; this serializer is a belt to those
    suspenders."""

    class Meta:
        model = TestCase
        fields = ("id", "input_data", "expected_output", "order")


class ProblemListSerializer(serializers.ModelSerializer):
    class Meta:
        model = Problem
        fields = (
            "id", "slug", "title", "difficulty", "time_limit_ms", "memory_limit_mb",
        )


class ProblemDetailSerializer(serializers.ModelSerializer):
    sample_tests = serializers.SerializerMethodField()

    class Meta:
        model = Problem
        fields = (
            "id", "slug", "title", "statement", "difficulty",
            "time_limit_ms", "memory_limit_mb", "sample_tests",
        )

    def get_sample_tests(self, obj: Problem) -> list[dict]:
        samples = obj.test_cases.filter(is_sample=True).order_by("order")
        return PublicTestCaseSerializer(samples, many=True).data


class VerdictSerializer(serializers.ModelSerializer):
    class Meta:
        model = Verdict
        fields = ("test_case_id", "outcome", "runtime_ms", "memory_bytes")


class SubmissionCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Submission
        fields = ("problem", "language", "source")
        extra_kwargs = {
            "source": {"max_length": 64 * 1024},
        }

    def validate_language(self, value: str) -> str:
        valid = {code for code, _ in Submission._meta.get_field("language").choices}
        if value not in valid:
            raise serializers.ValidationError(f"unsupported language: {value!r}")
        return value


class SubmissionDetailSerializer(serializers.ModelSerializer):
    verdicts = VerdictSerializer(many=True, read_only=True)

    class Meta:
        model = Submission
        fields = (
            "id", "problem", "language", "source", "status",
            "overall_verdict", "total_runtime_ms", "peak_memory_bytes", "score",
            "created_at", "updated_at", "verdicts",
        )
        read_only_fields = fields


class ExecutionLogSerializer(serializers.ModelSerializer):
    stdout = serializers.SerializerMethodField()
    stderr = serializers.SerializerMethodField()

    class Meta:
        model = ExecutionLog
        fields = ("id", "test_case_id", "stdout", "stderr", "exit_code", "detail")

    @staticmethod
    def _decode(b: bytes | memoryview | None) -> str:
        if not b:
            return ""
        if isinstance(b, memoryview):
            b = bytes(b)
        return b.decode("utf-8", errors="replace")

    def get_stdout(self, obj: ExecutionLog) -> str:
        return self._decode(obj.stdout)

    def get_stderr(self, obj: ExecutionLog) -> str:
        return self._decode(obj.stderr)
