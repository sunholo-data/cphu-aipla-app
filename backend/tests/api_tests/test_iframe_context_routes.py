"""API tests for the iframe-context endpoint (sprint 1.25).

The endpoint lives at ``POST /api/sessions/{session_id}/iframe-context``.
It receives ``ui/update-model-context`` pushes from MCP App iframes (via
the host's ``<AppRenderer onUpdateModelContext>`` callback) and writes
the structured content into the ADK session state under a namespaced key
(``mcp_app_context.{server_id}.{tool_name}``) for the agent's NEXT turn
to reference.

Security boundary tested here (seven gates from the design doc, each
its own test class for clarity):
  * Firebase auth required (401 if missing).
  * Session must exist (404 if not).
  * Caller must be able to access the session (403 via the existing
    5-type access policy).
  * Skill backing the session must exist (403 if deleted).
  * ``serverId`` must be in ``skill.tool_configs.mcp.servers`` (403).
  * ``serverId`` must additionally be in
    ``skill.tool_configs.mcp.allow_context_writes`` (403). This is the
    NEW per-server opt-in gate — the design's central additional
    safeguard so "skill activates server" doesn't auto-grant
    "iframe writes context".
  * ``structuredContent`` ≤ 4 KB serialized (413), valid object (400).

Tests use a TestClient with mocked Firestore lookups + ADK session
service patched. No network is touched. Pattern mirrors
``test_mcp_proxy``.
"""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from auth import User, get_current_user
from auth.access_context import AccessContext
from db.models import SkillConfig
from db.models.access import AccessControl
from db.models.chat_session import ChatSessionIndex
from protocols.iframe_context_routes import router

# ---------------------------------------------------------------------------
# Test app + auth fixtures
# ---------------------------------------------------------------------------


def _make_client(uid: str = "viewer", tags: frozenset[str] = frozenset()) -> TestClient:
    user = User(uid=uid, email=f"{uid}@example.com", domain="example.com")
    ctx = AccessContext(uid=uid, email=user.email, domain=user.domain, group_tags=tags)

    test_app = FastAPI()
    test_app.include_router(router)

    @test_app.middleware("http")
    async def _inject_access(request, call_next):
        request.state.access = ctx
        return await call_next(request)

    test_app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(test_app)


def _make_no_auth_client() -> TestClient:
    """Client without auth dependency override — used to confirm 401s."""
    test_app = FastAPI()
    test_app.include_router(router)
    return TestClient(test_app)


def _make_group_client(group_id: str = "grp-1", uid: str = "anon-grp1") -> TestClient:
    """An anonymous-group student (email/domain empty, group_id set) — the only
    caller shape the 1.1.53 M2 revision-bump engages for."""
    user = User(uid=uid, email="", domain="", group_id=group_id)
    ctx = AccessContext(uid=uid, email="", domain="", group_tags=frozenset())

    test_app = FastAPI()
    test_app.include_router(router)

    @test_app.middleware("http")
    async def _inject_access(request, call_next):
        request.state.access = ctx
        return await call_next(request)

    test_app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(test_app)


def _make_index(
    session_id: str = "sess-1",
    skill_id: str = "skill-1",
    owner_uid: str = "viewer",
    ac: AccessControl | None = None,
) -> ChatSessionIndex:
    """Build a ChatSessionIndex matching the Firestore document shape."""
    now = datetime.now(UTC)
    return ChatSessionIndex(
        sessionId=session_id,
        documentIds=[],
        skillId=skill_id,
        ownerUid=owner_uid,
        accessControl=ac or AccessControl(type="public"),
        title=None,
        turnCount=0,
        firstMessageAt=now,
        lastMessageAt=now,
        archivedAt=None,
    )


def _make_skill(
    skill_id: str = "skill-1",
    owner_uid: str = "viewer",
    activated_servers: list[str] | None = None,
    context_write_servers: list[str] | None = None,
    ac: AccessControl | None = None,
) -> SkillConfig:
    """Build a SkillConfig with the relevant tool_configs.mcp branches set."""
    mcp_config: dict = {}
    if activated_servers is not None:
        mcp_config["servers"] = list(activated_servers)
    if context_write_servers is not None:
        mcp_config["allow_context_writes"] = list(context_write_servers)
    tool_configs: dict = {"mcp": mcp_config} if mcp_config else {}
    return SkillConfig(
        skillId=skill_id,
        name="test-skill",
        description="a test skill",
        ownerId=owner_uid,
        ownerEmail=f"{owner_uid}@example.com",
        accessControl=ac or AccessControl(type="public"),
        skillMetadata={"tools": ["mcp"], "toolConfigs": tool_configs},
    )


