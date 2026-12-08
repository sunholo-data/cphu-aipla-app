"""Skill request processor — orchestrates a single user turn.

Replaces v5's `process_assistant_request()` with an ADK-native flow:

  1. Look up the skill config; 404 if missing *or* not visible to the caller
     (existence leak prevented).
  2. Build a per-user LlmAgent via `adk.agent.create_agent_with_thinking`.
     The heuristic router picks `fast` vs `thinking` from the user message.
  3. Wrap the agent with `ag_ui_adk.ADKAgent`, using the shared singleton
     session service from `adk.session.get_session_service()` so sessions
     persist across requests within the same process.
  4. Construct an AG-UI `RunAgentInput` and yield each translated event
     as a dict.

Deliberately kept thin — the SSE endpoint owns auth, response shaping,
and header handling; this module just produces the event stream.
"""

from __future__ import annotations

import logging
import re
import uuid
from collections.abc import AsyncGenerator
from typing import Any

from ag_ui.core import RunAgentInput, UserMessage
from google.genai.errors import ClientError

from adk.agent import _HeuristicRouter, create_agent_with_thinking
from adk.agui import build_agui_adk_agent, stream_agui_events
from adk.model_errors import ModelTurnError
from adk.session import get_session_service
from auth.access_context import AccessContext
from auth.firebase_auth import User
from auth.spend_authority import resolve_spend_authority
from budget import BudgetExceededError
from db.group_sessions import (
    acquire_turn_lock,
    bump_turn_revision,
    count_present_devices,
    release_turn_lock,
    scope_key,
)
from skills.skill_config import get_skill

logger = logging.getLogger(__name__)

_session_service = get_session_service()


class SkillNotFoundError(Exception):
    """Raised when a skill is missing OR not visible to the caller.

    The streaming endpoint collapses both cases into a 404 to avoid
    leaking skill existence to users who cannot see them.
    """

    def __init__(self, skill_id: str) -> None:
        super().__init__(f"Skill not found: {skill_id!r}")
        self.skill_id = skill_id


class TurnLockedError(Exception):
    """Raised when a group's shared session already has a turn in flight (1.1.53
    M0). Another member of the group is mid-conversation with the tutor; this
    turn must wait. The student streaming route collapses it into HTTP 409 so the
    frontend can show the queued state; background callers (proactive) skip.
    """

    def __init__(self, group_id: str) -> None:
        super().__init__(f"Turn already in flight for group: {group_id!r}")
        self.group_id = group_id


class SessionScopeMismatchError(Exception):
    """Raised when a group turn names a ``threadId`` whose session belongs to a
    DIFFERENT activity of the group (1.1.145 M3).

    Every session the group ever opened is readable and writable under its one
    synthetic uid, so without this a shared ``?session=`` URL (or a stale tab)
    could write one activity's conversation from another's page (H4). The
    streaming route collapses it into HTTP 422 — distinct from the 409 the
    turn-lock uses, which the client treats as "wait and resend".
    """

    def __init__(self, session_id: str, expected: str, found: str) -> None:
        super().__init__(f"Session {session_id!r} belongs to {found!r}, not {expected!r}")
        self.session_id = session_id
        self.expected = expected
        self.found = found


class SessionNotYoursError(Exception):
    """Raised when a group caller writes to a session owned by another group (1.1.167 M2).

    The streaming route collapses it into HTTP 403 ``{"error": "session_not_yours"}``
    before Agent Engine is touched, so a preview or stale tab never silently collides
    on another group's conversation.
    """

    def __init__(self, session_id: str, expected_group: str, found_group: str) -> None:
        super().__init__(
            f"Session {session_id!r} belongs to group {found_group!r}, not {expected_group!r}"
        )
        self.session_id = session_id
        self.expected_group = expected_group
        self.found_group = found_group


def _assert_session_owned_by_group(session_id: str, group_id: str) -> None:
    """Refuse a group turn on a session owned by a different group (1.1.167 M2).

    Sessions without a recorded ``group_code`` pass; a read failure also passes
    loudly so a Firestore blip does not lock out a student's turn.
    """
    from db.chat_sessions import get_session_index

    try:
        idx = get_session_index(session_id)
    except Exception as exc:
        logger.warning(
            "session ownership check could not read %s (allowing): %s", session_id, exc
        )
        return
    if idx is None or not idx.group_code:
        return
    if idx.group_code != group_id:
        raise SessionNotYoursError(
            session_id, expected_group=group_id, found_group=idx.group_code
        )


