from django.contrib import admin

from .models import ExecutionLog, Problem, Submission, TestCase, Verdict


@admin.register(Problem)
class ProblemAdmin(admin.ModelAdmin):
    list_display = ("slug", "title", "difficulty", "time_limit_ms", "memory_limit_mb", "is_public")
    list_filter = ("difficulty", "is_public")
    search_fields = ("slug", "title")
    prepopulated_fields = {"slug": ("title",)}


@admin.register(TestCase)
class TestCaseAdmin(admin.ModelAdmin):
    list_display = ("problem", "order", "is_sample")
    list_filter = ("is_sample", "problem")


@admin.register(Submission)
class SubmissionAdmin(admin.ModelAdmin):
    list_display = (
        "id", "problem", "user", "language", "status", "overall_verdict",
        "total_runtime_ms", "created_at",
    )
    list_filter = ("status", "overall_verdict", "language")
    search_fields = ("id", "user__username", "problem__slug")
    readonly_fields = ("created_at", "updated_at")


@admin.register(Verdict)
class VerdictAdmin(admin.ModelAdmin):
    list_display = ("submission", "test_case", "outcome", "runtime_ms")
    list_filter = ("outcome",)


@admin.register(ExecutionLog)
class ExecutionLogAdmin(admin.ModelAdmin):
    list_display = ("submission", "test_case", "exit_code")
