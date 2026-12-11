"""Session-index callbacks: creation on first turn + counter maintenance.

* ``make_session_tracker``       — before_agent_callback that creates the
  ChatSessionIndex row the first time a session fires.
* ``make_after_agent_response``  — after_agent_callback that increments
  turn counters, flushes to Firestore, generates a session title, and
  emits chat-turn log entries to the BigQuery pipeline.
"""

from __future__ import annotations

import logging
import re
from datetime import UTC, datetime
from typing import Any

from db.chat_sessions import add_session_documents, get_session_index
from db.models.access import AccessControl

logger = logging.getLogger(__name__)

# Session-scoped state keys. These MUST stay unprefixed: in ADK an ``app:``
# prefix makes a key application-global (shared across every user and session
# of the app), and a ``user:`` prefix shares it across one user's sessions.
# Both keys were ``app:``-prefixed until 2026-06-23, which turned the per-turn
# counter into a single global odometer — every turn of every session
# incremented the same value, and ``_flush_session_index`` stamped that global
# value onto whichever session was flushing. Symptom: ChatSessionIndex.turnCount
# read e.g. 259 for an 18-second, 2-message session (the global total), and
# title generation (gated on ``turn_count == 2``) almost never fired because the
# global counter was rarely exactly 2 at a given session's flush.
# See test_session_callbacks.py::TestStateKeyScoping and upstream-feedback.md #37.
_STATE_INITIALIZED = "chat_session_initialized"
_STATE_TURN_COUNT = "chat_session_turn_count"

# Flush counter updates every N turns to reduce Firestore write amplification.
_TURN_FLUSH_INTERVAL = 5


_PROACTIVE_GREET_SENTINEL = "[session_start]"
_EVENT_REACTIVE_PATTERN = re.compile(r"^\[event_reactive:[a-z][a-z0-9_]*\]$")


def _is_proactive_sentinel(text: str) -> bool:
    """Mirror of frontend/src/lib/proactiveSentinels.ts. Sprint
    PROACTIVE-SIM-REACTIVE: synthetic system-marker user events that
    trigger proactive turns must NOT count as real student activity for
    the heartbeat-threshold gate. Keep these literals in sync with
    backend/protocols/proactive_routes.py (PROACTIVE_GREET_TRIGGER +
    event_reactive sentinel format).
    """
    stripped = text.strip()
    if stripped == _PROACTIVE_GREET_SENTINEL:
        return True
    return bool(_EVENT_REACTIVE_PATTERN.match(stripped))


def _served_model(event: Any, configured: str | None) -> str | None:
    """The model that actually answered ``event``: the fail-over stamp
    (``resilient_llm.SERVED_MODEL_KEY``) when present, else the configured one."""
    try:
        meta = getattr(event, "custom_metadata", None) or {}
        served = meta.get("served_model") if isinstance(meta, dict) else None
    except Exception:
        served = None
    return served if isinstance(served, str) and served else configured


def _model_route(event: Any) -> str | None:
    """Why ``event`` ran on the smart tier (``model_routing.MODEL_ROUTE_KEY``:
    failover | escalation | opt_in), or None for the default route (1.1.142 M4)."""
    try:
        meta = getattr(event, "custom_metadata", None) or {}
        route = meta.get("model_route") if isinstance(meta, dict) else None
    except Exception:
        route = None
    return route if isinstance(route, str) and route else None


def _tools_per_tutor_row(events: list[Any], invocation_id: str) -> dict[int, list[str]]:
    """Attribute this invocation's tool calls to the tutor rows that get logged.

    1.1.152 M1a. A ``function_call`` event has no text part, so the emit loop
    skips it, and for the pipeline's first five months no chat-log row recorded
    which tools a turn called. Each call is credited to the NEXT tutor text event.
    Calls after the last one, such as a checkpoint recorded after the reply, go to
    that last row. So each call is counted exactly once and
    ``SUM(tool_call_count)`` is a true total. Calls in an invocation with no
    tutor text at all have no row to land on and are not recorded here.
    """
    out: dict[int, list[str]] = {}
    pending: list[str] = []
    last_tutor: int | None = None
    for idx, event in enumerate(events):
        if getattr(event, "invocation_id", None) != invocation_id:
            continue
        content_obj = getattr(event, "content", None)
        parts = (getattr(content_obj, "parts", None) if content_obj else None) or []
        for p in parts:
            fc = getattr(p, "function_call", None)
            name = getattr(fc, "name", None) if fc is not None else None
            if isinstance(name, str) and name:
                pending.append(name)
        if getattr(event, "author", None) == "user":
            continue
        if any(getattr(p, "text", None) and p.text.strip() for p in parts):
            out[idx] = pending
            pending = []
            last_tutor = idx
    if pending and last_tutor is not None:
        out[last_tutor] = out[last_tutor] + pending
    return out