def _assert_session_in_scope(session_id: str, scope: str) -> None:
    """Refuse a group turn on a session created for another activity (M3).

    Sessions created before M3 carry no ``activityId`` and pass — there is
    nothing to compare. A read failure also passes, loudly: refusing a student's
    turn because Firestore blinked is worse than the cross-activity write this
    guards, and ``_ensure_session_index`` reads the same row a moment later.
    """
    from db.chat_sessions import get_session_index

    try:
        idx = get_session_index(session_id)
    except Exception as exc:
        logger.warning("session scope check could not read %s (allowing): %s", session_id, exc)
        return
    if idx is None or not idx.activity_id:
        return
    if idx.activity_id != scope:
        raise SessionScopeMismatchError(session_id, expected=scope, found=idx.activity_id)


class SpendNotAuthorisedError(Exception):
    """Raised when the caller's access tier does not authorise a live model turn
    (ACCESS-1 M1).

    Distinct from ``TurnLockedError`` (wait and retry) and ``SkillNotFoundError``
    (you cannot see this): this one means "you can see it, you may not pay for
    it". The streaming route collapses it into HTTP 402 so the frontend renders
    the access nudge rather than an error.

    Carries ``billing_identity`` so the caller can name the paying party in logs
    without re-resolving it.
    """

    def __init__(self, tier: str, reason: str, billing_identity: str | None = None) -> None:
        super().__init__(f"Spend not authorised for tier {tier!r} ({reason})")
        self.tier = tier
        self.reason = reason
        self.billing_identity = billing_identity


async def _stream_recorded_demo_turn(
    *,
    user: User,
    session_id: str | None,
    activity_id: str | None,
) -> AsyncGenerator[dict, None]:
    """Replay one recorded assistant turn for a visitor (ACCESS-1 M2).

    Turn index comes from how many assistant messages the session already
    holds, so a visitor walks forward through the recording as they type. Past
    the end of the recording — or on an activity with no recording — the replay
    source emits an honest card plus the access nudge, never a fabricated
    answer.
    """
    from onboarding.demo_transcripts import get_transcript
    from skills.replay_source import stream_recorded_demo

    transcript = get_transcript(activity_id or "")
    turn_index = _recorded_turns_so_far(session_id)

    async for event in stream_recorded_demo(
        transcript=transcript,
        turn_index=turn_index,
        thread_id=session_id or uuid.uuid4().hex,
        include_preamble=turn_index == 0,
    ):
        yield event


#: In-process count of replayed turns per session. Deliberately NOT persisted:
#: a recorded demo is a browsing experience, not state worth a Firestore write,
#: and losing the position on a container recycle costs a visitor a repeated
#: preamble at worst.
_replay_progress: dict[str, int] = {}


def _recorded_turns_so_far(session_id: str | None) -> int:
    """How many recorded turns this session has already played, then increment."""
    key = session_id or "anonymous"
    seen = _replay_progress.get(key, 0)
    _replay_progress[key] = seen + 1
    # Bound the memo so a long-lived container cannot accumulate sessions
    # without limit. 5k visitors' positions is a few hundred KB.
    if len(_replay_progress) > 5000:
        _replay_progress.clear()
    return seen


def reset_replay_progress() -> None:
    """Test helper — clears the per-session replay position."""
    _replay_progress.clear()


def _message_text(message: str | list[dict[str, Any]]) -> str:
    """Flatten a turn's message content to plain text for the thinking router
    and logs. A multimodal turn (1.1.7) is an AG-UI ``InputContent[]`` list;
    we keep only the text parts. Image parts carry no text and are ignored
    here — they reach the model as native ADK image Parts via ag_ui_adk."""
    if isinstance(message, str):
        return message
    texts: list[str] = []
    for item in message:
        if isinstance(item, dict) and item.get("type") == "text" and item.get("text"):
            texts.append(str(item["text"]))
    return "\n".join(texts)


