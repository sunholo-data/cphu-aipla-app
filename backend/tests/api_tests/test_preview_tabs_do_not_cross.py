"""1.1.167 M2 — a group may write only its own conversation.

Two preview groups minted for the same class share the class's tag namespace,
so read-level ``can_access`` can allow one preview group to reach another's
session index. Writing must still require group ownership, decided before
Agent Engine or the agent factory is touched.

Uses REAL preview-group JWTs through the REAL ``get_current_user`` dispatcher
(no dependency override).
"""

from __future__ import annotations

from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from auth.group_id_auth import AnonymousGroupAuth, join_group
from auth.group_routes import router as group_auth_router
from db import firestore as fs_module
from db.chat_sessions import create_session_index
from db.classes import create_class, mint_preview_group
from db.models.access import AccessControl
from db.models.class_ import Class
from protocols.iframe_context_routes import router as iframe_context_router
from protocols.proactive_routes import router as proactive_router
from protocols.session_bootstrap_routes import router as session_bootstrap_router
from protocols.session_restore_routes import router as session_restore_router
from skills.skill_processor import SessionNotYoursError, _assert_session_owned_by_group

TEACHER_UID = "teacher-preview-owner"
SKILL_ID = "concept-dialogue"
ACTIVITY_ID = "act-bohr-preview"


@pytest.fixture(autouse=True)
def _local_mode(monkeypatch):
    monkeypatch.setenv("LOCAL_MODE", "1")
    monkeypatch.setenv("GROUP_AUTH_SIGNING_SECRET", "test-secret-32-chars-long-enough-x")
    fs_module._reset_client_for_testing()
    AnonymousGroupAuth.reset_for_tests()
    yield
    fs_module._reset_client_for_testing()


@pytest.fixture()
def app() -> FastAPI:
    app = FastAPI()
    app.include_router(group_auth_router)
    app.include_router(iframe_context_router)
    app.include_router(proactive_router)
    app.include_router(session_bootstrap_router)
    app.include_router(session_restore_router)
    return app


@pytest.fixture()
def client(app: FastAPI) -> TestClient:
    return TestClient(app)


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _mint_two_preview_groups() -> tuple[Class, str, str, str, str]:
    """Create a class and mint two preview groups inside it.

    Returns ``(cls, group_a, token_a, group_b, token_b)``.
    """
    cls = Class.create_for_teacher(
        name="Fysik 2g",
        owner_uid=TEACHER_UID,
    )
    cls.lessons = [SKILL_ID]
    create_class(cls)
    group_a = mint_preview_group(cls.class_id)
    group_b = mint_preview_group(cls.class_id)
    token_a = join_group(group_a, client_ip="203.0.113.10").token
    token_b = join_group(group_b, client_ip="203.0.113.11").token
    return cls, group_a, token_a, group_b, token_b


def _seed_session_for_group(session_id: str, group_code: str, tag_namespace: str) -> None:
    """Create a ChatSessionIndex owned by ``group_code`` with class-shared tags."""
    create_session_index(
        session_id=session_id,
        skill_id=SKILL_ID,
        owner_uid=f"anon-{group_code.replace('-', '')}",
        access_control=AccessControl(
            visibility="tagged",
            tags=[tag_namespace],
        ),
        group_code=group_code,
        activity_id=ACTIVITY_ID,
    )


def test_foreign_preview_group_refused_on_iframe_context(client: TestClient) -> None:
    cls, group_a, token_a, _group_b, token_b = _mint_two_preview_groups()
    session_a = "sess-preview-a-iframe"
    _seed_session_for_group(session_a, group_a, cls.tag_namespace)

    payload = {
        "serverId": "bohr-sim",
        "toolName": "state",
        "structuredContent": {"n": 3},
    }

    # Group B cannot push sim state into Group A's conversation.
    resp_b = client.post(
        f"/api/sessions/{session_a}/iframe-context",
        json=payload,
        headers=_headers(token_b),
    )
    assert resp_b.status_code == 403
    assert resp_b.json()["detail"]["error"] == "session_not_yours"

    # Control: Group A passes the ownership check (allowlist/session steps may run).
    with patch("protocols.iframe_context_routes._enforce_skill_allowlists"):
        resp_a = client.post(
            f"/api/sessions/{session_a}/iframe-context",
            json=payload,
            headers=_headers(token_a),
        )
    assert resp_a.status_code == 204


def test_foreign_preview_group_refused_on_greet_bootstrap_and_restore(client: TestClient) -> None:
    cls, group_a, token_a, _group_b, token_b = _mint_two_preview_groups()
    session_a = "sess-preview-a-routes"
    _seed_session_for_group(session_a, group_a, cls.tag_namespace)

    resp_greet = client.post(
        f"/api/sessions/{session_a}/greet",
        json={"skillId": SKILL_ID},
        headers=_headers(token_b),
    )
    assert resp_greet.status_code == 403
    assert resp_greet.json()["detail"]["error"] == "session_not_yours"

    resp_bootstrap = client.post(
        f"/api/sessions/{session_a}/bootstrap",
        json={"skillId": SKILL_ID, "activityId": ACTIVITY_ID},
        headers=_headers(token_b),
    )
    assert resp_bootstrap.status_code == 403
    assert resp_bootstrap.json()["detail"]["error"] == "session_not_yours"

    resp_restore = client.post(
        f"/api/sessions/{session_a}/restore",
        headers=_headers(token_b),
    )
    assert resp_restore.status_code == 403
    assert resp_restore.json()["detail"]["error"] == "session_not_yours"

    # Control: Group A can still bootstrap and restore its own session.
    assert (
        client.post(
            f"/api/sessions/{session_a}/bootstrap",
            json={"skillId": SKILL_ID, "activityId": ACTIVITY_ID},
            headers=_headers(token_a),
        ).status_code
        == 204
    )
    assert (
        client.post(
            f"/api/sessions/{session_a}/restore",
            headers=_headers(token_a),
        ).status_code
        == 200
    )


def test_assert_session_owned_by_group_rejects_foreign_group() -> None:
    cls, group_a, _token_a, group_b, _token_b = _mint_two_preview_groups()
    session_a = "sess-preview-a-turn"
    _seed_session_for_group(session_a, group_a, cls.tag_namespace)

    # Own group passes.
    _assert_session_owned_by_group(session_a, group_a)

    # Foreign group raises SessionNotYoursError before Agent Engine is touched.
    with pytest.raises(SessionNotYoursError) as exc_info:
        _assert_session_owned_by_group(session_a, group_b)
    assert exc_info.value.session_id == session_a
    assert exc_info.value.expected_group == group_b
    assert exc_info.value.found_group == group_a
