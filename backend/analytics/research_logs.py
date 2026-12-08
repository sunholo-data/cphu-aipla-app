"""Researcher chat-log lens (1.1.109) — conversations grouped by what taught them.

The question this answers, which the pipeline could not answer for its first
four months: *show me every conversation that ran under ESRU, and let me read
them*. TUTOR-5 (2026-09-11) put ``framework_id`` / ``tutor_id`` / ``persona_id``
/ ``class_id`` / ``activity_id`` on every emitted turn; this module is the read
side of that.

⚠️ **Reads the RAW sink table, not the ``chat_turns`` view, and that is
deliberate.** The flattened views are a terraform option (``create_views``) that
exists on test and prod but **not on dev** — dev's dataset was bootstrapped by
script and has no infra trigger to apply one. A read path bound to the view is a
read path that 500s in the only environment anyone develops in. So the view's
own projection is repeated here as a CTE named ``turns``: the query bodies below
read with plain column names exactly as if they were hitting the view, while
depending on nothing but the table the sink itself creates.

The projection technique is the view's, for the view's reason
(see ``infrastructure/modules/chat-logs/views.tf``): every field is read with
``JSON_VALUE``, never as a struct member, because the sink infers the
``jsonPayload`` STRUCT only from fields it has actually seen non-null. A
struct-member SELECT over a never-populated field fails the *whole query* with
``Field name <x> does not exist in STRUCT<…>``. ``JSON_VALUE`` returns NULL for
an absent path, so these queries work on a dataset of any age — including one
where no tutor has ever been assigned.

⚠️ **NULL ``framework_id`` means "not recorded", never "no framework".** Every
row written before 2026-09-11 is null because the field did not exist, and the
values are deliberately not backfilled (a class's tutor changes; joining
group → class → tutor after the fact files old turns under arms they never ran
under). ``teaching_source`` separates the cases going forward: ``tutor`` means a
Tutor object decided, ``fields`` means the pre-tutor activity/class path did.
The API surfaces the null bucket under ``UNASSIGNED`` and the UI must label it
as unrecorded rather than as an absence of pedagogy.
"""

from __future__ import annotations

import logging
from typing import Any

from db.bigquery import CHAT_TURN_TABLE, TOOL_CALL_TABLE, WORKBENCH_EVENT_TABLE, run_query, table_ref

log = logging.getLogger(__name__)

#: Group-id prefixes that are NOT a student conversation.
#:
#: ``teacher:{uid}`` rows are the teacher-facing skills — the co-pilots,
#: analytics-chat, manage-class — logged for COST telemetry (ACCESS-1 Ring 3)
#: and deliberately content-free, because a teacher's chat can quote a student's
#: work and logging it would add a PII surface by the back door.
#:
#: ``preview:{uid}`` is a tutor preview (1.1.91 M3): a researcher or teacher
#: talking to a tutor to see how it teaches. Real tutor turns, real framework —
#: and NOT teaching. Nobody was taught.
#:
#: ⚠️ Excluding these is a CORRECTION, not a refinement. Until 2026-09-11 this
#: lens showed 23 teacher sessions on prod among the student conversations,
#: separable only by having no content — and a preview would have been worse,
#: because it carries a framework and would have landed in a framework tab
#: looking like classroom evidence.
#:
#: ``preview-<code>`` is a teacher's "Try as student" group (1.1.133): a real
#: group JWT through the real student pipeline, and still nobody was taught.
NON_STUDENT_PREFIXES = ("teacher:", "preview:", "preview-")

#: Sentinel for "the framework_id IS NULL bucket" on the wire. Not a real
#: framework id (those are slugs like ``esru`` / ``accountable-talk``), so it
#: cannot collide with one.
UNASSIGNED = "__unassigned__"

#: Roles the emitter writes. Verified against prod 2026-09-11: 'student' and
#: 'tutor' — NOT the 'user'/'assistant' pair the ADK event stream uses. A
#: rollup that counts role='user' silently returns zero for every session.
ROLE_STUDENT = "student"
ROLE_TUTOR = "tutor"

