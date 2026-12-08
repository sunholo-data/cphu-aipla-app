"""Host endpoint for MCP App ``ui/update-model-context`` pushes.

Architecture (sprint 1.25, design doc
docs/design/v6.1.0/mcp-app-update-model-context.md):

The MCP Apps spec defines TWO iframe→host RPC channels — sprint 1.7 wired
the first (``ui/message`` → synthetic chat turns); this module wires the
second. When an MCP App iframe (e.g. the Cesium globe in
ext-apps/map-server) finishes positioning its view, it sends
``ui/update-model-context`` over the bridge with structured content
describing the current iframe state (view UUID, current bounds, label).
The frontend ``<AppRenderer onUpdateModelContext>`` callback POSTs that
content here; we validate, gate, and write it into the ADK session state
under a namespaced key (``mcp_app_context.{server_id}.{tool_name}``) so
the agent's NEXT turn can reference what's currently on screen.

Without this endpoint the iframe receives ``MCP error -32601: No handler
for method`` from the host bridge — non-fatal but pollutes the console
and leaves the agent blind to iframe state, which collapses the
multi-turn workshop demo ("now zoom to its old town" → confused).

Auth + access boundary (seven gates):
  1. Firebase JWT required (``get_current_user``).
  2. Session must exist (``_require_session`` → 404).
  3. Caller must be able to access the session (the existing 5-type
     access policy ``request.state.access.can_access``).
  4. Caller must own or have access to the skill the session belongs to
     (mirrors ``mcp_proxy._user_can_use_server`` shape).
  5. ``serverId`` must be in ``skill.tool_configs.mcp.servers`` (you
     can only push context for a server your skill activates).
  6. ``serverId`` must additionally be in
     ``skill.tool_configs.mcp.allow_context_writes`` (NEW — per-server
     opt-in, defaults to empty = feature off for that server). The
     extra gate exists so a skill that activates a server for tool use
     doesn't automatically also let the iframe write into the agent's
     context — those are distinct trust grants.
  7. ``structuredContent`` must be a JSON object ≤ 4096 bytes
     serialized. Larger or wrong-typed: 413/400.

Threat model (see design doc Conflict Justifications):
  * The endpoint receives JSON from a trusted host context (the host's
    own React handler) which got it from a sandboxed iframe via
    postMessage. The iframe origin is checked at three boundaries
    upstream (sandbox referrer, sandbox→host postMessage origin,
    host→sandbox postMessage origin). This endpoint adds the auth +
    skill-access + per-server opt-in checks.
  * The merged content goes into a NAMESPACED key
    (``mcp_app_context.{server_id}.{tool_name}``); the agent prompt
    template references this namespace explicitly with framing prose
    so the model treats it as iframe-state data, not user
    instructions. Stops malicious iframe content from poisoning
    arbitrary session keys.
  * 4 KB cap on serialized ``structuredContent`` prevents context
    flooding.

Errors:
  * 400 — schema mismatch (e.g. structuredContent not a dict)
  * 401 — missing/invalid Firebase JWT (handled upstream)
  * 403 — any of the four allowlist/access gates failed
  * 404 — session_id not in the index
  * 413 — structuredContent serialized > 4 KB
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from google.adk.events import Event, EventActions
from pydantic import BaseModel, Field

from adk.agui import APP_NAME
from adk.session import get_session_service
from auth import User, get_current_user
from db.chat_sessions import get_session_index
from db.models.chat_session import ChatSessionIndex
from skills import skill_config

log = logging.getLogger(__name__)

router = APIRouter(prefix="/api/sessions", tags=["iframe-context"])

# Hard cap on structuredContent size in serialized JSON bytes. 4 KB is
# generous for typical iframe state (view UUIDs + bounds + label) and
# tight enough to make context flooding uneconomical. Tune later if a
# real widget needs more.
_MAX_STRUCTURED_CONTENT_BYTES = 4096

# Session-state key namespace where iframe pushes land. The agent prompt
# template references this namespace explicitly so the model has framing
# context that this is iframe-supplied state, not user instructions.
_STATE_KEY_NAMESPACE = "mcp_app_context"

# First-party AIPLA workspace-element surfaces that report student interaction
# to the tutor (the checklist → "progress", the data table, the calculator).
# These are our OWN React components rendering teacher-authored activity content
# — not external MCP servers and not sandboxed artefacts — so, like a catalogue
# artefact, their membership in this fixed set IS their authorization to write
# context, independent of which skill the activity runs. Without this a checklist
# or table on a concept-dialogue activity (whose skill declares no mcp.servers)
# would 403 and the tutor would never see the student's progress.
# First-party workspace elements: OUR OWN UI, trusted like a catalogued artefact,
# so they may write agent context on a skill that declares no MCP servers.
#
# This set is one half of a two-sided registration — the other half is the
# frontend's `useSimSnapshotPush(sessionId, "<id>")` call. `writing` was missing
# here from the day the element shipped, so every autosave 403'd and the student's
# text never reached the tutor, silently: the "delt med vejlederen" card still
# appeared, because the card is dispatched client-side. Found in the 2026-08-21
# pilot logs. `tests/unit/test_element_server_parity.py` now reads the frontend
# source and fails if the two halves ever diverge again.
#
# An entry nothing currently pushes (`chart`) is harmless and deliberate.
_WORKSPACE_ELEMENT_SERVERS = frozenset({"progress", "table", "calculator", "chart", "writing"})


class IframeContextRequest(BaseModel):
    """The body of ``POST /api/sessions/{id}/iframe-context``."""

    server_id: str = Field(alias="serverId", min_length=1, max_length=128)
    tool_name: str = Field(alias="toolName", min_length=1, max_length=128)
    # ``structuredContent`` mirrors the ``ui/update-model-context``
    # spec param of the same name. ``content`` is its multi-block
    # cousin (text/image/etc) — we accept the field for forward-compat
    # but don't currently merge it into state (most iframes use
    # structuredContent in practice; if a widget needs content blocks
    # we can extend the merge logic without a wire change).
    structured_content: dict[str, Any] | None = Field(default=None, alias="structuredContent")
    content: list[Any] | None = Field(default=None)
    # 1.1.34: the human-readable card label the client already computes for the
    # live human-tool-use card ("Sendte spørgsmål med v₀=15, θ=40"). Stored on
    # the persisted state_delta so the resumed transcript can re-render the card
    # without re-deriving per-sim label text server-side. Optional + capped.
    label: str | None = Field(default=None, max_length=200)
    # 1.1.136 M0 — the review label for a push that is NOT a card moment. A data
    # table pushes on every cell commit but shows ONE debounced card per editing
    # burst; putting the card label on every per-cell push would (a) bump the
    # group's turn revision per cell and (b) restore one card per cell on reload,
    # because `_label` is what the transcript restore renders. So a per-commit
    # push says what it was here instead: logged to BigQuery for the review
    # timeline, never stored as `_label`, never bumps. `label` wins when both.
    log_label: str | None = Field(default=None, alias="logLabel", max_length=200)
    # 1.1.136 M0 — the activity the element belongs to, so a workbench row can be
    # joined to its activity. Telemetry only: it selects nothing and grants
    # nothing (the session gates below already decided the write), so a client
    # that sends a wrong id costs a wrong column, not access.
    activity_id: str | None = Field(default=None, alias="activityId", max_length=128)

    model_config = {"populate_by_name": True, "extra": "forbid"}


def _require_session(session_id: str) -> ChatSessionIndex:
    idx = get_session_index(session_id)
    if idx is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return idx


def _enforce_skill_allowlists(
    skill_id: str,
    server_id: str,
    user: User,
) -> None:
    """Enforce gates 5 + 6: the skill must activate the server AND must
    explicitly opt the server into context-writes. Two distinct checks
    so that "skill uses this server's tools" doesn't automatically grant
    "iframe from this server can write to the agent's context".
    """
    skill = skill_config.get_skill(skill_id)
    if skill is None:
        log.info(
            "iframe_context: skill not found uid=%s skill_id=%s session deleted?",
            user.uid,
            skill_id,
        )
        raise HTTPException(status_code=403, detail="Access denied")

    # Artefact model (1.1.41 / USR-1): a sim is a VETTED CATALOGUE ARTEFACT hosted by
    # the ACTIVITY, not an MCP server declared on the skill. A concept-dialogue activity
    # hosting the `boldkast` artefact runs the concept skill (which declares no
    # mcp.servers), so the skill-based allowlist below would wrongly 403 the artefact's
    # context writes — the workbench would emit but the tutor would never see the sim
    # state. A catalogued artefact is vetted (ADR-013: sandboxed, CSP, size-capped) and
    # is only ever rendered when an activity hosts it, so the artefact's catalogue
    # membership IS its authorization to write context. The skill-server allowlist below
    # still governs genuine MCP servers (not in the artefact catalogue).
    from artefacts.loader import is_known_artefact

    if is_known_artefact(server_id) or server_id in _WORKSPACE_ELEMENT_SERVERS:
        return

    mcp_config = (skill.skill_metadata.tool_configs or {}).get("mcp") or {}
    activated_servers = mcp_config.get("servers") or []
    if server_id not in activated_servers:
        log.info(
            "iframe_context: server not in skill activation uid=%s skill_id=%s server=%s",
            user.uid,
            skill_id,
            server_id,
        )
        raise HTTPException(
            status_code=403,
            detail=f"MCP server '{server_id}' is not activated for this skill",
        )

    context_write_allowed = mcp_config.get("allow_context_writes") or []
    if server_id not in context_write_allowed:
        log.info(
            "iframe_context: server not in allow_context_writes uid=%s skill_id=%s server=%s",
            user.uid,
            skill_id,
            server_id,
        )
        raise HTTPException(
            status_code=403,
            detail=(
                f"MCP server '{server_id}' is not opted into context writes "
                f"for this skill (set tool_configs.mcp.allow_context_writes)"
            ),
        )


def _enforce_size_cap(structured_content: dict[str, Any] | None) -> str:
    """Gate 7: serialize structured_content and reject if it's larger
    than the cap. Returns the serialized bytes count for logging."""
    if structured_content is None:
        return "0"
    try:
        serialized = json.dumps(structured_content, default=str)
    except (TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=400,
            detail=f"structuredContent is not JSON-serializable: {exc}",
        ) from exc
    size = len(serialized.encode("utf-8"))
    if size > _MAX_STRUCTURED_CONTENT_BYTES:
        raise HTTPException(
            status_code=413,
            detail=(f"structuredContent is {size} bytes; max is {_MAX_STRUCTURED_CONTENT_BYTES}"),
        )
    return str(size)


def _ledger_delta(body: IframeContextRequest, session: Any, user: User) -> dict[str, Any] | None:
    """1.1.155 M3 — fold this push into the sim's ledger, for a built-in sim
    that declares ``record:``. Returns the state delta, or None.

    The latest-value key is written exactly as before; the ledger sits beside it
    so the tutor keeps every reading instead of only the last push. The language
    is resolved ONCE, when the ledger is created, from the activity the client
    names (telemetry-grade: it only picks label language) and otherwise from the
    sim's own catalogue language. Never raises — a ledger failure must not cost
    the push.
    """
    try:
        from adk.sim_ledger import append, ledger_key
        from artefacts.loader import builtin_artefact

        meta = builtin_artefact(body.server_id)
        if meta is None or meta.record is None or not isinstance(body.structured_content, dict):
            return None
        key = ledger_key(body.server_id)
        existing = (getattr(session, "state", None) or {}).get(key)
        lang = meta.language
        if not existing and body.activity_id:
            try:
                from adk.teacher_focus import resolve_active_config

                cfg = resolve_active_config(body.activity_id, group_tags=getattr(user, "group_tags", None))
                lang = getattr(cfg, "language", None) or lang
            except Exception:
                log.info("iframe_context: activity language unreadable for ledger; using %s", lang)
        return {key: append(existing, body.structured_content, meta.record, at=time.time(), lang=lang)}
    except Exception:
        log.warning("iframe_context: sim ledger append failed (push kept)", exc_info=True)
        return None


@router.post("/{session_id}/iframe-context", status_code=204)
async def post_iframe_context(
    session_id: str,
    body: IframeContextRequest,
    request: Request,
    user: User = Depends(get_current_user),  # noqa: B008
) -> None:
    """Receive an iframe ``ui/update-model-context`` push and write it
    into the session's ADK state under
    ``mcp_app_context.{server_id}.{tool_name}``.

    See module docstring for the auth + allowlist + size contract.
    """
    # Gate 2: session exists
    idx = _require_session(session_id)

    # 1.1.167 M2: a group may write only to its own conversation. Check group
    # ownership before general access so any foreign group always gets the
    # typed `session_not_yours` 403 before Agent Engine is touched.
    if user.group_id and idx.group_code and idx.group_code != user.group_id:
        log.info(
            "iframe_context: session not owned by group uid=%s group=%s owner_group=%s session_id=%s",
            user.uid,
            user.group_id,
            idx.group_code,
            session_id,
        )
        raise HTTPException(
            status_code=403,
            detail={"error": "session_not_yours", "session_id": session_id},
        )

    # Gate 3: caller can access the session (same 5-type policy as the
    # existing GET /sessions/{id} endpoint)
    ctx = request.state.access
    if not ctx.can_access(idx):
        log.info(
            "iframe_context: access denied uid=%s session_id=%s skill_id=%s",
            user.uid,
            session_id,
            idx.skill_id,
        )
        raise HTTPException(status_code=403, detail="Access denied")

    # Gates 5 + 6: server is activated + opted into context-writes
    _enforce_skill_allowlists(idx.skill_id, body.server_id, user)

    # Gate 7: size cap
    size_bytes = _enforce_size_cap(body.structured_content)

    # If both content blocks were absent treat as a no-op rather than
    # writing an empty object — keeps state tidy for buggy senders.
    if body.structured_content is None and not body.content:
        log.info(
            "iframe_context: empty payload, no-op uid=%s session=%s server=%s tool=%s",
            user.uid,
            session_id,
            body.server_id,
            body.tool_name,
        )
        return None

    # Build the namespaced state key. Two-level namespace
    # (server_id.tool_name) so multiple tools from the same server can
    # each push their own latest state without overwriting each other.
    state_key = f"{_STATE_KEY_NAMESPACE}.{body.server_id}.{body.tool_name}"
    state_value: dict[str, Any] = {}
    if body.structured_content is not None:
        state_value["structuredContent"] = body.structured_content
    if body.content:
        state_value["content"] = body.content
    if body.label:
        # Stored for transcript restore (1.1.34); not merged into the agent
        # prompt — iframe-context content is namespaced data, never instruction.
        state_value["_label"] = body.label
    state_value["_pushedAt"] = time.time()

    # Write via ADK's append_event(state_delta) pattern — same as
    # ag_ui_adk's session_manager.update_session_state. We use author
    # "user" (not "system") because ADK's _find_agent_to_run logs a
    # warning for "system" author events.
    # ADK sessions are keyed by ("aitana_platform", user_id, session_id) —
    # build_agui_adk_agent passes the canonical APP_NAME, NOT the skill_id.
    # (Latent bug fixed 2026-05-18: lookups under skill_id always returned
    # None in production; mocked tests didn't catch it. The 7-gate session-
    # index check above already proves the caller's authority; this is
    # purely the storage key.)
    session_service = get_session_service()
    try:
        session = await session_service.get_session(
            app_name=APP_NAME,
            user_id=user.uid,
            session_id=session_id,
        )
    except ValueError as exc:
        # Reading a session (gate 3) is wider than writing into it: a class's
        # teacher may read a group's conversation but is not its owner. Agent
        # Engine refuses the write with "Session … does not belong to user …",
        # which used to surface as a 500 (prod 2026-11-19 and 2026-11-27: a
        # "Try as student" tab pushing into a conversation that belonged to a
        # different preview group, then into one after its own code ran out).
        if "does not belong to user" not in str(exc):
            raise
        log.info(
            "iframe_context: session owned by another identity uid=%s session_id=%s",
            user.uid,
            session_id,
        )
        raise HTTPException(status_code=403, detail="This conversation belongs to another sign-in") from None
    if session is None:
        # Index exists but the ADK session is missing — typically a workbench
        # event that arrived BEFORE the agent's first run created the session
        # (a sim touched right after a resume, before the student typed). Lazy-
        # create under the canonical triple (mirrors session_bootstrap) so the
        # student's state reaches the tutor instead of 404-dropping until the
        # first chat turn. Idempotent: a concurrent create (the agent's run)
        # collides benignly — re-read and use the now-present session.
        try:
            session = await session_service.create_session(
                app_name=APP_NAME,
                user_id=user.uid,
                session_id=session_id,
            )
            log.info(
                "iframe_context: lazy-created missing ADK session uid=%s session=%s skill=%s",
                user.uid,
                session_id,
                idx.skill_id,
            )
        except Exception as exc:
            log.info(
                "iframe_context: lazy create_session raced uid=%s session=%s exc=%s",
                user.uid,
                session_id,
                exc,
            )
            session = await session_service.get_session(
                app_name=APP_NAME,
                user_id=user.uid,
                session_id=session_id,
            )
    if session is None:
        log.info(
            "iframe_context: ADK session unrecoverable uid=%s session_id=%s "
            "skill_id=%s (index exists, ADK session missing after lazy-create)",
            user.uid,
            session_id,
            idx.skill_id,
        )
        raise HTTPException(status_code=404, detail="Session backend not found")

    state_delta: dict[str, Any] = {state_key: state_value}
    ledger = _ledger_delta(body, session, user)
    if ledger is not None:
        state_delta.update(ledger)
    if body.label:
        # A card moment ("shared with the AI") also goes on a short list beside
        # the latest-value key, so the NEXT push cannot erase it (2026-12-07: a
        # mission answer was overwritten by the next mission's start 1.5 s later).
        from adk.sim_moments import append as append_moment
        from adk.sim_moments import moments_key

        mkey = moments_key(body.server_id)
        state_delta[mkey] = append_moment(
            (getattr(session, "state", None) or {}).get(mkey),
            label=body.label,
            structured_content=body.structured_content,
            at=state_value["_pushedAt"],
        )
    actions = EventActions(state_delta=state_delta)
    event = Event(
        invocation_id=f"iframe_context_{int(time.time() * 1000)}",
        author="user",
        actions=actions,
        timestamp=time.time(),
    )
    await session_service.append_event(session, event)

    # Chat-log pipeline (1.2): record this workbench interaction. Keyed by
    # the anonymous group only (skipped for non-anon/teacher sessions); never
    # raises. Replaces the old mcp_app_context.* key-count heuristic for
    # sim_run_count with an exact per-event row.
    from observability.chat_log import emit_workbench_event, group_code_from_owner_uid

    # Prefer the real display code from the JWT (user.group_id) — the synthetic
    # uid strips hyphens, so deriving from owner_uid would key by the wrong code.
    group_id = user.group_id or group_code_from_owner_uid(idx.owner_uid)
    if user.group_id:
        # 1.1.161 — the live label counts a sim run, a table or a sheet pushed
        # to the tutor as work. Students only: a teacher preview is not a group.
        from db.group_work import kind_for_server, touch_work

        kind = kind_for_server(body.server_id)
        if kind:
            touch_work(user.group_id, kind)
    if group_id:
        sc = body.structured_content or {}
        field = (sc.get("changed") if isinstance(sc, dict) else None) or body.tool_name
        value = sc.get("value") if (isinstance(sc, dict) and "value" in sc) else (sc or body.content)
        # 1.1.136 M0 — say what the event was. The class comes from the
        # student's VERIFIED group tags (no I/O, no request field); the activity
        # from the client, as telemetry. The label is the trust-card text the
        # student saw, so researcher and student read the same record.
        from adk.teacher_focus import class_id_from_group_tags

        emit_workbench_event(
            group_id=group_id,
            session_id=session_id,
            skill_id=idx.skill_id,
            server=body.server_id,
            tool=body.tool_name,
            field=field,
            value=value,
            activity_id=body.activity_id or None,
            class_id=class_id_from_group_tags(getattr(user, "group_tags", None)),
            label=body.label or body.log_label or None,
        )

        # 1.1.53 M2 — when this push is a "shared with the tutor" moment (it
        # carries a human-readable card label), bump the group's turn revision so
        # a groupmate's device refetches and the trust card appears live. Only
        # card-worthy shares bump (a labelled push); silent slider-drag state
        # pushes don't, to avoid needless refetches. Best-effort — a failure here
        # must never break the workbench push (the card still syncs on the next
        # chat turn's bump).
        if user.group_id and body.label:
            try:
                from db.group_sessions import bump_turn_revision_for_session

                bump_turn_revision_for_session(user.group_id, session_id)
            except Exception as exc:
                # Non-fatal awareness sync — the card still syncs on the next turn.
                log.warning("iframe_context: revision bump failed session=%s err=%s", session_id, exc)

    log.info(
        "iframe_context: write uid=%s session=%s skill=%s server=%s tool=%s bytes=%s",
        user.uid,
        session_id,
        idx.skill_id,
        body.server_id,
        body.tool_name,
        size_bytes,
    )
    return None


class DocEventRequest(BaseModel):
    """A student document/image interaction (1.1.45 M5)."""

    kind: str = Field(min_length=1, max_length=64)  # document.open | image.fullscreen | document.page | …
    doc_id: str = Field(default="", alias="docId", max_length=200)
    material_id: str = Field(default="", alias="materialId", max_length=64)
    detail: Any = None

    model_config = {"populate_by_name": True}


@router.post("/{session_id}/doc-event", status_code=204)
async def post_doc_event(
    session_id: str,
    body: DocEventRequest,
    request: Request,
    user: User = Depends(get_current_user),  # noqa: B008
) -> None:
    """Capture a student's document/image interaction (open, page-turn, zoom,
    fullscreen) as a **research** workbench event (1.1.45 M5).

    OBSERVATIONAL ONLY: logged to ``aipla_workbench_event`` for research; it is
    NOT written into the tutor's context and is NOT a proactive trigger — whether
    such events should ever provoke an AI response (the *reactability ranking*) is
    a separate design doc. Telemetry must never break the UI, so failures are
    swallowed; only the session-access gate can reject (403/404)."""
    idx = _require_session(session_id)
    ctx = request.state.access
    if not ctx.can_access(idx):
        raise HTTPException(status_code=403, detail="Access denied")

    from observability.chat_log import emit_workbench_event

    emit_workbench_event(
        group_id=getattr(user, "group_id", "") or "",
        session_id=session_id,
        skill_id=idx.skill_id,
        server="documents",
        tool=body.kind,
        field=body.material_id or body.doc_id,
        value=body.detail if body.detail is not None else "",
    )
    return None


__all__ = ["router"]