async def process_skill_request(
    skill_id: str,
    user: User,
    access: AccessContext,
    session_id: str | None,
    message: str | list[dict[str, Any]],
    document_ids: list[str] | None = None,
    resumed_session: bool = False,
    a2ui_surface_state: dict[str, Any] | None = None,
    activity_id: str | None = None,
    allow_recorded_demo: bool = False,
    student_language: str | None = None,
) -> AsyncGenerator[dict, None]:
    """Public entry — wrap one skill turn with the group turn-lock (1.1.53 M0).

    For an anonymous-group student (``user.group_id`` set), the group shares ONE
    ADK session, so a turn already in flight for this ``(group, activity)`` must
    not start a second parallel run. We acquire a best-effort per-group lock
    before the turn and release it when the stream finishes; a contended acquire
    raises ``TurnLockedError`` (→ 409 for the student route, skip for background
    callers). Teachers and other individual-session callers (no ``group_id``)
    bypass the lock entirely — there's no contention on a session only they use.

    Delegates to ``_run_skill_turn`` for the actual work; see its docstring.

    Raises:
        SkillNotFoundError: when the skill is missing or not readable.
        TurnLockedError: when the group already has a turn in flight.
    """
    # ACCESS-1 M1/M2: the spend gate, before anything expensive and before the
    # turn lock (no point serialising a turn we are about to refuse). This is
    # the single chokepoint for ALL four agent entry points — the AG-UI stream,
    # /greet, proactive-event-check, and the MCP/channel invokers — so a new
    # entry point inherits the gate by construction rather than by remembering.
    authority = resolve_spend_authority(user)
    if not authority.can_spend:
        logger.info(
            "skill.spend_denied skill=%s uid=%s tier=%s reason=%s replay=%s",
            skill_id,
            user.uid,
            authority.tier,
            authority.reason,
            allow_recorded_demo,
        )
        if not allow_recorded_demo:
            # Callers that cannot render a conversation (proactive checks, MCP,
            # channels) get the refusal to handle as they see fit.
            raise SpendNotAuthorisedError(authority.tier, authority.reason, authority.billing_identity)

        # M2: a visitor on a chat surface watches a RECORDING instead of being
        # refused. Same AG-UI event shape, no model behind it — see
        # skills/replay_source.py for why this is a second event source rather
        # than a second transport, and for the honesty properties that make
        # canned content acceptable here at all.
        async for event in _stream_recorded_demo_turn(
            user=user,
            session_id=session_id,
            activity_id=activity_id,
        ):
            yield event
        return

    group_id = user.group_id or None
    lock_token: str | None = None
    # 1.1.145 M3 — the (group, scope) every shared-session doc is keyed by: the
    # act- id, or the skill id for a legacy lesson. Never the group-level doc, so
    # two legacy lessons on one code no longer share a lock or a revision.
    scope: str | None = scope_key(activity_id, skill_id) if group_id else None
    devices_present = 0
    if group_id and scope is not None:
        if session_id:
            _assert_session_owned_by_group(session_id, group_id)
            _assert_session_in_scope(session_id, scope)
        lock_token = uuid.uuid4().hex
        if not acquire_turn_lock(group_id, lock_token, activity_id=scope):
            raise TurnLockedError(group_id)
        # 1.1.145 — how many screens share this conversation right now, so the
        # tutor can say so truthfully. Prompt-only: NOT written to the research
        # log (D3 / M4 is gated on JB). Best-effort — a failed read reads as
        # "not shared", which is today's prompt.
        try:
            devices_present = count_present_devices(group_id, activity_id=scope)
        except Exception as exc:
            logger.warning("presence count failed for group turn (prompt omits it): %s", exc)
    try:
        async for event in _run_skill_turn(
            skill_id=skill_id,
            user=user,
            access=access,
            session_id=session_id,
            message=message,
            document_ids=document_ids,
            resumed_session=resumed_session,
            a2ui_surface_state=a2ui_surface_state,
            activity_id=activity_id,
            student_language=student_language,
            session_scope=scope,
            devices_present=devices_present,
        ):
            yield event
    finally:
        if group_id and lock_token is not None:
            # 1.1.53 M1 — the turn is done: bump the group's revision so the other
            # devices' pulse sees a new turn and refetches, THEN drop the lock. A
            # bump failure must not block the release (the TTL is the backstop).
            try:
                bump_turn_revision(group_id, activity_id=scope)
            finally:
                release_turn_lock(group_id, lock_token, activity_id=scope)


