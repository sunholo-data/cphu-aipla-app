"""Voluntary reports are private, bounded, and safe to retry on a classroom network."""

from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from auth import User, get_current_user
from auth.group_id_wordlist import ADJECTIVES, NOUNS
from db import firestore, ui_feedback
from protocols.ui_feedback_routes import _limiter, router

TEACHER = User(uid="teacher-id", email="example@example.invalid", is_teacher=True)
RESEARCHER = User(uid="reviewer", is_teacher=True, is_researcher=True)
GROUP = User(uid="group-id", auth_mode="anonymous_group_id", group_id="private-group")
SUBMIT = "/api/ui-feedback"
REVIEW = "/api/research/ui-feedback"


@pytest.fixture(autouse=True)
def _local(monkeypatch):
    monkeypatch.setenv("LOCAL_MODE", "1")
    monkeypatch.setenv("AIPLA_ENV", "test")
    _limiter.reset_all()
    firestore._reset_client_for_testing()
    yield
    firestore._reset_client_for_testing()
    _limiter.reset_all()


def _client(user=TEACHER):
    app = FastAPI()
    app.include_router(router)
    if user:
        app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app)


def _report(**kwargs):
    return {
        "requestId": str(uuid4()),
        "screen": "newActivity",
        "language": "da",
        "viewport": "narrow",
        "rating": "good",
        **kwargs,
    }


def test_only_safe_fields_persist_and_only_researchers_can_review():
    body = _report(comment="  Næste er tydelig  ", topic="navigation")
    client = _client()
    assert client.post(SUBMIT, json=body).status_code == 204
    [stored] = ui_feedback.recent_reports()
    assert stored.pop("__id") == body.pop("requestId")
    assert stored == {**body, "comment": "Næste er tydelig", "submittedAt": stored["submittedAt"]}
    assert client.get(REVIEW).status_code == 403
    assert _client(GROUP).get(REVIEW).status_code == 403
    result = _client(RESEARCHER).get(REVIEW)
    assert result.status_code == 200
    assert "no-store" in result.headers["cache-control"]
    assert result.json() == [stored]


def test_retry_does_not_duplicate_or_overwrite():
    client = _client()
    body = _report()
    assert client.post(SUBMIT, json=body).status_code == 204
    assert client.post(SUBMIT, json=body).status_code == 204
    assert client.post(SUBMIT, json={**body, "rating": "bad"}).status_code == 409
    [stored] = ui_feedback.recent_reports()
    assert stored["rating"] == "good"


@pytest.mark.parametrize("env", ["prod", "unknown"])
def test_default_deny_outside_previews(monkeypatch, env):
    monkeypatch.setenv("AIPLA_ENV", env)
    client = _client(RESEARCHER)
    assert client.post(SUBMIT, json=_report()).status_code == 404
    assert client.get(REVIEW).status_code == 404
    assert ui_feedback.recent_reports() == []


def test_reject_unauthenticated_requests():
    client = _client(None)
    assert client.post(SUBMIT, json=_report()).status_code == 401
    assert client.get(REVIEW).status_code == 401


@pytest.mark.parametrize(
    "data",
    [
        {"rating": "ok"},
        {"title": "a class"},
        {"screen": "/teacher/classes/123"},
        {"comment": "x" * 501},
        {"topic": "something"},
        {"requestId": "my-name"},
        {"language": "English"},
        {"viewport": "1280x720"},
    ],
)
def test_closed_payload(data):
    assert _client().post(SUBMIT, json=_report(**data)).status_code == 422
    assert ui_feedback.recent_reports() == []


@pytest.mark.parametrize(
    "sensitive",
    [
        "name@example.invalid",
        "the link https://example.invalid",
        "preview-synthetic-test-00",
        f"{ADJECTIVES[0]} {NOUNS[0]} 12",
        "Join synthetic-test-00",
        "group?code=example",
        "Bearer sometokentext",
    ],
)
def test_common_paste_mistakes_are_not_saved(sensitive):
    response = _client().post(SUBMIT, json=_report(comment=sensitive))
    assert response.status_code == 400
    assert sensitive not in response.text
    assert ui_feedback.recent_reports() == []


def test_normal_feedback_can_include_hyphenated_controls_and_timings():
    body = _report(comment="It took 15 seconds to open the drop-down.")
    assert _client().post(SUBMIT, json=body).status_code == 204


def test_group_can_choose_a_topic_but_cannot_supply_text_or_spoof_teacher():
    client = _client(GROUP)
    for screen in ("chat", "lessons"):
        assert client.post(SUBMIT, json=_report(screen=screen, rating="bad", topic="tools")).status_code == 204
        assert client.post(SUBMIT, json=_report(screen=screen, comment="anything")).status_code == 403
        assert _client().post(SUBMIT, json=_report(screen=screen)).status_code == 403
    assert client.post(SUBMIT, json=_report()).status_code == 403
    assert _client(User(uid="u")).post(SUBMIT, json=_report()).status_code == 403
    reports = ui_feedback.recent_reports()
    assert len(reports) == 2
    assert "private-group" not in repr(reports)
    assert "group-id" not in repr(reports)


def test_limited_per_account():
    client = _client()
    for _ in range(12):
        assert client.post(SUBMIT, json=_report()).status_code == 204
    response = client.post(SUBMIT, json=_report())
    assert response.status_code == 429
    assert int(response.headers["retry-after"]) >= 1
    assert _client(RESEARCHER).post(SUBMIT, json=_report()).status_code == 204


def test_review_is_bounded_and_newest_first():
    for n in range(ui_feedback.REVIEW_LIMIT + 1):
        firestore.set_document(
            ui_feedback.COLLECTION,
            str(n),
            {
                **_report(),
                "submittedAt": f"2026-01-01T{n // 60:02}:{n % 60:02}:00+00:00",
            },
        )
    reports = _client(RESEARCHER).get(REVIEW).json()
    assert len(reports) == ui_feedback.REVIEW_LIMIT
    assert reports[-1]["submittedAt"] == "2026-01-01T00:01:00+00:00"
    assert "requestId" not in reports[0]