def _response_outcome(response: Any) -> tuple[bool | None, str | None]:
    """``(ok, error)`` of one ``function_response``. ``ok`` is None when unseen.

    A tool that answers ``{"ok": False, "error": ...}`` (``calculate``) or
    ``{"error": ...}`` (ADK's shape for a raised tool) failed. Anything else
    that came back is a success, including a non-dict result.
    """
    if response is None:
        return None, None
    if isinstance(response, dict):
        err = response.get("error")
        if response.get("ok") is False or (err and response.get("ok") is not True):
            return False, str(err) if err else None
    return True, None


def _tool_calls_of_invocation(events: list[Any], invocation_id: str) -> list[dict[str, Any]]:
    """Every tool call of this invocation, paired with its response (1.1.152 M1b).

    Each record is ``{call_index, name, args, response, turn_index}``.
    ``turn_index`` follows ``_tools_per_tutor_row`` exactly (the next tutor text
    event, or the last one for a trailing call, or None when the invocation has
    no tutor text), so the tool-call rows and the chat row's ``tools_called``
    never disagree about which reply a call served. A response is matched to its
    call by ``id``, falling back to the earliest unanswered call of that name
    (a model or test that sends no ids).
    """
    calls: list[dict[str, Any]] = []
    by_id: dict[str, dict[str, Any]] = {}
    pending: list[dict[str, Any]] = []
    last_tutor: int | None = None
    for idx, event in enumerate(events):
        if getattr(event, "invocation_id", None) != invocation_id:
            continue
        content_obj = getattr(event, "content", None)
        parts = (getattr(content_obj, "parts", None) if content_obj else None) or []
        for p in parts:
            fc = getattr(p, "function_call", None)
            name = getattr(fc, "name", None) if fc is not None else None
            if isinstance(name, str) and name:
                rec: dict[str, Any] = {
                    "call_index": len(calls),
                    "name": name,
                    "args": dict(getattr(fc, "args", None) or {}),
                    "response": None,
                    "answered": False,
                    "turn_index": None,
                }
                calls.append(rec)
                pending.append(rec)
                if getattr(fc, "id", None):
                    by_id[fc.id] = rec
            fr = getattr(p, "function_response", None)
            if fr is not None and getattr(fr, "name", None):
                target = by_id.get(getattr(fr, "id", None) or "")
                if target is None or target["answered"]:
                    target = next((c for c in calls if c["name"] == fr.name and not c["answered"]), None)
                if target is not None:
                    target["response"] = getattr(fr, "response", None)
                    target["answered"] = True
        if getattr(event, "author", None) == "user":
            continue
        if any(getattr(p, "text", None) and p.text.strip() for p in parts):
            for rec in pending:
                rec["turn_index"] = idx
            pending = []
            last_tutor = idx
    for rec in pending:
        rec["turn_index"] = last_tutor
    return calls


def _emit_tool_calls(
    events: list[Any],
    invocation_id: str,
    *,
    group_code: str,
    session_id: str,
    skill_id: str,
    teaching: Any = None,
) -> None:
    """One ``aipla_tool_call`` row per call of this invocation. Never raises."""
    try:
        from observability.chat_log import emit_tool_call

        for rec in _tool_calls_of_invocation(events, invocation_id):
            ok, error = _response_outcome(rec["response"]) if rec["answered"] else (None, None)
            emit_tool_call(
                group_id=group_code,
                session_id=session_id,
                skill_id=skill_id,
                invocation_id=invocation_id,
                turn_index=rec["turn_index"],
                call_index=rec["call_index"],
                tool=rec["name"],
                ok=ok,
                error=error,
                args=rec["args"],
                result=rec["response"],
                class_id=getattr(teaching, "class_id", None),
                activity_id=getattr(teaching, "activity_id", None),
            )
    except Exception as exc:
        logger.warning("tool-call log emit failed (suppressed): %s", exc)