def _mock_session_service(state_after_write: dict | None = None) -> MagicMock:
    """Return a MagicMock standing in for the ADK session service.

    ``get_session`` returns a session-like object; ``append_event``
    captures the EventActions.state_delta so tests can assert on it.
    """
    session = MagicMock()
    session.state = state_after_write or {}

    svc = MagicMock()
    svc.get_session = AsyncMock(return_value=session)
    svc.append_event = AsyncMock()
    return svc


_HAPPY_BODY = {
    "serverId": "ext-apps-map",
    "toolName": "show-map",
    "structuredContent": {
        "viewUUID": "abc-123",
        "currentBounds": {"west": 11.4, "south": 48.0, "east": 11.7, "north": 48.2},
        "label": "Munich",
    },
}


# ---------------------------------------------------------------------------
# Happy path — gate 7 (size cap) inclusive
# ---------------------------------------------------------------------------


class TestHappyPath:
    @patch("protocols.iframe_context_routes.get_session_service")
    @patch("protocols.iframe_context_routes.skill_config")
    @patch("protocols.iframe_context_routes.get_session_index")
    def test_session_lookup_uses_canonical_app_name_not_skill_id(self, mock_get_index, mock_skill_module, mock_get_svc):
        """Regression for the latent bug found during sprint 2.10
        follow-up live smoke. The route was passing
        `app_name=idx.skill_id` to `session_service.get_session`, but
        ADK keys sessions under canonical `APP_NAME = "aitana_platform"`
        (set by build_agui_adk_agent). Wrong key → 404 every time →
        iframe-context POST silently broken in production. Earlier mocked
        tests passed because the MagicMock returned a session regardless
        of args. Sibling fix in a2ui_surface_action_routes.py."""
        mock_get_index.return_value = _make_index(skill_id="some-skill")
        mock_skill_module.get_skill.return_value = _make_skill(
            skill_id="some-skill",
            activated_servers=["ext-apps-map"],
            context_write_servers=["ext-apps-map"],
        )
        svc = _mock_session_service()
        mock_get_svc.return_value = svc

        client = _make_client("viewer")
        resp = client.post("/api/sessions/sess-1/iframe-context", json=_HAPPY_BODY)
        assert resp.status_code == 204, resp.text

        svc.get_session.assert_awaited_once()
        kwargs = svc.get_session.await_args.kwargs
        assert kwargs["app_name"] == "aitana_platform"
        assert kwargs["app_name"] != "some-skill"

    @patch("protocols.iframe_context_routes.get_session_service")
    @patch("protocols.iframe_context_routes.skill_config")
    @patch("protocols.iframe_context_routes.get_session_index")
    def test_session_owned_by_another_identity_is_403_not_500(self, mock_get_index, mock_skill_module, mock_get_svc):
        """Agent Engine refuses a session whose owner is someone else; the
        caller may READ it (gate 3) without owning it. Prod 2026-11-27: a
        teacher's token on an expired preview tab — 500 with a traceback."""
        mock_get_index.return_value = _make_index()
        mock_skill_module.get_skill.return_value = _make_skill(
            activated_servers=["ext-apps-map"],
            context_write_servers=["ext-apps-map"],
        )
        svc = _mock_session_service()
        svc.get_session = AsyncMock(side_effect=ValueError("Session sess-1 does not belong to user teacher-uid."))
        mock_get_svc.return_value = svc

        resp = _make_client("viewer").post("/api/sessions/sess-1/iframe-context", json=_HAPPY_BODY)
        assert resp.status_code == 403, resp.text
        svc.append_event.assert_not_awaited()

    @patch("protocols.iframe_context_routes.get_session_service")
    @patch("protocols.iframe_context_routes.skill_config")
    @patch("protocols.iframe_context_routes.get_session_index")
    def test_writes_namespaced_state_when_authorized(self, mock_get_index, mock_skill_module, mock_get_svc):
        """End-to-end happy path: authed user, accessible session, server
        activated AND opted-in, payload within size cap → 204 + state
        write to ``mcp_app_context.{server_id}.{tool_name}``."""
        mock_get_index.return_value = _make_index()
        mock_skill_module.get_skill.return_value = _make_skill(
            activated_servers=["ext-apps-map"],
            context_write_servers=["ext-apps-map"],
        )
        svc = _mock_session_service()
        mock_get_svc.return_value = svc

        client = _make_client("viewer")
        resp = client.post("/api/sessions/sess-1/iframe-context", json=_HAPPY_BODY)

        assert resp.status_code == 204, resp.text

        # Assert ADK got the state-delta write
        svc.append_event.assert_awaited_once()
        event_arg = svc.append_event.await_args.args[1]
        delta = event_arg.actions.state_delta
        assert "mcp_app_context.ext-apps-map.show-map" in delta
        written = delta["mcp_app_context.ext-apps-map.show-map"]
        assert written["structuredContent"] == _HAPPY_BODY["structuredContent"]
        assert "_pushedAt" in written  # timestamp stamped server-side

    @patch("protocols.iframe_context_routes.get_session_service")
    @patch("protocols.iframe_context_routes.skill_config")
    @patch("protocols.iframe_context_routes.get_session_index")
    def test_stores_label_for_transcript_restore(self, mock_get_index, mock_skill_module, mock_get_svc):
        """1.1.34: an optional ``label`` is persisted into the state_delta so
        the resumed transcript can re-render the interaction card."""
        mock_get_index.return_value = _make_index()
        mock_skill_module.get_skill.return_value = _make_skill(
            activated_servers=["ext-apps-map"],
            context_write_servers=["ext-apps-map"],
        )
        svc = _mock_session_service()
        mock_get_svc.return_value = svc

        body = {**_HAPPY_BODY, "label": "Sendte spoergsmaal med v0=15"}
        resp = _make_client("viewer").post("/api/sessions/sess-1/iframe-context", json=body)

        assert resp.status_code == 204, resp.text
        delta = svc.append_event.await_args.args[1].actions.state_delta
        written = delta["mcp_app_context.ext-apps-map.show-map"]
        assert written["_label"] == "Sendte spoergsmaal med v0=15"

    @patch("protocols.iframe_context_routes.get_session_service")
    @patch("protocols.iframe_context_routes.skill_config")
    @patch("protocols.iframe_context_routes.get_session_index")
    def test_empty_payload_is_no_op(self, mock_get_index, mock_skill_module, mock_get_svc):
        """Iframes that fire ``ui/update-model-context`` with no
        structured content (e.g. a bug or a no-op clear) should NOT
        produce empty state writes — keeps the namespaced state tidy."""
        mock_get_index.return_value = _make_index()
        mock_skill_module.get_skill.return_value = _make_skill(
            activated_servers=["ext-apps-map"],
            context_write_servers=["ext-apps-map"],
        )
        svc = _mock_session_service()
        mock_get_svc.return_value = svc

        client = _make_client("viewer")
        resp = client.post(
            "/api/sessions/sess-1/iframe-context",
            json={
                "serverId": "ext-apps-map",
                "toolName": "show-map",
                "structuredContent": None,
                "content": None,
            },
        )

        assert resp.status_code == 204, resp.text
        # No append_event fired because the payload was empty.
        svc.append_event.assert_not_awaited()

    @patch("protocols.iframe_context_routes.get_session_service")
    @patch("protocols.iframe_context_routes.skill_config")
    @patch("protocols.iframe_context_routes.get_session_index")
    def test_idempotent_overwrite(self, mock_get_index, mock_skill_module, mock_get_svc):
        """Posting twice for the same (server, tool) should produce two
        writes — second overwrites the first under the same namespaced
        key. We assert the namespaced key stays the same so the agent
        always sees the latest iframe state, not history."""
        mock_get_index.return_value = _make_index()
        mock_skill_module.get_skill.return_value = _make_skill(
            activated_servers=["ext-apps-map"],
            context_write_servers=["ext-apps-map"],
        )
        svc = _mock_session_service()
        mock_get_svc.return_value = svc

        client = _make_client("viewer")
        for _ in range(2):
            resp = client.post("/api/sessions/sess-1/iframe-context", json=_HAPPY_BODY)
            assert resp.status_code == 204, resp.text

        assert svc.append_event.await_count == 2
        deltas = [call.args[1].actions.state_delta for call in svc.append_event.await_args_list]
        assert all("mcp_app_context.ext-apps-map.show-map" in d for d in deltas)

    @patch("protocols.iframe_context_routes.get_session_service")
    @patch("protocols.iframe_context_routes.skill_config")
    @patch("protocols.iframe_context_routes.get_session_index")
    def test_multiple_servers_get_separate_namespaces(self, mock_get_index, mock_skill_module, mock_get_svc):
        """If two different servers are activated AND opted-in, each one's
        push lands under its own namespace and neither overwrites the
        other (keys differ on the server_id segment)."""
        mock_get_index.return_value = _make_index()
        mock_skill_module.get_skill.return_value = _make_skill(
            activated_servers=["server-a", "server-b"],
            context_write_servers=["server-a", "server-b"],
        )
        svc = _mock_session_service()
        mock_get_svc.return_value = svc

        client = _make_client("viewer")
        for srv in ("server-a", "server-b"):
            resp = client.post(
                "/api/sessions/sess-1/iframe-context",
                json={
                    "serverId": srv,
                    "toolName": "tool-x",
                    "structuredContent": {"who": srv},
                },
            )
            assert resp.status_code == 204, resp.text

        keys_written = [
            next(iter(call.args[1].actions.state_delta.keys())) for call in svc.append_event.await_args_list
        ]
        assert "mcp_app_context.server-a.tool-x" in keys_written
        assert "mcp_app_context.server-b.tool-x" in keys_written