#: Synthetic turns the system injects, which are NOT student utterances.
#: ``ag_ui_adk._convert_latest_message`` drops a message with falsy content, so
#: system-driven turns (session start, heartbeats) must send a non-empty
#: sentinel — and that sentinel is then logged under role='student' like
#: anything else. A researcher reading a transcript must not see "[session_start]"
#: as something a student typed. Marked, not filtered: dropping it would hide
#: that the conversation was opened by the system rather than by the student,
#: which is itself a fact about the interaction.
SYNTHETIC_CONTENT = ("[session_start]",)
# 1.1.166 — synthetic triggers include both `[session_start]` and every
# `[event_reactive:*]` sentinel; exclude both from student-turn counts.
_IS_SYNTHETIC_SQL = "(content IN UNNEST(@synthetic) OR STARTS_WITH(IFNULL(content, ''), '[event_reactive:'))"

#: Hard ceiling on any single query's returned rows. A researcher paging a
#: dataset is not a reason to stream an unbounded result into a browser.
MAX_LIMIT = 500
MAX_TRANSCRIPT_TURNS = 2000


#: The flattened projection over the raw sink table — the ``chat_turns`` view's
#: SELECT list, inlined. Keep in lockstep with views.tf; the emitter-side guard
#: (``test_view_selects_every_teaching_key_the_emitter_writes``) covers the view,
#: and ``test_projection_matches_view`` in the unit tests covers this copy.
def _turns_cte() -> str:
    j = 'JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.{}")'
    return f"""
      SELECT
        timestamp AS ts,
        {j.format("group_id")} AS group_id,
        {j.format("session_id")} AS session_id,
        {j.format("skill_id")} AS skill_id,
        SAFE_CAST(SAFE_CAST({j.format("turn_index")} AS FLOAT64) AS INT64) AS turn_index,
        {j.format("role")} AS role,
        {j.format("content")} AS content,
        {j.format("model")} AS model,
        SAFE_CAST(SAFE_CAST({j.format("token_in")} AS FLOAT64) AS INT64) AS token_in,
        SAFE_CAST(SAFE_CAST({j.format("token_out")} AS FLOAT64) AS INT64) AS token_out,
        SAFE_CAST(SAFE_CAST({j.format("latency_ms")} AS FLOAT64) AS INT64) AS latency_ms,
        {j.format("teacher_focus")} AS teacher_focus,
        {j.format("tutor_id")} AS tutor_id,
        SAFE_CAST(SAFE_CAST({j.format("tutor_version")} AS FLOAT64) AS INT64) AS tutor_version,
        {j.format("framework_id")} AS framework_id,
        {j.format("persona_id")} AS persona_id,
        {j.format("class_id")} AS class_id,
        {j.format("activity_id")} AS activity_id,
        {j.format("interaction_style")} AS interaction_style,
        {j.format("teaching_source")} AS teaching_source,
        {j.format("tools_called")} AS tools_called,
        SAFE_CAST(SAFE_CAST({j.format("tool_call_count")} AS FLOAT64) AS INT64) AS tool_call_count,
        {j.format("model_route")} AS model_route,
        SAFE_CAST({j.format("group_talk_injected")} AS BOOL) AS group_talk_injected,
        {j.format("trigger")} AS trigger,
        SAFE_CAST(SAFE_CAST({j.format("reply_words")} AS FLOAT64) AS INT64) AS reply_words,
        SAFE_CAST(SAFE_CAST({j.format("reply_sentences")} AS FLOAT64) AS INT64) AS reply_sentences,
        SAFE_CAST(SAFE_CAST({j.format("reply_questions")} AS FLOAT64) AS INT64) AS reply_questions,
        {j.format("revision")} AS revision,
        {j.format("app_version")} AS app_version
      FROM {table_ref(CHAT_TURN_TABLE)}
    """


#: SQL that keeps only student conversations. Inlined into every query rather
#: than left to each caller — a lens where one query forgets this shows teacher
#: chatter as teaching, which is the bug being fixed.
#
# ⚠️ IFNULL, and it is load-bearing. `NOT STARTS_WITH(NULL, 'teacher:')` is
# NULL, not TRUE, so a plain NOT STARTS_WITH silently DROPS every row with no
# group_id — 21 of them on prod, which is how this was caught: the lens totals
# stopped reconciling with the raw table by exactly that many. A row with no
# group is not a teacher row; it is an unattributed row, and hiding it is the
# opposite of what this lens is for.
_STUDENT_ONLY = " AND ".join(f"NOT STARTS_WITH(IFNULL(group_id, ''), '{p}')" for p in NON_STUDENT_PREFIXES)