def _emit_new_turns(
    session: Any,
    session_id: str,
    owner_uid: str,
    skill_id: str,
    callback_context: Any,
    group_id: str | None = None,
    teaching: Any = None,
    group_talk: Any = None,
) -> None:
    """Emit chat-turn log entries for THIS invocation's events (SEQUENCE 1.2).

    Filters ``session.events`` by the current ``invocation_id`` so we capture
    exactly the user message + agent response(s) appended during this agent
    run. This is robust to ADK's ``EventsCompactionConfig`` (compaction every
    5-10 events summarises old events into a compacted event, which shifts
    indices and silently invalidates a forward index cursor — the cause of
    the first-turn-capture gap observed on deployed dev 2026-05-29).

    ``group_id`` is the real display group code (``user.group_id``); we prefer
    it because the synthetic uid strips hyphens. Skips non-student (no group
    code) owners. Never raises — telemetry must not break the turn.
    """
    try:
        from observability.chat_log import (
            classify_turn_trigger,
            emit_chat_turn,
            group_code_from_owner_uid,
        )

        group_code = group_id or group_code_from_owner_uid(owner_uid)

        # ACCESS-1 Ring 3 (2026-08-12). This used to `return` here, so every
        # TEACHER turn was dropped — the co-pilot, analytics-chat and
        # manage-class, i.e. the most tool-heavy skills in the product, produced
        # no token telemetry at all and were invisible to the cost dashboard.
        # Found the honest way: M took a live co-pilot turn and asked what it
        # cost, and nothing could answer.
        #
        # Teacher turns are now emitted under the SAME billing key the budget
        # enforcer meters on (`teacher:{uid}`), so spend reconciles across the
        # two systems instead of each seeing half.
        #
        # WITH CONTENT, since 2026-09-30. Ring 3 logged teacher turns for cost
        # only, on the reasoning that analytics-chat can quote student work.
        # But the student work it quotes is already in this table under its
        # group code, and a co-pilot turn nobody can read cannot be debugged:
        # when a teacher reports "the assistant did something odd", the
        # transcript is the only evidence. M decided teacher chats are logged.
        #
        # They stay out of the RESEARCH lens by construction — the `teacher:`
        # prefix is in `analytics.research_logs.NON_STUDENT_PREFIXES`, so a
        # teacher's conversation never reads as classroom evidence.
        if not group_code:
            if not owner_uid:
                return
            group_code = f"teacher:{owner_uid}"

        events = list(getattr(session, "events", None) or [])
        if not events:
            return

        # Resolve the skill's configured model once so tutor turns log it
        # (1.1.9 cost dashboard). Without this, jsonPayload.model is never
        # written, the BQ column never materialises, and the spend query 400s.
        turn_model: str | None = None
        try:
            from skills.skill_config import get_skill

            cfg = get_skill(skill_id) if skill_id else None
            if cfg is not None:
                turn_model = cfg.skill_metadata.model or None
        except Exception:
            turn_model = None

        current_inv = getattr(callback_context, "invocation_id", None)
        if not current_inv:
            current_inv = getattr(events[-1], "invocation_id", None)
        if not current_inv:
            return

        tools_by_idx = _tools_per_tutor_row(events, current_inv)
        # 1.1.152 M1b: the calls themselves, one row each. Its own try, so a
        # failure here can never cost the chat rows below.
        _emit_tool_calls(
            events,
            current_inv,
            group_code=group_code,
            session_id=session_id,
            skill_id=skill_id,
            teaching=teaching,
        )

        # latency_ms was accepted by the emitter and passed by nobody for four
        # months — 0 of 870 prod rows carried it (2026-09-11). ADK stamps every
        # event with a wall-clock `timestamp`, so a tutor turn's latency is its
        # event time minus the student event that triggered it, within the
        # same invocation. Null when either side lacks a timestamp, never 0.
        last_student_ts: float | None = None
        last_turn_trigger: str = "student"
        for idx, event in enumerate(events):
            if getattr(event, "invocation_id", None) != current_inv:
                continue
            content_obj = getattr(event, "content", None)
            parts = getattr(content_obj, "parts", None) if content_obj else None
            if not parts:
                continue
            text = " ".join(p.text for p in parts if getattr(p, "text", None)).strip()
            if not text:
                continue
            role = "student" if getattr(event, "author", None) == "user" else "tutor"

            latency_ms: int | None = None
            ev_ts = getattr(event, "timestamp", None)
            if role == "student":
                last_student_ts = ev_ts if isinstance(ev_ts, (int, float)) else None
                last_turn_trigger = classify_turn_trigger(text)
            elif isinstance(ev_ts, (int, float)) and last_student_ts is not None and ev_ts >= last_student_ts:
                latency_ms = int((ev_ts - last_student_ts) * 1000)

            token_in = token_out = None
            try:
                usage = getattr(event, "usage_metadata", None)
                if usage is not None:
                    token_in = getattr(usage, "prompt_token_count", None)
                    token_out = getattr(usage, "candidates_token_count", None)
            except Exception:
                pass

            # 1.1.142: a failed-over turn was answered by a different model
            # than the skill configures; `adk/resilient_llm.py` stamps that on
            # the response, and the row (and its price) must name it.
            answered_by = _served_model(event, turn_model) if role == "tutor" else None
            row_tools = tools_by_idx.get(idx, []) if role == "tutor" else None
            # 1.1.171 M4 — deterministic tutor-reply length metrics.
            reply_words = reply_sentences = reply_questions = None
            if role == "tutor":
                try:
                    from analytics.readability import reply_metrics

                    rm = reply_metrics(text)
                    reply_words = rm.words
                    reply_sentences = rm.sentences
                    reply_questions = rm.questions
                except Exception:
                    pass

            emit_chat_turn(
                group_id=group_code,
                session_id=session_id,
                skill_id=skill_id,
                turn_index=idx,
                role=role,
                # TUTOR-5 — what this conversation was taught WITH. Resolved
                # once in `create_agent` and passed down, so the log records the
                # same context the prompt was built from. Null on every row
                # written before 2026-09-11, and deliberately not backfilled:
                # a class's tutor changes, so a retrospective join would file
                # old turns under arms they never ran under.
                tutor_id=getattr(teaching, "tutor_id", None),
                tutor_version=getattr(teaching, "tutor_version", None),
                framework_id=getattr(teaching, "framework_id", None),
                persona_id=getattr(teaching, "persona_id", None),
                class_id=getattr(teaching, "class_id", None),
                activity_id=getattr(teaching, "activity_id", None),
                interaction_style=getattr(teaching, "interaction_style", None),
                teaching_source=getattr(teaching, "source", None),
                # Every turn carries its transcript — students' is the research
                # data, teachers' is how a co-pilot turn gets debugged.
                content=text,
                model=answered_by,
                token_in=token_in,
                token_out=token_out,
                latency_ms=latency_ms,
                tools_called=",".join(row_tools) if row_tools is not None else None,
                model_route=_model_route(event) if role == "tutor" else None,
                tool_call_count=len(row_tools) if row_tools is not None else None,
                # group-talk-to-tutor M1: whether the group's recent talk was in
                # the prompt this reply was written from. NULL when the approach
                # or class does not use it, so "had none to hear" (False) and
                # "not a group-talk turn" (NULL) stay different facts.
                group_talk_injected=getattr(group_talk, "injected", None) if role == "tutor" else None,
                trigger=last_turn_trigger,
                reply_words=reply_words,
                reply_sentences=reply_sentences,
                reply_questions=reply_questions,
            )

            # 1.1.9 cost metrics. `record_llm_cost` has been implemented and
            # uncalled since it was written; wiring it here means the OTEL
            # counters see the same turns BigQuery does.
            if role == "tutor" and answered_by and (token_in or token_out):
                try:
                    from observability.llm_metrics import record_llm_cost

                    record_llm_cost(answered_by, int(token_in or 0), int(token_out or 0))
                except Exception:
                    pass
    except Exception as exc:
        logger.warning("chat-log emit failed (suppressed): %s", exc)