# ---------------------------------------------------------------------------
# Auth + access boundary
# ---------------------------------------------------------------------------


class TestAuthAndAccess:
    def test_rejects_401_when_unauthenticated(self):
        """Without a Firebase JWT the route must reject before lookup."""
        client = _make_no_auth_client()
        resp = client.post("/api/sessions/sess-1/iframe-context", json=_HAPPY_BODY)
        assert resp.status_code in (401, 403, 422)

    @patch("protocols.iframe_context_routes.get_session_index")
    def test_returns_404_when_session_unknown(self, mock_get_index):
        mock_get_index.return_value = None
        client = _make_client("viewer")
        resp = client.post("/api/sessions/missing/iframe-context", json=_HAPPY_BODY)
        assert resp.status_code == 404

    @patch("protocols.iframe_context_routes.get_session_index")
    def test_returns_403_when_no_session_access(self, mock_get_index):
        """Caller is not the owner AND access policy denies (private
        session, public skill not enough — session-level access policy
        gates the write)."""
        mock_get_index.return_value = _make_index(
            owner_uid="someone-else",
            ac=AccessControl(type="private"),
        )
        client = _make_client("viewer")
        resp = client.post("/api/sessions/sess-1/iframe-context", json=_HAPPY_BODY)
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# Skill activation gate (5)
# ---------------------------------------------------------------------------


