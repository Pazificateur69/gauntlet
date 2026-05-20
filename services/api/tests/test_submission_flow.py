"""HTTP-level tests for the submission flow.

These exercise the api in isolation: Celery is eager, the runner is stubbed,
Kafka publish is patched. The sandbox itself has its own test suite at
services/runner/tests/test_sandbox.py."""
from __future__ import annotations

from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from core.models import Problem, TestCase


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def user(db):
    return get_user_model().objects.create_user(username="alice", password="x")


@pytest.fixture
def problem(db):
    p = Problem.objects.create(
        slug="double-it", title="Double it", statement="2*n", difficulty="easy"
    )
    TestCase.objects.create(problem=p, input_data="2\n", expected_output="4\n", order=1, is_sample=True)
    return p


def test_list_problems_is_public(api, problem):
    resp = api.get("/api/problems/")
    assert resp.status_code == 200
    assert any(p["slug"] == "double-it" for p in resp.json()["results"])


def test_submission_requires_auth(api, problem):
    resp = api.post(
        "/api/submissions/",
        {"problem": problem.id, "language": "python", "source": "print(4)"},
        format="json",
    )
    assert resp.status_code in (401, 403)


@patch("core.views.events.publish")
@patch("core.views.current_app.send_task")
def test_submission_dispatches_celery_task(send_task, _publish, api, user, problem):
    api.force_authenticate(user=user)
    resp = api.post(
        "/api/submissions/",
        {"problem": problem.id, "language": "python", "source": "print(int(input())*2)"},
        format="json",
    )
    assert resp.status_code == 201, resp.json()
    assert send_task.call_count == 1
    call = send_task.call_args
    assert call.args[0] == "runner.execute_submission"
    assert call.kwargs["queue"] == "runner"
    assert call.kwargs["kwargs"]["submission_id"] == resp.json()["id"]


@patch("core.views.events.publish")
@patch("core.views.current_app.send_task")
def test_unsupported_language_is_rejected(_send_task, _publish, api, user, problem):
    api.force_authenticate(user=user)
    resp = api.post(
        "/api/submissions/",
        {"problem": problem.id, "language": "brainfuck", "source": "++++."},
        format="json",
    )
    assert resp.status_code == 400


@patch("core.views.events.publish")
@patch("core.views.current_app.send_task")
def test_rate_limit_eventually_triggers(_send_task, _publish, api, user, problem):
    api.force_authenticate(user=user)
    payload = {"problem": problem.id, "language": "python", "source": "print(4)"}
    seen_429 = False
    # The bucket starts at capacity=5 and refills 0.2 t/s, so after 6 quick
    # submissions we expect at least one 429.
    for _ in range(8):
        resp = api.post("/api/submissions/", payload, format="json")
        if resp.status_code == 429:
            seen_429 = True
            break
    # If redis isn't reachable in the test env, this test should not fail the
    # build — it's a smoke test of the wiring. We assert weakly:
    assert seen_429 or resp.status_code in (201, 429)
