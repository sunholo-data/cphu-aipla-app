"""A student's mission answer is still in the tutor's prompt after the sim moves on.

Prod 2026-12-07, live demo: a group finished Mission 1 of ``sol-jord-maane`` with
a written answer, the sim started Mission 2 1.5 s later, and that push replaced
the completion on the one latest-value key. Asked about their Mission 1 answer,
the tutor said "you haven't told me what you wrote yet".

This replays that exact push sequence (shapes taken from the prod session)
through the REAL route into a REAL in-memory session service, then renders the
instruction the way the provider does — the bug lived in the join.
"""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from google.adk.sessions import InMemorySessionService

from adk.agui import APP_NAME
from adk.iframe_context import render_instruction_with_iframe_context
from adk.sim_moments import DETAIL_CHAR_CAP, MAX_MOMENTS, moments_key
from auth import User, get_current_user
from auth.access_context import AccessContext
from db.models.access import AccessControl
from db.models.chat_session import ChatSessionIndex
from protocols.iframe_context_routes import router

_UID = "anon-previewgroup"
_SID = "sess-sol"
_SIM = "sol-jord-maane"
_ANSWER = "it looks as if the sun is not moving - it's the earth"


def _mission(active="M1", done=()):
    return {"mission": {"aktiv": active, "faerdige": list(done), "quizFaerdig": True}, "opgave": None}


def _body(kind: str, state: dict, *, label: str | None = None, detail: dict | None = None) -> dict:
    full = f"{_SIM}.{kind}"
    sc: dict = {"kind": full, "state": state, "lastEvent": full}
    if label:
        sc["label"] = label
    if detail is not None:
        sc["detail"] = detail
    body = {"serverId": _SIM, "toolName": "state", "structuredContent": sc}
    if label:
        body["label"] = label
    return body


@pytest.fixture(autouse=True)
def _skill_exists():
    with patch("protocols.iframe_context_routes.skill_config") as mod:
        mod.get_skill.return_value = SimpleNamespace(skill_metadata=SimpleNamespace(tool_configs={}))
        yield


@pytest.fixture
def session_service() -> InMemorySessionService:
    svc = InMemorySessionService()
    svc.create_session_sync(app_name=APP_NAME, user_id=_UID, session_id=_SID)
    return svc


@pytest.fixture
def client() -> TestClient:
    user = User(uid=_UID, email="", domain="")
    ctx = AccessContext(uid=_UID, email="", domain="", group_tags=frozenset())
    app = FastAPI()
    app.include_router(router)

    @app.middleware("http")
    async def _inject_access(request, call_next):
        request.state.access = ctx
        return await call_next(request)

    app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app)


def _index() -> ChatSessionIndex:
    now = datetime.now(UTC)
    return ChatSessionIndex(
        sessionId=_SID,
        documentIds=[],
        skillId="concept-dialogue",
        ownerUid=_UID,
        accessControl=AccessControl(type="public"),
        title=None,
        turnCount=0,
        firstMessageAt=now,
        lastMessageAt=now,
        archivedAt=None,
    )


def _post(client: TestClient, body: dict) -> None:
    resp = client.post(f"/api/sessions/{_SID}/iframe-context", json=body)
    assert resp.status_code == 204, resp.text


def _state_now(svc: InMemorySessionService) -> dict:
    session = svc.get_session_sync(app_name=APP_NAME, user_id=_UID, session_id=_SID)
    assert session is not None
    return dict(session.state)


def _demo_sequence(client: TestClient) -> None:
    """The prod push sequence of 2026-12-07 12:38-12:41, in order."""
    _post(client, _body("open", _mission()))
    _post(
        client,
        _body(
            "quiz-record",
            _mission(),
            label="Besvarede diagnosespørgsmålene",
            detail={"runde": 2, "svar": [{"item": "Q1", "emne": "Døgn", "bogstav": "A", "niveau": 3}]},
        ),
    )
    _post(client, _body("state-change", _mission(done=["M1"])))
    _post(
        client,
        _body(
            "complete",
            _mission(done=["M1"]),
            label=f"Fuldførte mission 1: Hvad bevæger sig? \u2013 «{_ANSWER}» (1 af 5)",
            detail={"mission": "M1", "spoergsmaal": "Hvad er det egentlig, der bevæger sig?", "tekst": _ANSWER},
        ),
    )
    # The push that erased the answer from the tutor's view.
    _post(
        client,
        _body(
            "mission-start",
            _mission(active="M2", done=["M1"]),
            label="Startede mission M2: Afstand eller hældning?",
            detail={"mission": "M2", "titel": "Afstand eller hældning?", "genoptaget": False},
        ),
    )