class TestSkillActivationGate:
    @patch("protocols.iframe_context_routes.skill_config")
    @patch("protocols.iframe_context_routes.get_session_index")
    def test_returns_403_when_skill_deleted(self, mock_get_index, mock_skill_module):
        """Session points at a skill_id that no longer exists in
        Firestore (deleted between session creation and this push)."""
        mock_get_index.return_value = _make_index()
        mock_skill_module.get_skill.return_value = None

        client = _make_client("viewer")
        resp = client.post("/api/sessions/sess-1/iframe-context", json=_HAPPY_BODY)
        assert resp.status_code == 403

    @patch("protocols.iframe_context_routes.skill_config")
    @patch("protocols.iframe_context_routes.get_session_index")
    def test_returns_403_when_server_not_activated(self, mock_get_index, mock_skill_module):
        """Skill exists but doesn't activate the server the iframe
        claims to be from. Closes the "iframe pretends to be from a
        server the skill doesn't use" attack."""
        mock_get_index.return_value = _make_index()
        mock_skill_module.get_skill.return_value = _make_skill(
            activated_servers=["other-server"],
            context_write_servers=["other-server"],
        )

        client = _make_client("viewer")
        resp = client.post("/api/sessions/sess-1/iframe-context", json=_HAPPY_BODY)
        assert resp.status_code == 403
        assert "ext-apps-map" in resp.text

    @patch("protocols.iframe_context_routes.skill_config")
    @patch("protocols.iframe_context_routes.get_session_index")
    def test_returns_403_when_skill_has_no_mcp_config(self, mock_get_index, mock_skill_module):
        """Skill doesn't even use MCP — empty tool_configs.mcp. ``ext-apps-map``
        is NOT a catalogued artefact, so the artefact bypass doesn't apply."""
        mock_get_index.return_value = _make_index()
        mock_skill_module.get_skill.return_value = _make_skill()  # no MCP config

        client = _make_client("viewer")
        resp = client.post("/api/sessions/sess-1/iframe-context", json=_HAPPY_BODY)
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# Artefact-catalogue bypass (USR-1) — a vetted catalogue artefact hosted by an
# activity authorizes its OWN context-writes, independent of the session
# skill's mcp.servers. This is what makes a sim (e.g. boldkast) attached to a
# concept-dialogue activity (whose skill declares no servers) talk to the tutor.
# ---------------------------------------------------------------------------


