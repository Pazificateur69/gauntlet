"""Seed a handful of demo problems so the frontend has something to render.

Run inside the api container:
    python manage.py seed_demo
"""
from __future__ import annotations

from django.core.management.base import BaseCommand

from core.models import Problem, TestCase


DEMO = [
    {
        "slug": "double-it",
        "title": "Double it",
        "difficulty": "easy",
        "statement": (
            "Given an integer `n` on stdin, print `2 * n`.\n\n"
            "### Example\n```\nInput:  21\nOutput: 42\n```"
        ),
        "tests": [
            {"input": "21\n", "expected": "42\n", "is_sample": True, "order": 1},
            {"input": "0\n", "expected": "0\n", "is_sample": True, "order": 2},
            {"input": "-7\n", "expected": "-14\n", "is_sample": False, "order": 3},
            {"input": "999999\n", "expected": "1999998\n", "is_sample": False, "order": 4},
        ],
    },
    {
        "slug": "sum-of-list",
        "title": "Sum of a list",
        "difficulty": "easy",
        "statement": (
            "Line 1: `n`. Line 2: `n` integers separated by spaces. "
            "Print their sum."
        ),
        "tests": [
            {"input": "3\n1 2 3\n", "expected": "6\n", "is_sample": True, "order": 1},
            {"input": "5\n10 20 30 40 50\n", "expected": "150\n", "is_sample": False, "order": 2},
            {"input": "1\n-100\n", "expected": "-100\n", "is_sample": False, "order": 3},
        ],
    },
    {
        "slug": "reverse-string",
        "title": "Reverse a string",
        "difficulty": "easy",
        "statement": "Print the reverse of the input line.",
        "tests": [
            {"input": "hello\n", "expected": "olleh\n", "is_sample": True, "order": 1},
            {"input": "racecar\n", "expected": "racecar\n", "is_sample": False, "order": 2},
        ],
    },
]


class Command(BaseCommand):
    help = "Insert demo problems and their test cases."

    def handle(self, *args, **opts) -> None:
        for spec in DEMO:
            problem, created = Problem.objects.update_or_create(
                slug=spec["slug"],
                defaults={
                    "title": spec["title"],
                    "difficulty": spec["difficulty"],
                    "statement": spec["statement"],
                    "is_public": True,
                },
            )
            problem.test_cases.all().delete()
            for t in spec["tests"]:
                TestCase.objects.create(
                    problem=problem,
                    input_data=t["input"],
                    expected_output=t["expected"],
                    is_sample=t["is_sample"],
                    order=t["order"],
                )
            self.stdout.write(
                self.style.SUCCESS(
                    f"{'created' if created else 'updated'}: {problem.slug}"
                )
            )
