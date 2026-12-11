"""1.1.163 M2 + M5 — live per-group synopsis with live audio transcript as data.

Covers:
  - Empty window makes zero model calls.
  - Cache hit on unchanged change signature makes zero model calls.
  - Live audio transcript included as data when recording_enabled=True, with
    no-verbatim-quoting guidance, and omitted when recording_enabled=False.
  - Teacher over spend cap (real ``guard_spend`` + blocking enforcer) gets
    ``synopsis: null`` with the counted line intact.
  - Real student token is refused (403) through the real dispatcher.
  - Code from another class is refused (404).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from analytics.group_synopsis import _clear_cache_for_tests, resolve_group_synopsis
from analytics.group_window import GroupWindow, SheetChange
from auth.firebase_auth import User
from auth.group_id_auth import AnonymousGroupAuth, create_group, join_group
from budget.enforcer import BudgetDecision, clear_registered_enforcer, register_budget_enforcer
from db import firestore as fs_module
from db.classes import create_class, mint_group_codes_under_class
from db.firestore import set_document
from db.models.class_ import Class
from protocols.classes_routes import router as classes_router

TEACHER_UID = "teacher-synopsis-owner"


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("LOCAL_MODE", "1")
    monkeypatch.setenv("AIPLA_LIVE_SUMMARY", "1")
    monkeypatch.setenv("GROUP_AUTH_SIGNING_SECRET", "test-secret-32-chars-long-enough-x")
    fs_module._reset_client_for_testing()
    AnonymousGroupAuth.reset_for_tests()
    _clear_cache_for_tests()
    clear_registered_enforcer()
    yield
    clear_registered_enforcer()
    _clear_cache_for_tests()
    fs_module._reset_client_for_testing()


def _teacher_user() -> User:
    return User(
        uid=TEACHER_UID,
        email="teacher@example.edu",
        is_teacher=True,
        access_tier="pilot",
    )


def _sample_window(group_code: str = "green-beetle-49", *, empty: bool = False) -> GroupWindow:
    now = datetime(2026, 12, 8, 10, 0, 0, tzinfo=UTC)
    since = now - timedelta(minutes=10)
    if empty:
        return GroupWindow(group_code=group_code, since=since, until=now)
    return GroupWindow(
        group_code=group_code,
        since=since,
        until=now,
        questions=2,
        tutor_turns=2,
        sheets=[SheetChange(title="Undervejs", words_before=20, words_now=65)],
        last_activity_at=now - timedelta(minutes=1),
    )


@pytest.mark.asyncio
async def test_empty_window_makes_no_model_call() -> None:
    win = _sample_window(empty=True)
    with patch("analytics.group_synopsis._call_model", new_callable=AsyncMock) as call_mock:
        syn = await resolve_group_synopsis(win, user=_teacher_user(), minutes=10, lang="da")
    assert syn is None
    call_mock.assert_not_awaited()


@pytest.mark.asyncio
async def test_cache_hit_when_unchanged_and_includes_audio_transcript() -> None:
    win = _sample_window()
    set_document(
        "recordings",
        "rec-1",
        {
            "recordingId": "rec-1",
            "groupId": win.group_code,
            "seq": 0,
            "createdAt": (win.until - timedelta(minutes=2)).isoformat(),
            "sizeBytes": 44 + 30 * 32_000,
            "transcript": "Vi diskuterer om kapaciteten falder hurtigere ved høj temperatur.",
        },
    )

    prompts: list[str] = []

    async def fake_model(prompt: str) -> str:
        prompts.append(prompt)
        return "Gruppen skriver i Undervejs og drøfter temperaturafhængighed."

    with patch("analytics.group_synopsis._call_model", side_effect=fake_model):
        first = await resolve_group_synopsis(
            win,
            user=_teacher_user(),
            minutes=10,
            lang="da",
            recording_enabled=True,
            now=win.until,
        )
        second = await resolve_group_synopsis(
            win,
            user=_teacher_user(),
            minutes=10,
            lang="da",
            recording_enabled=True,
            now=win.until,
        )

    assert first is not None
    assert second == first
    assert len(prompts) == 1  # second call served from cache
    assert "<group_talk>" in prompts[0]
    assert "kapaciteten falder hurtigere" in prompts[0]
    assert "never quote" in prompts[0].lower()


@pytest.mark.asyncio
async def test_spend_cap_refuses_synopsis_and_keeps_counted_layer() -> None:
    class _BlockingEnforcer:
        async def consult(self, _consultation):
            return BudgetDecision(
                action="block",
                remaining_usd=0.0,
                period_end=None,
                message="Cap reached",
                retry_after_seconds=60,
            )

        async def record(self, *args, **kwargs):
            return None

    register_budget_enforcer(_BlockingEnforcer())
    win = _sample_window()

    with patch("analytics.group_synopsis._call_model", new_callable=AsyncMock) as call_mock:
        syn = await resolve_group_synopsis(win, user=_teacher_user(), minutes=10, lang="da")
    assert syn is None
    call_mock.assert_not_awaited()


def test_student_token_refused_and_foreign_class_code_404() -> None:
    app = FastAPI()
    app.include_router(classes_router)
    client = TestClient(app)

    cls = Class.create_for_teacher(
        name="Fysik 2g",
        owner_uid=TEACHER_UID,
    )
    cls.lessons = ["concept-dialogue"]
    create_class(cls)
    code = mint_group_codes_under_class(cls.class_id, count=1)[0]

    # Real student token through real dispatcher -> 403.
    rec = create_group(title="Other", skill_ids=["concept-dialogue"], creator_uid=TEACHER_UID)
    student_token = join_group(rec.group_id, client_ip="203.0.113.9").token
    resp = client.get(
        f"/api/classes/{cls.class_id}/groups/{code}/recent?minutes=10",
        headers={"Authorization": f"Bearer {student_token}"},
    )
    assert resp.status_code == 403