class TestArtefactCatalogueBypass:
    @patch("protocols.iframe_context_routes.get_session_service")
    @patch("protocols.iframe_context_routes.skill_config")
    @patch("protocols.iframe_context_routes.get_session_index")
    def test_known_artefact_writes_context_on_skill_with_no_mcp_config(
        self, mock_get_index, mock_skill_module, mock_get_svc
    ):
        """Regression: the Kastebevægelse bug. A concept-dialogue activity hosts
        the ``boldkast`` artefact; the skill declares NO mcp.servers, so the
        skill-allowlist gate would 403 the artefact's context-writes and the
        tutor would never see the sim state. The artefact is a vetted catalogue
        entry, so its push must be authorized → 204 + namespaced state write."""
        mock_get_index.return_value = _make_index(skill_id="concept-dialogue")
        # No mcp config at all — exactly like the real concept-dialogue skill.
        mock_skill_module.get_skill.return_value = _make_skill(skill_id="concept-dialogue")
        svc = _mock_session_service()
        mock_get_svc.return_value = svc

        body = {
            "serverId": "boldkast",  # a real catalogued artefact id
            "toolName": "snapshot",
            "structuredContent": {"v0": 15, "angle": 40, "g": 9.8},
        }
        client = _make_client("viewer")
        resp = client.post("/api/sessions/sess-1/iframe-context", json=body)
        assert resp.status_code == 204, resp.text

        svc.append_event.assert_awaited_once()
        delta = svc.append_event.await_args.args[1].actions.state_delta
        assert "mcp_app_context.boldkast.snapshot" in delta

    @patch("protocols.iframe_context_routes.get_session_service")
    @patch("protocols.iframe_context_routes.skill_config")
    @patch("protocols.iframe_context_routes.get_session_index")
    @pytest.mark.parametrize("server", ["progress", "table", "calculator", "chart", "writing"])
    def test_first_party_workspace_element_writes_on_skill_with_no_mcp_config(
        self, mock_get_index, mock_skill_module, mock_get_svc, server
    ):
        """A first-party workspace element (the checklist's 'progress', the data
        table, the calculator) reports student interaction on a concept-dialogue
        activity whose skill declares no servers. These are our OWN UI, trusted
        like artefacts → 204, not 403."""
        mock_get_index.return_value = _make_index(skill_id="concept-dialogue")
        mock_skill_module.get_skill.return_value = _make_skill(skill_id="concept-dialogue")
        svc = _mock_session_service()
        mock_get_svc.return_value = svc

        body = {"serverId": server, "toolName": "state", "structuredContent": {"done": ["a"]}}
        client = _make_client("viewer")
        resp = client.post("/api/sessions/sess-1/iframe-context", json=body)
        assert resp.status_code == 204, resp.text
        delta = svc.append_event.await_args.args[1].actions.state_delta
        assert f"mcp_app_context.{server}.state" in delta

    @patch("protocols.iframe_context_routes.skill_config")
    @patch("protocols.iframe_context_routes.get_session_index")
    def test_unknown_server_still_rejected_on_skill_with_no_mcp_config(self, mock_get_index, mock_skill_module):
        """The bypass is bounded to the artefact catalogue + first-party element
        set: a server that is neither activated by the skill, a known artefact,
        NOR a workspace element is still 403."""
        mock_get_index.return_value = _make_index()
        mock_skill_module.get_skill.return_value = _make_skill()  # no MCP config
        body = {**_HAPPY_BODY, "serverId": "not-an-artefact-nor-a-server"}

        client = _make_client("viewer")
        resp = client.post("/api/sessions/sess-1/iframe-context", json=body)
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# Lazy ADK-session create — a workbench event arriving before the agent's first
# run (e.g. a sim touched right after a resume) finds the index but no ADK
# session. Instead of 404-dropping the student's state, the route creates it.
# ---------------------------------------------------------------------------


class TestLazyAdkSessionCreate:
    @patch("protocols.iframe_context_routes.get_session_service")
    @patch("protocols.iframe_context_routes.skill_config")
    @patch("protocols.iframe_context_routes.get_session_index")
    def test_missing_adk_session_is_lazy_created_then_written(self, mock_get_index, mock_skill_module, mock_get_svc):
        mock_get_index.return_value = _make_index()
        mock_skill_module.get_skill.return_value = _make_skill(
            activated_servers=["ext-apps-map"], context_write_servers=["ext-apps-map"]
        )
        created = MagicMock()
        created.state = {}
        svc = MagicMock()
        svc.get_session = AsyncMock(return_value=None)  # ADK session missing
        svc.create_session = AsyncMock(return_value=created)
        svc.append_event = AsyncMock()
        mock_get_svc.return_value = svc

        client = _make_client("viewer")
        resp = client.post("/api/sessions/sess-1/iframe-context", json=_HAPPY_BODY)
        assert resp.status_code == 204, resp.text
        svc.create_session.assert_awaited_once()
        svc.append_event.assert_awaited_once()

    @patch("protocols.iframe_context_routes.get_session_service")
    @patch("protocols.iframe_context_routes.skill_config")
    @patch("protocols.iframe_context_routes.get_session_index")
    def test_lazy_create_race_falls_back_to_reread(self, mock_get_index, mock_skill_module, mock_get_svc):
        """If create collides with the agent's concurrent create, re-read and use
        the now-present session — no 404, no double-create error to the client."""
        mock_get_index.return_value = _make_index()
        mock_skill_module.get_skill.return_value = _make_skill(
            activated_servers=["ext-apps-map"], context_write_servers=["ext-apps-map"]
        )
        recovered = MagicMock()
        recovered.state = {}
        svc = MagicMock()
        svc.get_session = AsyncMock(side_effect=[None, recovered])  # miss, then found on re-read
        svc.create_session = AsyncMock(side_effect=RuntimeError("Session already exists"))
        svc.append_event = AsyncMock()
        mock_get_svc.return_value = svc

        client = _make_client("viewer")
        resp = client.post("/api/sessions/sess-1/iframe-context", json=_HAPPY_BODY)
        assert resp.status_code == 204, resp.text
        svc.append_event.assert_awaited_once()

    @patch("protocols.iframe_context_routes.get_session_service")
    @patch("protocols.iframe_context_routes.skill_config")
    @patch("protocols.iframe_context_routes.get_session_index")
    def test_still_404_when_unrecoverable(self, mock_get_index, mock_skill_module, mock_get_svc):
        """Create fails AND re-read still finds nothing → the original 404 stands
        (the agent's run will recover it)."""
        mock_get_index.return_value = _make_index()
        mock_skill_module.get_skill.return_value = _make_skill(
            activated_servers=["ext-apps-map"], context_write_servers=["ext-apps-map"]
        )
        svc = MagicMock()
        svc.get_session = AsyncMock(return_value=None)
        svc.create_session = AsyncMock(side_effect=RuntimeError("nope"))
        svc.append_event = AsyncMock()
        mock_get_svc.return_value = svc

        client = _make_client("viewer")
        resp = client.post("/api/sessions/sess-1/iframe-context", json=_HAPPY_BODY)
        assert resp.status_code == 404
        svc.append_event.assert_not_awaited()