def make_session_tracker(owner_uid: str, skill_id: str, group_id: str | None = None) -> Any:
    """Return a ``before_agent_callback`` that creates the ChatSessionIndex once.

    ADK has no dedicated "session created" hook; ``before_agent_callback``
    fires at the start of every turn. We use the session-scoped
    ``chat_session_initialized`` state flag to run creation only once
    per session.

    ``owner_uid``, ``skill_id``, and ``group_id`` are captured in closures from the
    authenticated request + the skill being invoked so we don't re-read
    them on every turn. The skill_id closure is what makes
    ``list_sessions_for_skill`` work — earlier the tracker pulled
    skill_id from session state, but nothing set it there, so every row
    landed in Firestore as ``skillId: "unknown"`` and the per-skill
    sidebar always came back empty. ``group_id`` populates ``groupCode``
    so ``list_sessions_for_group_codes`` (teacher dashboard) finds student sessions.
    """

    def _tracker(callback_context: Any) -> None:
        state = getattr(callback_context, "state", None)
        if state is None:
            return
        if state.get(_STATE_INITIALIZED):
            return

        session = getattr(callback_context, "session", None)
        session_id = getattr(session, "id", None) if session else None
        if not session_id:
            return

        # B1 idempotency: process_skill_request writes the index row synchronously
        # at the top of the SSE stream. If that write already landed, don't
        # re-create — that would clobber title / turnCount / documentIds updates.
        try:
            existing = get_session_index(session_id)
        except Exception as exc:
            logger.warning("idempotency check failed for %s, attempting create: %s", session_id, exc)
            existing = None
        if existing is not None:
            state[_STATE_INITIALIZED] = True
            state[_STATE_TURN_COUNT] = 0
            return

        document_ids: list[str] = list(state.get("document_ids") or [])
        anchor_doc_id: str | None = document_ids[0] if document_ids else None

        access_control = _derive_access_control(anchor_doc_id)

        try:
            from db.chat_sessions import create_session_index

            create_session_index(
                session_id=session_id,
                skill_id=skill_id,
                owner_uid=owner_uid,
                access_control=access_control,
                document_ids=document_ids,
                group_code=group_id,
            )
            state[_STATE_INITIALIZED] = True
            state[_STATE_TURN_COUNT] = 0
            logger.info("chat_sessions/%s index created (owner=%s)", session_id, owner_uid)
        except Exception as exc:
            logger.warning("failed to create session index for %s: %s", session_id, exc)

    return _tracker