def _filter_sql(framework: str | None, class_id: str | None, activity_id: str | None) -> tuple[str, dict[str, Any]]:
    """Build the WHERE clause + bound params for the researcher's filter.

    Every value binds as a query parameter — none is interpolated. The only
    thing that varies structurally is whether ``framework_id`` is compared for
    equality or tested for NULL, which is a branch on a sentinel, not on caller
    text reaching the SQL.
    """
    # ⚠️ A row with no session_id is not a conversation and must not be offered
    # as one. 21 such rows exist on prod; grouped by session they produced a
    # single row with `session_id: null`, which the UI then called `.slice()` on
    # — crashing the whole page with "Application error" (2026-09-11, shipped in
    # 1.1.109 and live until found). They are counted in `excluded_counts` so
    # the totals still reconcile; they are just not listed as sessions.
    clauses: list[str] = [_STUDENT_ONLY, "session_id IS NOT NULL", "session_id != ''"]
    params: dict[str, Any] = {}
    if framework == UNASSIGNED:
        clauses.append("framework_id IS NULL")
    elif framework:
        clauses.append("framework_id = @framework")
        params["framework"] = framework
    if class_id:
        clauses.append("class_id = @class_id")
        params["class_id"] = class_id
    if activity_id:
        clauses.append("activity_id = @activity_id")
        params["activity_id"] = activity_id
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return where, params


def framework_tabs() -> list[dict[str, Any]]:
    """One row per framework present in the logs, plus the unassigned bucket.

    This is the tab strip. A framework with no conversations does not appear —
    the caller merges it against the framework catalogue so a researcher can
    see that ESRU has been assigned to nobody yet, which is itself a finding.
    """
    sql = f"""
        WITH turns AS ({_turns_cte()})
        SELECT
          IFNULL(framework_id, '{UNASSIGNED}') AS framework_id,
          COUNT(DISTINCT session_id) AS sessions,
          COUNT(*) AS turns,
          COUNT(DISTINCT group_id) AS groups_seen,
          COUNTIF(role = '{ROLE_STUDENT}') AS student_turns,
          COUNTIF(role = '{ROLE_TUTOR}') AS tutor_turns,
          MIN(ts) AS first_ts,
          MAX(ts) AS last_ts
        FROM turns
        WHERE {_STUDENT_ONLY}
        GROUP BY framework_id
        ORDER BY turns DESC
    """
    return [dict(r) for r in run_query(sql)]


def excluded_counts() -> dict[str, Any]:
    """How much this lens is NOT showing, and why.

    Reported rather than silently dropped. A lens that quietly filters is a lens
    whose totals nobody can reconcile against BigQuery — and "why does the app
    say 62 when the table says 85" is a question that costs an afternoon.
    """
    sql = f"""
        WITH turns AS ({_turns_cte()})
        SELECT
          COUNTIF(STARTS_WITH(group_id, 'teacher:')) AS teacher_turns,
          COUNT(DISTINCT IF(STARTS_WITH(group_id, 'teacher:'), session_id, NULL)) AS teacher_sessions,
          -- 'preview:' = a tutor preview (1.1.113); 'preview-' = a teacher's
          -- "Try as student" group (1.1.133). Both: nobody was taught.
          COUNTIF(STARTS_WITH(group_id, 'preview:') OR STARTS_WITH(group_id, 'preview-')) AS preview_turns,
          COUNT(DISTINCT IF(STARTS_WITH(group_id, 'preview:') OR STARTS_WITH(group_id, 'preview-'), session_id, NULL))
            AS preview_sessions,
          -- Turns that belong to no conversation at all. Not listable (there is
          -- no transcript to open), but real, so they are reported rather than
          -- vanishing from the arithmetic.
          COUNTIF(session_id IS NULL OR session_id = '') AS unattributed_turns
        FROM turns
    """
    rows = run_query(sql)
    return dict(rows[0]) if rows else {}