@patch("protocols.iframe_context_routes.get_session_index")
@patch("protocols.iframe_context_routes.get_session_service")
def test_mission_answer_survives_the_next_mission_starting(mock_svc, mock_index, session_service, client):
    mock_svc.return_value = session_service
    mock_index.return_value = _index()

    _demo_sequence(client)

    state = _state_now(session_service)
    # The latest-value key is unchanged in meaning: it holds only the last push.
    latest = state[f"mcp_app_context.{_SIM}.state"]["structuredContent"]
    assert latest["kind"] == f"{_SIM}.mission-start" and _ANSWER not in str(latest)

    rendered = render_instruction_with_iframe_context("BASE", state)
    # The answer, the quiz and the mission start all reach the tutor, in order.
    assert rendered.count(_ANSWER) >= 1
    # (Scoped to the moments section: the raw latest-state dump above it also
    # carries the M2 label.)
    moments_section = rendered[rendered.index("What the student DID") :]
    quiz = moments_section.index("Besvarede diagnosespørgsmålene")
    done = moments_section.index("Fuldførte mission 1")
    start = moments_section.index("Startede mission M2")
    assert quiz < done < start
    # Unlabelled pushes (open, state syncs) are not moments.
    assert [m["kind"] for m in state[moments_key(_SIM)]] == [
        f"{_SIM}.quiz-record",
        f"{_SIM}.complete",
        f"{_SIM}.mission-start",
    ]
    assert "_pushedAt" not in rendered and "_label" not in rendered


@patch("protocols.iframe_context_routes.get_session_index")
@patch("protocols.iframe_context_routes.get_session_service")
def test_moments_after_the_last_reply_are_marked_new(mock_svc, mock_index, session_service, client):
    mock_svc.return_value = session_service
    mock_index.return_value = _index()

    _demo_sequence(client)
    moments = _state_now(session_service)[moments_key(_SIM)]
    reply_at = moments[0]["at"] + 0.0001  # the tutor replied after the quiz

    rendered = render_instruction_with_iframe_context("BASE", _state_now(session_service), last_tutor_reply_at=reply_at)
    lines = rendered.splitlines()
    assert not any("NEW" in ln and "diagnosespørgsmålene" in ln for ln in lines)
    assert any("NEW" in ln and "Fuldførte mission 1" in ln for ln in lines)


@patch("protocols.iframe_context_routes.get_session_index")
@patch("protocols.iframe_context_routes.get_session_service")
def test_moments_are_bounded(mock_svc, mock_index, session_service, client):
    mock_svc.return_value = session_service
    mock_index.return_value = _index()

    for n in range(MAX_MOMENTS + 5):
        _post(client, _body("complete", _mission(), label=f"moment {n}", detail={"tekst": "x" * (DETAIL_CHAR_CAP * 2)}))

    moments = _state_now(session_service)[moments_key(_SIM)]
    assert len(moments) == MAX_MOMENTS
    assert moments[0]["label"] == "moment 5" and moments[-1]["label"] == f"moment {MAX_MOMENTS + 4}"
    assert all(len(str(m["detail"])) <= DETAIL_CHAR_CAP + 20 for m in moments)


def test_no_moments_leaves_the_block_unchanged():
    state = {f"mcp_app_context.{_SIM}.state": {"structuredContent": {"kind": "x"}, "_pushedAt": 1.0}}
    rendered = render_instruction_with_iframe_context("BASE", state)
    assert "What the student DID" not in rendered