def _derive_access_control(document_id: str | None) -> AccessControl:
    """Derive the initial access control for a new session.

    If the session is attached to a document, copy the document's
    accessControl. Otherwise default to private.
    """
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
        logger.warning("could not fetch document %s for access_control: %s", document_id, exc)
    return AccessControl(type="private")


def _try_generate_title(session: Any) -> str | None:
    """Attempt to generate a title from session events. Returns None on any failure."""
    events = list(getattr(session, "events", None) or [])
    try:
        from db.title_generator import generate_title_fast

        return generate_title_fast(events[:8])
    except Exception as exc:
        logger.warning("title generation raised: %s", exc)
        return None


def _flush_session_index(session_id: str, turn_count: int, title: str | None) -> None:
    """Write counter update (and optionally title) to Firestore."""
    try:
        from db.chat_sessions import update_session_fields

        update: dict[str, Any] = {
            "turnCount": turn_count,
            "lastMessageAt": datetime.now(UTC).isoformat(),
        }
        if title is not None:
            update["title"] = title
        update_session_fields(session_id, update)
    except Exception as exc:
        logger.warning("failed to update session index for %s: %s", session_id, exc)


def make_after_agent_response(
    owner_uid: str | None = None,
    skill_id: str | None = None,
    group_id: str | None = None,
    teaching: Any = None,
    group_talk: Any = None,
) -> Any:
    """Return an ``after_agent_callback`` that maintains the ChatSessionIndex.

    After each turn:
    - Emits new chat turns to the BigQuery chat-log pipeline (1.2) when
      ``owner_uid`` + ``skill_id`` are provided.
    - Increments the in-memory turn counter stored in session state.
    - Flushes ``turnCount`` + ``lastMessageAt`` to Firestore every
      ``_TURN_FLUSH_INTERVAL`` turns.
    - Triggers title generation after exactly turn 2 (first full exchange).

    ``owner_uid`` / ``skill_id`` default to None so existing callers/tests
    that invoke ``make_after_agent_response()`` keep working (chat-logging is
    simply skipped without them).

    ``teaching`` is the ``TeachingContext`` resolved in ``create_agent`` — the
    tutor, framework, persona, class and activity behind this turn (TUTOR-5).
    Passed in rather than resolved here so the log stamps the same context the
    prompt was built from; typed loosely and read with ``getattr`` so a caller
    that has none simply logs nulls.
    """

    def _after_response(callback_context: Any) -> None:
        state = getattr(callback_context, "state", None)
        if state is None:
            return

        session = getattr(callback_context, "session", None)
        session_id = getattr(session, "id", None) if session else None

        if owner_uid and skill_id and session_id and session is not None:
            _emit_new_turns(session, session_id, owner_uid, skill_id, callback_context, group_id, teaching, group_talk)

        if not state.get(_STATE_INITIALIZED):
            return
        if not session_id:
            return

        # Sprint PROACTIVE-SIM-REACTIVE M8-fix #2 / #3: classify the
        # current invocation's user-role event and update the right
        # ChatSessionIndex fields.
        #
        # - Real (non-sentinel) student message → bump lastStudentMessageAt.
        #   The /proactive-event-check gate reads this for the heartbeat
        #   threshold; auto-greet's [session_start] sentinel does NOT
        #   count as student activity (M8-fix #2).
        # - Sim-reactive sentinel [event_reactive:<kind>] → bump
        #   proactiveTurnCount AND stamp lastProactiveTurnAt (the 90s
        #   session-wide cooldown timestamp). The /greet endpoint stamps
        #   the count only (no timestamp) so the FIRST sim-reactive turn
        #   doesn't trip the cooldown — see /greet for matching comment
        #   (M8-fix #3).
        # - Auto-greet sentinel [session_start] → no-op here; the
        #   /greet endpoint already bumped the count.
        #
        # Best-effort: any failure logs but doesn't break the turn.
        if session is not None:
            try:
                current_inv = getattr(callback_context, "invocation_id", None)
                events = list(getattr(session, "events", None) or [])
                if not current_inv and events:
                    current_inv = getattr(events[-1], "invocation_id", None)
                user_text = ""
                for event in events:
                    if current_inv and getattr(event, "invocation_id", None) != current_inv:
                        continue
                    if getattr(event, "author", None) != "user":
                        continue
                    content = getattr(event, "content", None)
                    parts = getattr(content, "parts", None) if content else None
                    if not parts:
                        continue
                    user_text = " ".join(p.text for p in parts if getattr(p, "text", None)).strip()
                    break

                if user_text:
                    if _EVENT_REACTIVE_PATTERN.match(user_text):
                        from db.chat_sessions import increment_proactive_turn_count

                        increment_proactive_turn_count(session_id)
                    elif user_text != _PROACTIVE_GREET_SENTINEL:
                        from db.chat_sessions import update_session_fields

                        update_session_fields(
                            session_id,
                            {"lastStudentMessageAt": datetime.now(UTC).isoformat()},
                        )
            except Exception as exc:
                logger.warning(
                    "failed to update session timestamps for %s: %s",
                    session_id,
                    exc,
                )

        turn_count: int = int(state.get(_STATE_TURN_COUNT) or 0) + 1
        state[_STATE_TURN_COUNT] = turn_count

        # B3: retry title generation on a later flush turn if turn 2 produced
        # None (thin context). ``state["titleSet"]`` is set to True only on a
        # successful generation, so retries stop once the session has a title.
        needs_title_gen = turn_count == 2 or (turn_count >= 4 and not state.get("titleSet"))
        flush_counters = turn_count == 1 or (turn_count % _TURN_FLUSH_INTERVAL == 0) or needs_title_gen
        if not flush_counters:
            return

        title = _try_generate_title(session) if needs_title_gen else None
        if title is not None:
            state["titleSet"] = True
        _flush_session_index(session_id, turn_count, title)

        # B2: keep ``documentIds`` in sync with the docs the user has open.
        # ``make_document_loader`` adds ids to state mid-conversation; without
        # this ArrayUnion sync, ``list_sessions_for_document`` would never see
        # those docs.
        try:
            add_session_documents(session_id, list(state.get("document_ids") or []))
        except Exception as exc:
            logger.warning("failed to sync documentIds for %s: %s", session_id, exc)

    return _after_response