async def _run_skill_turn(
    skill_id: str,
    user: User,
    access: AccessContext,
    session_id: str | None,
    message: str | list[dict[str, Any]],
    document_ids: list[str] | None = None,
    resumed_session: bool = False,
    a2ui_surface_state: dict[str, Any] | None = None,
    activity_id: str | None = None,
    student_language: str | None = None,
    session_scope: str | None = None,
    devices_present: int = 0,
) -> AsyncGenerator[dict, None]:
    """Yield AG-UI events for one turn of `skill_id`.

    Args:
        skill_id: The skill to invoke.
        user: Authenticated caller (used for permission closures).
        access: Per-request access context for the skill-visibility check.
        session_id: Existing thread ID to resume, or None to start fresh.
        message: The user's message for this turn — a plain string, OR a native
            AG-UI multimodal ``InputContent[]`` list (text parts + image parts)
            when the turn carries photos (1.1.7). The list is handed straight to
            ``UserMessage(content=…)``; ag_ui_adk converts each image part to an
            ADK ``Part(inline_data=…)`` that persists in session history and is
            replayed every turn — no side-channel, no custom injector, retention
            for free. Documents (docx/pdf/…) do NOT come here — they route
            through the docparse upload pipeline as ``document_ids``.
        document_ids: Optional Firestore document IDs the user wants in
            context for this turn. The before_agent_callback loads each
            document's blocks as a separate session artifact so the AI
            can read all of them. Re-sending the same ids next turn is
            cheap — the loader skips ids it has already loaded.
        resumed_session: True when the user reached this chat by clicking
            a conversation thread from the per-document Conversations
            panel. Triggers eager doc injection in the LLM request so
            the agent doesn't have to discover the doc via
            ``load_artifacts``. Fresh chats stay on the standard flow.
        a2ui_surface_state: Optional per-turn snapshot of every active
            A2UI surface's data model, as captured by the frontend's
            ``readA2uiSurfaceState`` helper at sendMessage time. Shape:
            ``{surfaceId: {catalogId, dataModel}}``. Seeded into
            ``initial_state["a2ui_surface_state"]`` so the
            ``wrap_with_a2ui_surface_context`` InstructionProvider can
            inject it into the agent's prompt. None when no surfaces
            are active (the common case before any A2UI render).

    Raises:
        SkillNotFoundError: when the skill is missing or not readable.
    """
    skill = get_skill(skill_id)
    if skill is None or not access.can_access_skill(skill):
        raise SkillNotFoundError(skill_id)

    # B1 (chat-history-fixes v6.1.0): synchronously create the session-index
    # row in Firestore *before* the SSE stream opens. The previous home for
    # this write was the ADK before_agent_callback, which fires inside the
    # async agent run — so a user reload between POST returning and the
    # callback completing 404'd on GET /api/sessions/{id}. Doing it here
    # closes the race window. The callback is now idempotent: it observes
    # the existing row and short-circuits.
    thread_id = session_id or f"thread-{uuid.uuid4().hex[:12]}"
    _ensure_session_index(thread_id, skill_id, user.uid, document_ids, user.group_id or None, activity_id=session_scope)

    message_text = _message_text(message)
    # ALS-1 M0: the student opened a specific activity (an act- id from the lesson
    # card); thread it so the agent injects THAT activity's teacher-focus. None
    # (every legacy caller) falls back to the skill id inside the factory.
    agent_or_router = create_agent_with_thinking(
        skill,
        user,
        activity_id=activity_id,
        student_language=student_language,
        devices_present=devices_present,
    )
    if isinstance(agent_or_router, _HeuristicRouter):
        agent = agent_or_router.pick_agent(message_text)
        routing_choice = "thinking" if agent is agent_or_router.thinking else "fast"
        logger.info("skill=%s routing=%s", skill_id, routing_choice)
    else:
        agent = agent_or_router
        routing_choice = "single"

    # Stash the resolved model + routing on the per-request LatencyTracker
    # so the structured ttft log line and any LATENCY_REPORT event can
    # surface them. Off mode short-circuits inside set_model.
    from observability.timing import STAGE_AGENT_FACTORY_DONE, get_current_tracker

    # TTFT mark: agent factory has finished. The gap from
    # session_index_done → agent_factory_done isolates pure factory cost
    # (model resolve + tool resolve + sub-agent build + planner) from the
    # downstream ag_ui_adk wrap + ADK runner setup that follows.
    # See docs/design/v6.1.0/ttft-optimization.md M1.
    get_current_tracker().mark(STAGE_AGENT_FACTORY_DONE)

    model_used = ""
    raw_model = getattr(agent, "model", None)
    if isinstance(raw_model, str):
        model_used = raw_model
    elif raw_model is not None:
        model_used = getattr(raw_model, "model", "") or str(raw_model)
    get_current_tracker().set_model(model_used, routing_choice)

    # Thread user.uid through so ag_ui_adk creates the Vertex session under
    # the same uid Firestore stores as owner_uid. Without this, ag_ui_adk's
    # default extractor uses f"thread_user_{thread_id}" — divergence point
    # documented in docs/design/v6.1.0/chat-history-deep-fixes-2.md (1.15).
    agui_agent = build_agui_adk_agent(agent, user_id=user.uid, session_service=_session_service)

    initial_state: dict[str, Any] = {}
    if document_ids:
        # NOTE: bare ``document_ids`` round-trips on the AG-UI wire because
        # ag_ui_adk emits it in STATE_SNAPSHOT. We considered ``temp:`` prefix
        # to suppress the round-trip, but ag_ui_adk applies wire state via
        # ``update_session_state`` → ``append_event`` → ADK's
        # ``_trim_temp_delta_state``, which strips temp keys *before*
        # persistence; ag_ui_adk then re-fetches the session via ``get_session``
        # so the temp value (only on a transient copy) is gone before the
        # runner starts. Temp prefix is for in-invocation callback writes, not
        # wire inputs. The bug is mitigated at the parser layer instead:
        # ``_extract_document_ids`` reads forwardedProps first and ignores the
        # round-tripped state value (see fast_api_app.py:298).
        initial_state["document_ids"] = list(document_ids)
    if resumed_session:
        # Session-scoped flag (never ``app:`` — that prefix is application-
        # global in ADK, shared by every user and session; see
        # adk/callbacks/session.py). Nothing reads it today.
        from adk.callbacks.document import _STATE_RESUMED_SESSION

        initial_state[_STATE_RESUMED_SESSION] = True
    if a2ui_surface_state:
        # Sprint 2.10 — per-turn snapshot of every active A2UI surface's
        # dataModel + catalogId. The wrap_with_a2ui_surface_context
        # InstructionProvider reads this from ctx.state on the next
        # agent turn and injects the values into the system prompt
        # under the `a2ui_surface_context.{surfaceId}` namespace.
        # Empty/None bypasses (the snapshot is omitted for skills that
        # haven't rendered any A2UI yet — InstructionProvider is a
        # no-op when state has neither this key nor namespaced action
        # writes).
        initial_state["a2ui_surface_state"] = a2ui_surface_state
    run_input = RunAgentInput(
        threadId=thread_id,
        runId=f"run-{uuid.uuid4().hex[:8]}",
        state=initial_state,
        messages=[
            UserMessage(
                id=f"msg-{uuid.uuid4().hex[:8]}",
                role="user",
                content=message,
            )
        ],
        tools=[],
        context=[],
        forwardedProps={},
    )

    try:
        async for event in stream_agui_events(agui_agent, run_input):
            yield _scrub_background_error(event, skill_id)
    except BudgetExceededError as exc:
        # Sprint 2.12 — the budget enforcer's before_model callback
        # refused the turn (cohort over cap). Translate to a typed
        # AG-UI RUN_ERROR carrying the decision's message + retry-after
        # so the frontend BudgetBanner can render a countdown. The
        # `code` field follows the existing VERTEX_AUTH_FAILED pattern;
        # `retry_after_seconds` rides as a passthrough field (the
        # RunErrorEventSchema is passthrough — extras survive).
        decision = exc.decision
        logger.warning(
            "skill=%s budget exceeded: identity_value=opaque retry_after=%ss",
            skill_id,
            decision.retry_after_seconds,
        )
        yield {
            "type": "RUN_ERROR",
            "message": decision.message or "Budget exceeded.",
            "code": "BUDGET_EXCEEDED",
            "retry_after_seconds": decision.retry_after_seconds,
            # 1.1.108 — lets the banner speak the activity's language.
            "reason": decision.reason,
        }
    except ModelTurnError as exc:
        # 1.1.142 — `adk/resilient_llm.py` retried and failed over and still
        # could not answer (or the model died AFTER the student saw text, where
        # a retry would duplicate it). The original provider error rides as
        # `__cause__`; a ClientError keeps its existing translation so a 429
        # still reads as QUOTA_EXHAUSTED, everything else gets the typed code.
        cause = exc.__cause__
        if isinstance(cause, ClientError):
            message, code = _translate_client_error(cause)
        else:
            message, code = _translate_model_turn_error(exc)
        logger.error("skill=%s model turn failed: %s", skill_id, exc)
        yield {"type": "RUN_ERROR", "message": message, "code": code}
    except ClientError as exc:
        # Vertex AI / Gemini API failures bubble up as ClientError. Translate
        # to an AG-UI RUN_ERROR event so the chat UI can render an actionable
        # banner instead of a frozen stream. The most common cause in dev is
        # ADC quota_project drift surfaced as 401 CREDENTIALS_MISSING.
        message, code = _translate_client_error(exc)
        logger.error("skill=%s upstream API error: %s", skill_id, exc)
        yield {"type": "RUN_ERROR", "message": message, "code": code}


