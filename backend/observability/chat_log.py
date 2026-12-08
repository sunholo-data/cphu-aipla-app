"""Structured chat-log emitters (SEQUENCE 1.2) → BigQuery via the Log Router sink.

``emit_chat_turn`` / ``emit_workbench_event`` write Cloud Logging structured
entries under dedicated log ids (``aipla_chat_turn`` / ``aipla_workbench_event``).
The ``aipla-chat-logs`` sink routes those to the ``chat_logs`` BigQuery dataset
(see ``infrastructure/modules/chat-logs/`` and ``ensure_chat_logs()`` in
``scripts/bootstrap-aipla-dev.sh``).

The jsonPayload keys here MUST stay in lockstep with the flattened views in
``infrastructure/modules/chat-logs/views.tf`` — the views select
``jsonPayload.<key>`` by these exact names.

Design constraints:
  * Keyed only by anonymous ``group_id`` (ADR-001) — no student PII.
  * Stays inside the GCP project (ADR-008 / Axiom #9) — Cloud Logging → BQ,
    no third-party egress.
  * Off the chat hot path and **never raises**: a logging failure (or no
    creds / LOCAL_MODE) logs a warning and returns, so chat is never broken
    by telemetry.

We use the ``google.cloud.logging`` Client directly (named loggers) rather
than the stdlib ``logging`` + ``extra`` path the rest of observability uses,
because the sink routes by ``logName`` and named loggers give explicit control.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any

from config.local_mode import is_local_mode

logger = logging.getLogger(__name__)

# Log ids — must match the sink filter in the chat-logs module + ensure_chat_logs().
LOG_ID_CHAT_TURN = "aipla_chat_turn"
LOG_ID_WORKBENCH_EVENT = "aipla_workbench_event"
LOG_ID_VOICE_COST = "aipla_voice_cost"
LOG_ID_RUBRIC_RUN = "aipla_rubric_run"  # RUBRIC-2 M3 — one row per scored (session/rubric/version)

# Lazily-initialised google.cloud.logging.Client, shared across log ids.
_client: Any = None
# Cache of log_id -> google.cloud.logging.Logger (or None = "do not emit").
_clients: dict[str, Any] = {}


def _version_fields() -> dict[str, str | None]:
    """Which build produced this row — the A/B arm key.

    Two identifiers, because they answer different questions:

    ``revision``
        Cloud Run's ``K_REVISION`` (e.g. ``aipla-v01-frontend-00004-flv``), set
        automatically on every Cloud Run container — no deploy config needed.
        This is the **A/B arm key**: Cloud Run traffic tags route to *revisions*,
        so when two versions serve side by side, the revision is what
        distinguishes them. Without it, turns from two arms are indistinguishable
        in BigQuery and the experiment is unanalysable after the fact.

    ``app_version``
        The release tag (``v0.1.4``), baked in at deploy as ``APP_VERSION``.
        Human-readable and stable across the revisions a single release produces.
        ``None`` when unset (e.g. local runs) rather than a fake default — an
        honest null beats a misleading "dev".

    Cheap to compute (two env reads) and deliberately not cached: a warm process
    never changes revision, but caching would only save nanoseconds and would
    make the values untestable.
    """
    return {
        "revision": os.environ.get("K_REVISION") or None,
        "app_version": os.environ.get("APP_VERSION") or None,
    }


def group_code_from_owner_uid(owner_uid: str | None) -> str | None:
    """Reverse the ``anon-{group_code}-{hex}`` owner_uid → ``group_code``.

    Returns ``None`` for non-anonymous owners (Firebase/Google-auth teachers,
    LOCAL_MODE ``workshop-user``) since those aren't a student group — callers
    skip emitting for them so no teacher identity ever lands in the logs
    (ADR-001). group_codes themselves contain hyphens (``bold-kazoo-87``), so
    we strip only the trailing ``-<hex>`` segment.
    """
    if not owner_uid or not owner_uid.startswith("anon-"):
        return None
    body = owner_uid[len("anon-") :]
    parts = body.rsplit("-", 1)
    return parts[0] if len(parts) == 2 else None


def _get_logger(log_id: str) -> Any:
    """Return a cached Cloud Logging ``Logger`` for ``log_id``, or ``None``.

    ``None`` means "silently don't emit": LOCAL_MODE, missing credentials, or
    a client-init failure. Callers treat ``None`` as a no-op. The first failure
    is cached so we don't re-attempt a broken import on every turn.
    """
    if is_local_mode():
        return None
    if log_id in _clients:
        return _clients[log_id]
    try:
        import google.cloud.logging  # lazy — keeps module import light + test-friendly

        global _client
        if _client is None:
            _client = google.cloud.logging.Client()
        gl = _client.logger(log_id)
    except Exception as exc:  # never let telemetry init break a turn
        logger.warning("chat_log: cloud logging unavailable (%s) — not emitting %s", exc, log_id)
        _clients[log_id] = None
        return None
    _clients[log_id] = gl
    return gl


def classify_turn_trigger(content: str | None) -> str:
    """Classify a student/synthetic user turn into its research trigger label (1.1.162 M2).

    Returns one of: ``student``, ``greet``, ``sim_event``, ``workbench``,
    ``idle``, ``stuck``, ``group_talk``.
    """
    text = (content or "").strip()
    if text.startswith("[session_start"):
        return "greet"
    if text.startswith("[event_reactive:"):
        head = text[len("[event_reactive:") :].split("]", 1)[0].strip().lower()
        if head in ("idle", "stuck", "group_talk"):
            return head
        if head.startswith("workbench"):
            return "workbench"
        return "sim_event"
    return "student"


def emit_chat_turn(
    *,
    group_id: str,
    session_id: str,
    skill_id: str,
    turn_index: int,
    role: str,
    content: str,
    model: str | None = None,
    token_in: int | None = None,
    token_out: int | None = None,
    latency_ms: int | None = None,
    teacher_focus: str | None = None,
    tutor_id: str | None = None,
    framework_id: str | None = None,
    persona_id: str | None = None,
    class_id: str | None = None,
    activity_id: str | None = None,
    interaction_style: str | None = None,
    teaching_source: str | None = None,
    tutor_version: int | None = None,
    tools_called: str | None = None,
    tool_call_count: int | None = None,
    model_route: str | None = None,
    group_talk_injected: bool | None = None,
    trigger: str | None = None,
    reply_words: int | None = None,
    reply_sentences: int | None = None,
    reply_questions: int | None = None,
) -> None:
    """Emit one chat turn (student or tutor). Never raises.

    ``tools_called`` / ``tool_call_count`` (1.1.152 M1a, 2026-10-26) name the
    tools the tutor called for THIS reply, comma-joined in call order. It is a
    STRING, not an array, because the sink rejects arrays on a non-repeated field.
    On a tutor row ``""`` / ``0`` means recorded, and no tools were called. NULL
    means not recorded, which is every row before this shipped and every student
    row.

    The teaching fields (TUTOR-5, 2026-09-11) answer "what was this conversation
    taught WITH" — the question the pipeline could not answer for its first four
    months, because it recorded ``skill_id`` and nothing about the pedagogy.

    ⚠️ They are stamped here, at emit time, and NOT derived later. A class's
    tutor changes; joining group -> class -> tutor -> framework after the fact
    attributes an old conversation to whatever that class teaches with today,
    filing rows under arms they never ran under. A wrong label that looks like
    evidence is worse than a null, so rows from before this shipped stay null
    and are reported as "not recorded" rather than being guessed at.

    All optional, so every existing caller and test keeps working and simply
    logs nulls — the same reason ``model`` and ``teacher_focus`` are optional.
    """
    gl = _get_logger(LOG_ID_CHAT_TURN)
    if gl is None:
        return
    payload = {
        "group_id": group_id,
        "session_id": session_id,
        "skill_id": skill_id,
        "turn_index": turn_index,
        "role": role,
        "content": content,
        "model": model,
        "token_in": token_in,
        "token_out": token_out,
        "latency_ms": latency_ms,
        "teacher_focus": teacher_focus,
        # What taught this turn (TUTOR-5). `teaching_source` distinguishes "a
        # tutor object decided" from "the pre-tutor activity/class fields did",
        # which is the difference between a deliberate choice and a default.
        "tutor_id": tutor_id,
        # 1.1.92 M0 — which EDIT of the tutor taught; (tutor_id, tutor_version)
        # is the arm a scored session is attributed to.
        "tutor_version": tutor_version,
        "framework_id": framework_id,
        "persona_id": persona_id,
        "class_id": class_id,
        "activity_id": activity_id,
        "interaction_style": interaction_style,
        "teaching_source": teaching_source,
        "tools_called": tools_called,
        "tool_call_count": tool_call_count,
        # 1.1.142 M4 — why a reply ran on the smart tier: failover | escalation |
        # opt_in. NULL = the default route, or not recorded (every earlier row).
        "model_route": model_route,
        # group-talk-to-tutor M1 — the group's recorded talk was in this
        # reply's prompt. NULL = not a group-talk turn, or not recorded.
        "group_talk_injected": group_talk_injected,
        # 1.1.162 M2 — what triggered this turn: student | greet | sim_event |
        # workbench | idle | stuck | group_talk. NULL on rows before this shipped.
        "trigger": trigger,
        # 1.1.171 M4 — deterministic tutor-reply length metrics (NULL on student rows).
        "reply_words": reply_words,
        "reply_sentences": reply_sentences,
        "reply_questions": reply_questions,
        **_version_fields(),
    }
    try:
        gl.log_struct(payload)
    except Exception as exc:  # telemetry must never break the chat path
        logger.warning("chat_log: emit_chat_turn failed (suppressed): %s", exc)


def emit_workbench_event(
    *,
    group_id: str,
    session_id: str,
    skill_id: str,
    server: str,
    tool: str,
    field: Any,
    value: Any,
    activity_id: str | None = None,
    class_id: str | None = None,
    label: str | None = None,
) -> None:
    """Emit one workbench interaction. Never raises.

    ``activity_id`` / ``class_id`` / ``label`` (1.1.136 M0) say WHAT the event
    was: which activity, which class, and the human-readable text of the trust
    card the student saw ("Data table shared with the tutor (3 cells)"). All
    optional so old callers keep working; rows written before 2026-09-29 carry
    nulls and the review timeline derives a fallback from ``server``/``field``.
    They are not backfilled — a guessed label that looks like evidence is worse
    than a null (the TUTOR-5 rule).

    ``value`` is stringified (the BQ view's ``value`` column is STRING) so a
    complex artefact payload still lands as a queryable scalar. ``field`` is
    likewise coerced to a scalar string — a list (a sim's ``changed`` keys)
    becomes comma-joined — so the BQ ``field`` column (non-repeated STRING)
    never rejects the row.
    """
    gl = _get_logger(LOG_ID_WORKBENCH_EVENT)
    if gl is None:
        return
    value_str = value if isinstance(value, str) else json.dumps(value, default=str)
    # The BQ ``field`` column is a non-repeated STRING. Coerce defensively so a
    # caller passing a list (e.g. a sim state-change's ``changed`` key array)
    # can never break the chat-logs sink with "Array specified for non-repeated
    # field" — a list becomes a comma-joined scalar; anything else is stringified.
    if isinstance(field, str):
        field_str = field
    elif isinstance(field, (list, tuple)):
        field_str = ",".join(str(f) for f in field)
    else:
        field_str = str(field)
    payload = {
        "group_id": group_id,
        "session_id": session_id,
        "skill_id": skill_id,
        "server": server,
        "tool": tool,
        "field": field_str,
        "value": value_str,
        "activity_id": activity_id,
        "class_id": class_id,
        "label": label,
        **_version_fields(),
    }
    try:
        gl.log_struct(payload)
    except Exception as exc:  # telemetry must never break the request
        logger.warning("chat_log: emit_workbench_event failed (suppressed): %s", exc)


def emit_voice_cost(
    *,
    group_id: str,
    kind: str,
    provider: str,
    units: int,
    cost_usd: float,
    skill_id: str | None = None,
    session_id: str | None = None,
) -> None:
    """Emit one voice-cost estimate (STT or TTS) for the cost dashboard
    (1.1.9 voice integration). Never raises; no-op in LOCAL_MODE.

    ``kind`` is ``"stt"`` or ``"tts"``. ``units`` is the provenance count —
    ``duration_ms`` for STT, characters for TTS. ``cost_usd`` comes from
    ``voice.cost`` (estimates, not invoiced billing). Cost bins to
    ``group_id`` for class attribution (ADR-001 — never per-student); callers
    skip emission when there is no group (teacher / LOCAL_MODE).
    """
    gl = _get_logger(LOG_ID_VOICE_COST)
    if gl is None:
        return
    payload = {
        "group_id": group_id,
        "kind": kind,
        "provider": provider,
        "units": units,
        "cost_usd": cost_usd,
        "skill_id": skill_id,
        "session_id": session_id,
    }
    try:
        gl.log_struct(payload)
    except Exception as exc:  # telemetry must never break the request
        logger.warning("chat_log: emit_voice_cost failed (suppressed): %s", exc)


def emit_rubric_run(
    *,
    run_id: str,
    rubric_id: str,
    rubric_version: str,
    session_id: str,
    group_id: str,
    activity_id: str,
    model: str,
    abstained: bool,
    is_live: bool,
    evidence_count: int,
    student_initiated: int,
    tutor_prompted: int,
    profile_json: str,
    tutor_id: str | None = None,
    tutor_version: int | None = None,
    framework_id: str | None = None,
    revision: str | None = None,
) -> None:
    """Mirror one rubric run into BigQuery (RUBRIC-2 M3) so run metadata is
    queryable next to the turns it scored. Never raises; no-op in LOCAL_MODE.

    Group-keyed only (ADR-001). The full profile rides as a JSON string so the
    row stays flat/scalar for the auto-created BQ schema (same discipline as the
    workbench-event ``value`` column)."""
    gl = _get_logger(LOG_ID_RUBRIC_RUN)
    if gl is None:
        return
    payload = {
        "run_id": run_id,
        "rubric_id": rubric_id,
        "rubric_version": rubric_version,
        "session_id": session_id,
        "group_id": group_id,
        "activity_id": activity_id,
        "model": model,
        "abstained": abstained,
        "is_live": is_live,
        "evidence_count": evidence_count,
        "student_initiated": student_initiated,
        "tutor_prompted": tutor_prompted,
        "profile_json": profile_json,
        # 1.1.92 M0 — the ARM the scored session ran under, read from its chat
        # turns. ⚠️ `revision` here is the SESSION's Cloud Run revision (the A/B
        # arm), NOT the scorer's own K_REVISION — so this row deliberately does
        # not spread _version_fields(). Null = not recorded, never a default.
        "tutor_id": tutor_id,
        "tutor_version": tutor_version,
        "framework_id": framework_id,
        "revision": revision,
    }
    try:
        gl.log_struct(payload)
    except Exception as exc:  # telemetry must never break the scoring path
        logger.warning("chat_log: emit_rubric_run failed (suppressed): %s", exc)


LOG_ID_RUBRIC_REVIEW = "aipla_rubric_review"  # 1.1.148 M4 — one row per researcher review


def emit_rubric_review(row: dict[str, Any]) -> None:
    """Mirror one researcher review of a rubric run into BigQuery (1.1.148 M4).

    Append-only like the Firestore store it mirrors. The reviewer is named by
    uid only — the email stays in Firestore, out of the analysis tables. The
    judge's snapshot rides as a JSON string, the ``profile_json`` discipline.
    Never raises; no-op in LOCAL_MODE.
    """
    gl = _get_logger(LOG_ID_RUBRIC_REVIEW)
    if gl is None:
        return
    payload = {
        "review_id": row.get("review_id"),
        "run_id": row.get("run_id"),
        "rubric_id": row.get("rubric_id"),
        "rubric_version": row.get("rubric_version"),
        "session_id": row.get("session_id"),
        "group_id": row.get("group_id"),
        "construct_key": row.get("construct_key"),
        "band": row.get("band"),
        "judged_band": (row.get("judged") or {}).get("band"),
        "evidence_json": json.dumps(row.get("evidence") or []),
        "judged_json": json.dumps(row.get("judged") or {}, ensure_ascii=False),
        "reason": row.get("reason"),
        "reviewer_uid": row.get("reviewer_uid"),
        "supersedes": row.get("supersedes"),
        "created_at": row.get("created_at"),
    }
    try:
        gl.log_struct(payload)
    except Exception as exc:  # telemetry must never break the review path
        logger.warning("chat_log: emit_rubric_review failed (suppressed): %s", exc)


LOG_ID_TOOL_CALL = "aipla_tool_call"  # 1.1.152 M1b — one row per tool call

#: The only tools whose arguments and results are logged. Their inputs are
#: model-authored numbers with units, and the point of the row is that a
#: researcher can re-run the calculation (``calc_id``). Every other tool logs
#: its name and outcome only: an illustrator request or a sim control can quote
#: what the student wrote, and the chat row already carries that text once.
TOOL_CALL_DETAIL_TOOLS = frozenset({"calculate", "show_calculation"})

#: Cap on each logged JSON string. The engine's own caps keep a real call far
#: below this; the cap is for a call the engine refused for being too long.
TOOL_CALL_JSON_CAP = 4000
TOOL_CALL_ERROR_CAP = 300


def _capped_json(value: Any) -> str:
    """``value`` as a JSON string, still valid JSON when it is over the cap."""
    text = json.dumps(value, ensure_ascii=False, default=str)
    if len(text) <= TOOL_CALL_JSON_CAP:
        return text
    return json.dumps({"truncated": True, "chars": len(text), "head": text[: TOOL_CALL_JSON_CAP // 2]})


def emit_tool_call(
    *,
    group_id: str,
    session_id: str,
    skill_id: str,
    invocation_id: str,
    turn_index: int | None,
    call_index: int,
    tool: str,
    ok: bool | None,
    error: str | None = None,
    args: Any = None,
    result: Any = None,
    class_id: str | None = None,
    activity_id: str | None = None,
) -> None:
    """Emit one tool call (1.1.152 M1b). Never raises; no-op in LOCAL_MODE.

    ``turn_index`` is the tutor row the call is credited to, by the same rule as
    the chat row's ``tools_called`` (the NEXT tutor text event of the invocation,
    or the last one for a trailing call), so a join on
    ``(session_id, turn_index)`` puts every call beside the reply it served.
    NULL when the invocation produced no tutor text at all. ``call_index`` is
    the call's order within its invocation.

    ``ok`` is NULL when no response was seen for the call. ``args`` /
    ``result`` / ``calc_id`` are written ONLY for ``TOOL_CALL_DETAIL_TOOLS``;
    for any other tool they are NULL whatever the caller passes. They are JSON
    STRINGS, not structs, so the sink's inferred schema stays scalar.
    """
    gl = _get_logger(LOG_ID_TOOL_CALL)
    if gl is None:
        return
    detailed = tool in TOOL_CALL_DETAIL_TOOLS
    calc_id = result.get("calc_id") if detailed and isinstance(result, dict) else None
    payload = {
        "group_id": group_id,
        "session_id": session_id,
        "skill_id": skill_id,
        "invocation_id": invocation_id,
        "turn_index": turn_index,
        "call_index": call_index,
        "tool": tool,
        "ok": ok,
        "error": error[:TOOL_CALL_ERROR_CAP] if isinstance(error, str) else None,
        "args": _capped_json(args) if detailed and args is not None else None,
        "result": _capped_json(result) if detailed and result is not None else None,
        "calc_id": calc_id if isinstance(calc_id, str) else None,
        "class_id": class_id,
        "activity_id": activity_id,
        **_version_fields(),
    }
    try:
        gl.log_struct(payload)
    except Exception as exc:  # telemetry must never break the chat path
        logger.warning("chat_log: emit_tool_call failed (suppressed): %s", exc)


__all__ = [
    "LOG_ID_CHAT_TURN",
    "LOG_ID_RUBRIC_REVIEW",
    "LOG_ID_RUBRIC_RUN",
    "LOG_ID_TOOL_CALL",
    "LOG_ID_VOICE_COST",
    "LOG_ID_WORKBENCH_EVENT",
    "TOOL_CALL_DETAIL_TOOLS",
    "emit_chat_turn",
    "emit_rubric_review",
    "emit_rubric_run",
    "emit_tool_call",
    "emit_voice_cost",
    "emit_workbench_event",
    "group_code_from_owner_uid",
]