# ---------------------------------------------------------------------------
# Per-server context-write opt-in gate (6) — the NEW gate this design adds
# ---------------------------------------------------------------------------


class TestContextWriteOptInGate:
    @patch("protocols.iframe_context_routes.skill_config")
    @patch("protocols.iframe_context_routes.get_session_index")
    def test_returns_403_when_server_activated_but_not_opted_in(self, mock_get_index, mock_skill_module):
        """The crucial gate: skill DOES activate the server (so the
        agent can call its tools), but does NOT opt the server into
        context-writes. Push must be rejected — distinct trust grants."""
        mock_get_index.return_value = _make_index()
        mock_skill_module.get_skill.return_value = _make_skill(
            activated_servers=["ext-apps-map"],
            context_write_servers=[],  # explicit empty allowlist
        )

        client = _make_client("viewer")
        resp = client.post("/api/sessions/sess-1/iframe-context", json=_HAPPY_BODY)
        assert resp.status_code == 403
        assert "allow_context_writes" in resp.text

    @patch("protocols.iframe_context_routes.skill_config")
    @patch("protocols.iframe_context_routes.get_session_index")
    def test_returns_403_when_allowlist_field_absent(self, mock_get_index, mock_skill_module):
        """Default behaviour: no ``allow_context_writes`` field at all
        means feature is OFF for this server (default-deny). Skills
        must explicitly opt in."""
        mock_get_index.return_value = _make_index()
        mock_skill_module.get_skill.return_value = _make_skill(
            activated_servers=["ext-apps-map"],
            # context_write_servers omitted entirely
        )

        client = _make_client("viewer")
        resp = client.post("/api/sessions/sess-1/iframe-context", json=_HAPPY_BODY)
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# Schema + size validation (7)
# ---------------------------------------------------------------------------


class TestSchemaAndSize:
    @patch("protocols.iframe_context_routes.skill_config")
    @patch("protocols.iframe_context_routes.get_session_index")
    def test_returns_413_when_structured_content_oversized(self, mock_get_index, mock_skill_module):
        """A 5 KB structuredContent must be rejected (cap is 4 KB)."""
        mock_get_index.return_value = _make_index()
        mock_skill_module.get_skill.return_value = _make_skill(
            activated_servers=["ext-apps-map"],
            context_write_servers=["ext-apps-map"],
        )

        big_payload = {"data": "x" * 5000}  # ~5 KB serialized
        client = _make_client("viewer")
        resp = client.post(
            "/api/sessions/sess-1/iframe-context",
            json={
                "serverId": "ext-apps-map",
                "toolName": "show-map",
                "structuredContent": big_payload,
            },
        )
        assert resp.status_code == 413

    def test_returns_422_when_structured_content_is_string(self):
        """Schema violation: structuredContent must be an object/null,
        not a string (Pydantic's job; FastAPI returns 422)."""
        client = _make_client("viewer")
        resp = client.post(
            "/api/sessions/sess-1/iframe-context",
            json={
                "serverId": "ext-apps-map",
                "toolName": "show-map",
                "structuredContent": "not an object",
            },
        )
        assert resp.status_code == 422

    def test_returns_422_when_server_id_missing(self):
        client = _make_client("viewer")
        resp = client.post(
            "/api/sessions/sess-1/iframe-context",
            json={"toolName": "show-map", "structuredContent": {}},
        )
        assert resp.status_code == 422

    def test_returns_422_when_unknown_field_present(self):
        """``extra: forbid`` on the Pydantic model should reject
        unexpected fields (defends against client typos + future
        forward-compat surprises that the host hasn't audited)."""
        client = _make_client("viewer")
        resp = client.post(
            "/api/sessions/sess-1/iframe-context",
            json={
                "serverId": "ext-apps-map",
                "toolName": "show-map",
                "structuredContent": {},
                "evilExtraField": "anything",
            },
        )
        assert resp.status_code == 422