def _ensure_session_index(
    thread_id: str,
    skill_id: str,
    owner_uid: str,
    document_ids: list[str] | None,
    group_code: str | None = None,
    *,
    activity_id: str | None = None,
) -> None:
    """Synchronously create the chat_sessions/{thread_id} row if absent,
    and ArrayUnion this turn's document_ids onto it whether or not the
    row already existed.

    See B1 in docs/design/v6.1.0/chat-history-fixes.md for the original
    race-fix that motivated the synchronous create. The doc-id ArrayUnion
    on every turn is the "stranded session" fix: a session that lands
    with ``documentIds=[]`` (e.g. user typed before opening a tab, or
    reloaded onto a 404'd session_id) would otherwise stay invisible
    from every per-doc Conversations panel — ``list_sessions_for_document``
    uses Firestore ``array_contains``, which skips empty lists. The
    async loader's own ``add_session_documents`` only fires after a
    successful artifact load and only on flush turns, so depending on
    it leaves a window where the user has clearly attached a doc to
    the chat but the doc panel shows "No conversations yet". Reified
    by ``test_session_index_document_ids_grow_when_doc_added_after_empty_first_turn``.

    Failures are logged and swallowed — the after_agent_callback still
    runs as a fallback flusher.
    """
    from db.chat_sessions import (
        add_session_documents,
        create_session_index,
        get_session_index,
    )

    try:
        existing = get_session_index(thread_id)
    except Exception as exc:
        logger.warning("session-index existence check failed for %s: %s", thread_id, exc)
        return

    docs = list(document_ids) if document_ids else []

    if existing is None:
        anchor_doc_id = docs[0] if docs else None
        access_control = _derive_initial_access_control(anchor_doc_id)
        try:
            create_session_index(
                session_id=thread_id,
                skill_id=skill_id,
                owner_uid=owner_uid,
                access_control=access_control,
                document_ids=docs,
                group_code=group_code,
                activity_id=activity_id,
            )
            logger.info("chat_sessions/%s index created synchronously (owner=%s)", thread_id, owner_uid)
        except Exception as exc:
            logger.warning("synchronous session-index write failed for %s: %s", thread_id, exc)
        return

    # Row already exists. ArrayUnion the current turn's docs so a
    # session created with empty docs (turn 1 typed before opening a
    # tab) still shows up under the doc's panel as soon as the user
    # attaches one — without waiting for the async loader's own
    # add_session_documents call which only fires on flush turns.
    if docs:
        try:
            add_session_documents(thread_id, docs)
        except Exception as exc:
            logger.warning(
                "synchronous documentIds union failed for %s: %s",
                thread_id,
                exc,
            )