def list_sessions(
    *,
    framework: str | None = None,
    class_id: str | None = None,
    activity_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[dict[str, Any]]:
    """Session-level rollup for one tab — the rows a researcher scans.

    Grouped by ``(session_id, framework_id)`` rather than session alone. A
    session whose class changed tutor mid-conversation genuinely has turns under
    two arms, and collapsing it to one would attribute half its turns to a
    framework that did not produce them. Such a session appears in both tabs,
    with the turn counts that belong to each — which is the honest shape, and
    keeps the tab counts summing to the total.
    """
    limit = max(1, min(int(limit), MAX_LIMIT))
    offset = max(0, int(offset))
    where, params = _filter_sql(framework, class_id, activity_id)
    sql = f"""
        WITH turns AS ({_turns_cte()})
        SELECT
          session_id,
          IFNULL(framework_id, '{UNASSIGNED}') AS framework_id,
          ANY_VALUE(group_id) AS group_id,
          ANY_VALUE(tutor_id) AS tutor_id,
          ANY_VALUE(persona_id) AS persona_id,
          ANY_VALUE(class_id) AS class_id,
          ANY_VALUE(activity_id) AS activity_id,
          ANY_VALUE(interaction_style) AS interaction_style,
          ANY_VALUE(teaching_source) AS teaching_source,
          ANY_VALUE(skill_id) AS skill_id,
          ANY_VALUE(revision) AS revision,
          COUNT(*) AS turns,
          COUNTIF(role = '{ROLE_STUDENT}' AND NOT {_IS_SYNTHETIC_SQL}) AS student_turns,
          COUNTIF(role = '{ROLE_TUTOR}') AS tutor_turns,
          COUNTIF(content IS NOT NULL AND content != '' AND NOT {_IS_SYNTHETIC_SQL}) AS readable_turns,
          MIN(ts) AS started_at,
          MAX(ts) AS last_at
        FROM turns
        {where}
        GROUP BY session_id, framework_id
        ORDER BY last_at DESC
        LIMIT @limit OFFSET @offset
    """
    params.update({"limit": limit, "offset": offset, "synthetic": list(SYNTHETIC_CONTENT)})
    return [dict(r) for r in run_query(sql, params=params)]


def session_transcript(session_id: str) -> list[dict[str, Any]]:
    """Every turn of one conversation, in order — the drill-in.

    Ordered by ``turn_index`` with ``ts`` as the tiebreak: ``turn_index`` is the
    emitter's own counter and is the correct order, but it is SAFE_CAST from
    JSON and can be NULL on a malformed row, which would otherwise scatter such
    rows arbitrarily through the transcript.
    """
    sql = f"""
        WITH turns AS ({_turns_cte()})
        SELECT ts, turn_index, role, content, model, framework_id, tutor_id,
               persona_id, class_id, activity_id, interaction_style,
               teaching_source, group_id, skill_id, revision, app_version,
               {_IS_SYNTHETIC_SQL} AS is_synthetic
        FROM turns
        WHERE session_id = @session_id AND {_STUDENT_ONLY}
        ORDER BY turn_index NULLS LAST, ts
        LIMIT {MAX_TRANSCRIPT_TURNS}
    """
    return [dict(r) for r in run_query(sql, params={"session_id": session_id, "synthetic": list(SYNTHETIC_CONTENT)})]


#: Ceiling on work rows in one timeline. A table pushes per cell commit, so a
#: long lesson can produce hundreds; each carries a snapshot, so this bounds the
#: payload as well as the query.
MAX_TIMELINE_WORK = 2000


def _work_cte() -> str:
    """Projection over the raw workbench sink table — the ``workbench_events``
    view's SELECT list, inlined for the same reason as :func:`_turns_cte` (dev
    has no views). ``JSON_VALUE`` throughout, so the three 1.1.136 M0 columns
    read as NULL on every row written before they existed instead of failing
    the query."""
    j = 'JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.{}")'
    return f"""
      SELECT
        timestamp AS ts,
        {j.format("group_id")} AS group_id,
        {j.format("session_id")} AS session_id,
        {j.format("skill_id")} AS skill_id,
        {j.format("server")} AS server,
        {j.format("tool")} AS tool,
        {j.format("field")} AS field,
        {j.format("value")} AS value,
        {j.format("activity_id")} AS activity_id,
        {j.format("class_id")} AS class_id,
        {j.format("label")} AS label,
        {j.format("revision")} AS revision
      FROM {table_ref(WORKBENCH_EVENT_TABLE)}
    """


def _tool_calls_cte() -> str:
    """Projection over the raw ``aipla_tool_call`` table (1.1.152 M1b): the
    ``tool_calls`` view's SELECT list, inlined for the same reason as
    :func:`_turns_cte`. That view is behind its own terraform flag and dev has
    no views at all, so a reader bound to it would fail exactly where the data
    first appears. ``test_tool_calls_projection_matches_view`` holds the two in
    lockstep.

    ⚠️ The raw table does not exist until an environment's first tool-call
    write, so a query over this CTE fails with ``Not found`` before then. That is
    an honest error rather than an empty answer; do not catch it into one.

    ``turn_index`` joins ``turns.turn_index`` on ``session_id`` (same
    attribution as ``tools_called``). ``args`` / ``result`` are JSON strings,
    non-NULL only for ``calculate`` / ``show_calculation``.
    """
    j = 'JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.{}")'
    return f"""
      SELECT
        timestamp AS ts,
        {j.format("group_id")} AS group_id,
        {j.format("session_id")} AS session_id,
        {j.format("skill_id")} AS skill_id,
        {j.format("invocation_id")} AS invocation_id,
        SAFE_CAST(SAFE_CAST({j.format("turn_index")} AS FLOAT64) AS INT64) AS turn_index,
        SAFE_CAST(SAFE_CAST({j.format("call_index")} AS FLOAT64) AS INT64) AS call_index,
        {j.format("tool")} AS tool,
        SAFE_CAST({j.format("ok")} AS BOOL) AS ok,
        {j.format("error")} AS error,
        {j.format("args")} AS args,
        {j.format("result")} AS result,
        {j.format("calc_id")} AS calc_id,
        {j.format("class_id")} AS class_id,
        {j.format("activity_id")} AS activity_id,
        {j.format("revision")} AS revision,
        {j.format("app_version")} AS app_version
      FROM {table_ref(TOOL_CALL_TABLE)}
    """


def _timeline_turns(session_id: str, group_id: str | None) -> list[dict[str, Any]]:
    group_clause = " AND group_id = @group_id" if group_id else ""
    sql = f"""
        WITH turns AS ({_turns_cte()})
        SELECT ts, turn_index, role, content, model, latency_ms, framework_id,
               tutor_id, class_id, activity_id, group_id,
               {_IS_SYNTHETIC_SQL} AS is_synthetic
        FROM turns
        WHERE session_id = @session_id AND {_STUDENT_ONLY}{group_clause}
        ORDER BY turn_index NULLS LAST, ts
        LIMIT {MAX_TRANSCRIPT_TURNS}
    """
    params: dict[str, Any] = {"session_id": session_id, "synthetic": list(SYNTHETIC_CONTENT)}
    if group_id:
        params["group_id"] = group_id
    return [dict(r) for r in run_query(sql, params=params)]


def _timeline_work(session_id: str, group_id: str | None) -> list[dict[str, Any]]:
    group_clause = " AND group_id = @group_id" if group_id else ""
    sql = f"""
        WITH work AS ({_work_cte()})
        SELECT ts, server, tool, field, value, label, activity_id, class_id
        FROM work
        WHERE session_id = @session_id{group_clause}
        ORDER BY ts
        LIMIT {MAX_TIMELINE_WORK}
    """
    params: dict[str, Any] = {"session_id": session_id}
    if group_id:
        params["group_id"] = group_id
    return [dict(r) for r in run_query(sql, params=params)]


def _student_anchor_times(turns: list[dict[str, Any]]) -> list[Any]:
    """When each turn actually HAPPENED, as far as the log can say.

    ⚠️ A turn's ``ts`` is when it was LOGGED, and every turn of an invocation is
    logged together, after the tutor has answered — so a student's message
    carries its reply's time. Interleaved naively, table edits made while the
    tutor was thinking would sort BEFORE the question that preceded them. The
    tutor turn's ``latency_ms`` is exactly the gap back to the student event
    that triggered it, so the student turn is re-anchored at ``tutor.ts -
    latency``. Where there is no latency (rows before 2026-09-11), the logged
    time stands. Monotonic by construction, so turn order is never changed.
    """
    from datetime import timedelta

    anchors: list[Any] = [t.get("ts") for t in turns]
    for i, turn in enumerate(turns):
        if turn.get("role") != ROLE_STUDENT or i + 1 >= len(turns):
            continue
        nxt = turns[i + 1]
        lat, nts = nxt.get("latency_ms"), nxt.get("ts")
        if nxt.get("role") == ROLE_TUTOR and isinstance(lat, int) and nts is not None and hasattr(nts, "tzinfo"):
            anchors[i] = nts - timedelta(milliseconds=lat)
    # Never let a re-anchor move a turn before its predecessor.
    for i in range(1, len(anchors)):
        if anchors[i] is not None and anchors[i - 1] is not None and anchors[i] < anchors[i - 1]:
            anchors[i] = anchors[i - 1]
    return anchors


def session_timeline(session_id: str, *, group_id: str | None = None) -> dict[str, Any]:
    """One conversation with the work it was about, interleaved (1.1.136 M1).

    ``items`` are the transcript's turns (``kind: "turn"``) and the group's
    workbench events (``kind: "work"``) in the order they happened. Turns keep
    their transcript order exactly; work is slotted between them by time.

    Two queries, not one ``UNION ALL``, and that is deliberate: the workbench
    sink table exists only once a first event has been written, so on a fresh
    environment a union would fail the WHOLE read and the researcher would lose
    the transcript over the absence of something optional. The turns query
    raises (the route reports a 503 — never an empty transcript); the work query
    degrades to ``workStatus: "unreadable"``, which the UI states rather than
    rendering as "no work was done" (the deploy-status footgun).

    ``group_id`` narrows both reads to one group: the teacher group report passes
    its group code so a session id from another group returns nothing.
    """
    turns = _timeline_turns(session_id, group_id)
    work_status = "ok"
    try:
        work = _timeline_work(session_id, group_id)
    except Exception as exc:  # optional half — reported, not raised
        log.warning("session_timeline: workbench read failed (%s): %s", type(exc).__name__, exc)
        work, work_status = [], "unreadable"

    anchors = _student_anchor_times(turns)
    items: list[dict[str, Any]] = []
    wi = 0
    for turn, anchor in zip(turns, anchors, strict=True):
        while wi < len(work) and anchor is not None and work[wi].get("ts") is not None and work[wi]["ts"] < anchor:
            items.append({"kind": "work", **work[wi]})
            wi += 1
        items.append({"kind": "turn", **{k: v for k, v in turn.items() if k != "latency_ms"}})
    items.extend({"kind": "work", **w} for w in work[wi:])
    return {"items": items, "workStatus": work_status, "turnCount": len(turns), "workCount": len(work)}


def export_turns(
    *,
    framework: str | None = None,
    class_id: str | None = None,
    activity_id: str | None = None,
    limit: int = MAX_LIMIT,
) -> list[dict[str, Any]]:
    """Flat turn rows for CSV/JSONL export of whatever the current filter shows.

    Turn-level rather than session-level: an export a researcher can code by
    hand needs the text, and a session rollup has none.
    """
    limit = max(1, min(int(limit), MAX_LIMIT))
    where, params = _filter_sql(framework, class_id, activity_id)
    sql = f"""
        WITH turns AS ({_turns_cte()})
        SELECT ts, session_id, group_id, turn_index, role, content,
               framework_id, tutor_id, persona_id, class_id, activity_id,
               interaction_style, teaching_source, model, token_in, token_out,
               group_talk_injected, trigger, reply_words, reply_sentences, reply_questions,
               skill_id, revision, app_version
        FROM turns
        {where}
        ORDER BY ts DESC
        LIMIT @limit
    """
    params["limit"] = limit
    return [dict(r) for r in run_query(sql, params=params)]


__all__ = [
    "MAX_LIMIT",
    "SYNTHETIC_CONTENT",
    "UNASSIGNED",
    "excluded_counts",
    "export_turns",
    "framework_tabs",
    "list_sessions",
    "session_timeline",
    "session_transcript",
]