# ---------------------------------------------------------------------------
# 1.1.45 M5 — document interaction telemetry (POST /{id}/doc-event)
# ---------------------------------------------------------------------------


class TestDocEvent:
    """Observational research capture; never touches context or the proactive gate."""

    def test_logs_a_workbench_event(self):
        idx = _make_index()  # public → viewer can access
        with (
            patch("protocols.iframe_context_routes.get_session_index", return_value=idx),
            patch("observability.chat_log.emit_workbench_event") as emit,
        ):
            resp = _make_client(uid="viewer").post(
                "/api/sessions/sess-1/doc-event",
                json={"kind": "document.open", "docId": "d1", "detail": {"title": "Worksheet"}},
            )
        assert resp.status_code == 204
        emit.assert_called_once()
        kw = emit.call_args.kwargs
        assert kw["server"] == "documents"
        assert kw["tool"] == "document.open"
        assert kw["field"] == "d1"
        assert kw["session_id"] == "sess-1"

    def test_image_event_uses_material_id(self):
        idx = _make_index()
        with (
            patch("protocols.iframe_context_routes.get_session_index", return_value=idx),
            patch("observability.chat_log.emit_workbench_event") as emit,
        ):
            resp = _make_client(uid="viewer").post(
                "/api/sessions/sess-1/doc-event",
                json={"kind": "image.fullscreen", "materialId": "img-1"},
            )
        assert resp.status_code == 204
        assert emit.call_args.kwargs["field"] == "img-1"

    def test_unknown_session_404(self):
        with patch("protocols.iframe_context_routes.get_session_index", return_value=None):
            resp = _make_client().post("/api/sessions/nope/doc-event", json={"kind": "image.zoom"})
        assert resp.status_code == 404

    def test_no_access_403(self):
        idx = _make_index(owner_uid="other", ac=AccessControl(type="private"))
        with patch("protocols.iframe_context_routes.get_session_index", return_value=idx):
            resp = _make_client(uid="viewer").post(
                "/api/sessions/sess-1/doc-event", json={"kind": "document.open", "docId": "d1"}
            )
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# 1.1.53 M2 — a "shared with the tutor" push (labelled) bumps the group's turn
# revision so a groupmate's device refetches and sees the trust card live.
# ---------------------------------------------------------------------------


class TestGroupRevisionBumpM2:
    @patch("db.group_sessions.bump_turn_revision_for_session")
    @patch("protocols.iframe_context_routes.get_session_service")
    @patch("protocols.iframe_context_routes.skill_config")
    @patch("protocols.iframe_context_routes.get_session_index")
    def test_labelled_group_push_bumps_revision(self, mock_get_index, mock_skill_module, mock_get_svc, mock_bump):
        mock_get_index.return_value = _make_index()
        mock_skill_module.get_skill.return_value = _make_skill(
            activated_servers=["ext-apps-map"], context_write_servers=["ext-apps-map"]
        )
        mock_get_svc.return_value = _mock_session_service()

        body = {**_HAPPY_BODY, "label": "Sendte spoergsmaal med v0=15"}
        resp = _make_group_client("grp-1").post("/api/sessions/sess-1/iframe-context", json=body)

        assert resp.status_code == 204, resp.text
        mock_bump.assert_called_once_with("grp-1", "sess-1")

    @patch("db.group_sessions.bump_turn_revision_for_session")
    @patch("protocols.iframe_context_routes.get_session_service")
    @patch("protocols.iframe_context_routes.skill_config")
    @patch("protocols.iframe_context_routes.get_session_index")
    def test_unlabelled_group_push_does_not_bump(self, mock_get_index, mock_skill_module, mock_get_svc, mock_bump):
        """A silent state push (no label — a slider drag) must NOT bump: only
        card-worthy 'shared with the tutor' moments sync, to avoid needless refetches."""
        mock_get_index.return_value = _make_index()
        mock_skill_module.get_skill.return_value = _make_skill(
            activated_servers=["ext-apps-map"], context_write_servers=["ext-apps-map"]
        )
        mock_get_svc.return_value = _mock_session_service()

        resp = _make_group_client("grp-1").post("/api/sessions/sess-1/iframe-context", json=_HAPPY_BODY)

        assert resp.status_code == 204, resp.text
        mock_bump.assert_not_called()

    @patch("db.group_sessions.bump_turn_revision_for_session")
    @patch("protocols.iframe_context_routes.get_session_service")
    @patch("protocols.iframe_context_routes.skill_config")
    @patch("protocols.iframe_context_routes.get_session_index")
    def test_non_group_push_does_not_bump(self, mock_get_index, mock_skill_module, mock_get_svc, mock_bump):
        """A teacher/individual caller (no group_id) never bumps — no shared session."""
        mock_get_index.return_value = _make_index()
        mock_skill_module.get_skill.return_value = _make_skill(
            activated_servers=["ext-apps-map"], context_write_servers=["ext-apps-map"]
        )
        mock_get_svc.return_value = _mock_session_service()

        body = {**_HAPPY_BODY, "label": "Sendte spoergsmaal med v0=15"}
        resp = _make_client("viewer").post("/api/sessions/sess-1/iframe-context", json=body)

        assert resp.status_code == 204, resp.text
        mock_bump.assert_not_called()