def _derive_initial_access_control(document_id: str | None):
    """Resolve initial access_control for a new session row from its anchor doc.

    Mirrors ``adk.callbacks._derive_access_control`` but kept local to this
    module to avoid importing private helpers across package boundaries.
    """
    from db.models.access import AccessControl

    if not document_id:
        return AccessControl(type="private")
    try:
        from db.firestore import get_document

        doc = get_document("parsed_documents", document_id)
        if doc and "accessControl" in doc:
            ac_data = doc["accessControl"]
            if isinstance(ac_data, dict):
                return AccessControl.model_validate(ac_data)
    except Exception as exc:
        logger.warning("could not derive access_control for new session: %s", exc)
    return AccessControl(type="private")


#: ag_ui_adk's code for an exception it caught inside its own background runner.
_AGUI_BACKGROUND_ERROR = "BACKGROUND_EXECUTION_ERROR"

# `ModelTurnError.__str__` — "model turn failed on <model>: <CODE> (<provider text>)".
_MODEL_TURN_FAILED_RE = re.compile(r"^model turn failed on \S+: ([A-Z_]+) \(")


def _scrub_background_error(event: Any, skill_id: str) -> Any:
    """Replace the raw exception text in ag_ui_adk's own RUN_ERROR (1.1.142).

    ag_ui_adk catches runner exceptions itself and emits
    ``RUN_ERROR{code: BACKGROUND_EXECUTION_ERROR, message: str(exc)}`` — so the
    ``except ModelTurnError`` branch below rarely sees the exception, and the
    wire carried ``model turn failed on gemini-…: MODEL_UNAVAILABLE (500
    INTERNAL …)`` or any other provider text. The chat UI renders by ``code``
    (``classifyRunError`` → ``error_agentError``), so a student never READ it,
    but it is one devtools tab away and is not ours to send. The raw text stays
    in the server log; the wire gets the same Danish line and typed code as the
    ``ModelTurnError`` branch when the text is one, else a neutral line.
    """
    if not isinstance(event, dict) or event.get("type") != "RUN_ERROR":
        return event
    if event.get("code") != _AGUI_BACKGROUND_ERROR:
        return event
    raw = str(event.get("message") or "")
    logger.error("skill=%s background execution error: %s", skill_id, raw)
    match = _MODEL_TURN_FAILED_RE.match(raw)
    if match:
        return {
            **event,
            "message": "Vejlederen svarer ikke lige nu. Prøv igen om et øjeblik.",
            "code": match.group(1),
        }
    return {**event, "message": "Vejlederen løb ind i en fejl. Prøv igen."}


def _translate_model_turn_error(exc: ModelTurnError) -> tuple[str, str]:
    """Map a non-ClientError ``ModelTurnError`` (5xx, a stall, an unknown
    failure) to a (user_message, error_code) pair. Student-facing Danish for
    the same reason as the 429 branch of ``_translate_client_error``: this is
    what a student reads when Vertex is down for longer than the < 30 s
    retry-and-fail-over budget. The code is the classifier's
    (``MODEL_UNAVAILABLE`` etc.), never the raw provider text."""
    return (
        "Vejlederen svarer ikke lige nu. Prøv igen om et øjeblik.",
        exc.error_class.code,
    )


def _translate_client_error(exc: ClientError) -> tuple[str, str]:
    """Map a google.genai ClientError to a (user_message, error_code) pair."""
    status = getattr(exc, "code", None)
    raw = str(exc)
    if status == 401 or "CREDENTIALS_MISSING" in raw or "UNAUTHENTICATED" in raw:
        return (
            "Backend can't authenticate to Vertex AI. "
            "Local dev: run `gcloud auth application-default set-quota-project "
            "$GOOGLE_CLOUD_PROJECT` and restart the backend. "
            "Production: confirm the service account has roles/aiplatform.user.",
            "VERTEX_AUTH_FAILED",
        )
    if status == 429 or "RESOURCE_EXHAUSTED" in raw:
        # The one upstream error a STUDENT meets in normal running. Vertex serves
        # this project's Gemini models under Dynamic Shared Quota, so a burst is
        # an expected operating condition, not a misconfiguration — and there is
        # no per-project QPM to raise. `adk/resilient_llm.py` absorbs the ones that
        # arrive before the first token (retry, then fail over); this message is
        # for a burst that outlasts both.
        #
        # Danish, unlike its neighbours here, and deliberately: the branches above
        # are dev-facing (an ADC drift a developer fixes), while this one renders
        # in a Danish classroom on a student's screen. The generic branch used to
        # hand them "Upstream API error (429): {'error': {'code': 429 ...}}".
        # Proper i18n for backend error strings is not solved — see 1.1.79.
        return (
            "Vejlederen er lige nu overbelastet. Prøv igen om et øjeblik.",
            "QUOTA_EXHAUSTED",
        )
    return (f"Upstream API error ({status or '?'}): {raw}", "UPSTREAM_API_ERROR")