# ---------------------------------------------------------------------------
# 1.1.136 M0 — every workbench event says what it was: activity, class, and the
# trust-card label. `logLabel` names a per-commit push that is NOT a card moment
# (a table cell) without storing `_label` or bumping the revision.
# ---------------------------------------------------------------------------


def _make_tagged_group_client(tags: frozenset[str]) -> TestClient:
    user = User(uid="anon-grp1", email="", domain="", group_id="grp-1", group_tags=tags)
    ctx = AccessContext(uid="anon-grp1", email="", domain="", group_tags=tags)

    test_app = FastAPI()
    test_app.include_router(router)

    @test_app.middleware("http")
    async def _inject_access(request, call_next):
        request.state.access = ctx
        return await call_next(request)

    test_app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(test_app)


class TestWorkbenchEventSaysWhatItWasM0:
    @patch("db.group_sessions.bump_turn_revision_for_session")
    @patch("protocols.iframe_context_routes.get_session_service")
    @patch("protocols.iframe_context_routes.skill_config")
    @patch("protocols.iframe_context_routes.get_session_index")
    def test_card_label_activity_and_class_reach_the_event(
        self, mock_get_index, mock_skill_module, mock_get_svc, mock_bump
    ):
        mock_get_index.return_value = _make_index()
        mock_skill_module.get_skill.return_value = _make_skill()
        mock_get_svc.return_value = _mock_session_service()
        body = {
            "serverId": "calculator",
            "toolName": "state",
            "structuredContent": {"calculators": []},
            "label": "Calculated v = 3.4",
            "activityId": "act-7",
        }
        with patch("observability.chat_log.emit_workbench_event") as emit:
            resp = _make_tagged_group_client(frozenset({"class:teacher-1:cls-9"})).post(
                "/api/sessions/sess-1/iframe-context", json=body
            )
        assert resp.status_code == 204, resp.text
        kw = emit.call_args.kwargs
        assert kw["label"] == "Calculated v = 3.4"
        assert kw["activity_id"] == "act-7"
        # From the VERIFIED group tags, never from the request.
        assert kw["class_id"] == "cls-9"

    @patch("db.group_sessions.bump_turn_revision_for_session")
    @patch("protocols.iframe_context_routes.get_session_service")
    @patch("protocols.iframe_context_routes.skill_config")
    @patch("protocols.iframe_context_routes.get_session_index")
    def test_log_label_is_logged_but_not_a_card(self, mock_get_index, mock_skill_module, mock_get_svc, mock_bump):
        """A per-cell table push is labelled for review WITHOUT becoming a card:
        no `_label` (the transcript restore would render one card per cell) and
        no revision bump (a groupmate refetch per cell)."""
        mock_get_index.return_value = _make_index()
        mock_skill_module.get_skill.return_value = _make_skill()
        svc = _mock_session_service()
        mock_get_svc.return_value = svc
        body = {
            "serverId": "table",
            "toolName": "state",
            "structuredContent": {"tables": []},
            "logLabel": "Data table shared with the tutor (3 cells)",
        }
        with patch("observability.chat_log.emit_workbench_event") as emit:
            resp = _make_group_client("grp-1").post("/api/sessions/sess-1/iframe-context", json=body)
        assert resp.status_code == 204, resp.text
        assert emit.call_args.kwargs["label"] == "Data table shared with the tutor (3 cells)"
        assert emit.call_args.kwargs["class_id"] is None
        event = svc.append_event.call_args.args[1]
        assert "_label" not in event.actions.state_delta["mcp_app_context.table.state"]
        mock_bump.assert_not_called()
