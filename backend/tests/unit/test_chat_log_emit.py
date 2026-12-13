"""Unit tests for the chat-log structured emitters (SEQUENCE 1.2, M1).

Contract: emit_chat_turn / emit_workbench_event write Cloud Logging
structured entries whose jsonPayload keys EXACTLY match the BigQuery views
(infrastructure/modules/chat-logs/views.tf). Keyed only by anonymous
group_id (ADR-001). Never raise into the caller.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from observability import chat_log

TURN_KW = {
    "group_id": "bold-kazoo-87",
    "session_id": "sess-1",
    "skill_id": "boldkast",
    "turn_index": 0,
    "role": "student",
    "content": "why does it go further at 45 degrees?",
}

WB_KW = {
    "group_id": "bold-kazoo-87",
    "session_id": "sess-1",
    "skill_id": "boldkast",
    "server": "boldkast",
    "tool": "sim",
    "field": "v0",
    "value": "17.5",
}

# Keys the BigQuery views select from jsonPayload — the emitter must produce
# exactly these (no more, no fewer) so the flattened views line up.
CHAT_TURN_KEYS = {
    "group_id",
    "session_id",
    "skill_id",
    "turn_index",
    "role",
    "content",
    "model",
    "token_in",
    "token_out",
    "latency_ms",
    "teacher_focus",
    # What the conversation was taught WITH (TUTOR-5, 2026-09-11). Resolved once
    # in create_agent and carried to the emitter, so the log records the same
    # context the tutor's prompt was built from rather than a second derivation.
    "tutor_id",
    # 1.1.92 M0 — which edit of the tutor taught; (tutor_id, tutor_version) is the arm.
    "tutor_version",
    "framework_id",
    "persona_id",
    "class_id",
    "activity_id",
    "interaction_style",
    # 'tutor' (a Tutor object decided) vs 'fields' (the pre-tutor activity/class
    # fields did) — the difference between a deliberate choice and a default.
    "teaching_source",
    # 1.1.152 M1a — which tools this tutor reply called; NULL = not recorded.
    "tools_called",
    "tool_call_count",
    # 1.1.142 M4 — why a reply ran on the smart tier; NULL = default / not recorded.
    "model_route",
    # group-talk-to-tutor M1 — the group's recorded talk was in this reply's prompt.
    "group_talk_injected",
    # 1.1.162 M2 — what triggered this turn (student | greet | sim_event | ...).
    "trigger",
    # 1.1.171 M4 — deterministic tutor-reply length metrics (NULL on student rows).
    "reply_words",
    "reply_sentences",
    "reply_questions",
    # A/B arm key — which build produced the row (see _version_fields).
    "revision",
    "app_version",
}
WB_EVENT_KEYS = {
    "group_id",
    "session_id",
    "skill_id",
    "server",
    "tool",
    "field",
    "value",
    # 1.1.136 M0 — what the event was: which activity/class, and the trust-card
    # text the student saw.
    "activity_id",
    "class_id",
    "label",
    "revision",
    "app_version",
}

# Anything resembling student PII must never appear (ADR-001).
FORBIDDEN_KEYS = {"email", "name", "student_name", "uid", "owner_uid", "user_id", "ip", "student"}


def test_emit_chat_turn_payload_shape():
    gl = MagicMock()
    with patch.object(chat_log, "_get_logger", return_value=gl):
        chat_log.emit_chat_turn(
            **TURN_KW,
            model="gemini-2.5-flash",
            token_in=12,
            token_out=40,
            latency_ms=620,
            teacher_focus="emphasise range vs angle",
        )
    gl.log_struct.assert_called_once()
    payload = gl.log_struct.call_args.args[0]
    assert set(payload.keys()) == CHAT_TURN_KEYS
    assert payload["group_id"] == "bold-kazoo-87"
    assert payload["role"] == "student"
    assert payload["turn_index"] == 0


def test_emit_chat_turn_uses_correct_log_id():
    captured = {}

    def fake_get_logger(log_id):
        captured["log_id"] = log_id
        return MagicMock()

    with patch.object(chat_log, "_get_logger", side_effect=fake_get_logger):
        chat_log.emit_chat_turn(**TURN_KW)
    assert captured["log_id"] == chat_log.LOG_ID_CHAT_TURN == "aipla_chat_turn"


def test_emit_chat_turn_no_pii():
    gl = MagicMock()
    with patch.object(chat_log, "_get_logger", return_value=gl):
        chat_log.emit_chat_turn(**TURN_KW)
    payload = gl.log_struct.call_args.args[0]
    assert not (set(payload.keys()) & FORBIDDEN_KEYS)
    assert "group_id" in payload


def test_emit_chat_turn_never_raises_on_client_error():
    gl = MagicMock()
    gl.log_struct.side_effect = RuntimeError("BigQuery sink unreachable")
    with patch.object(chat_log, "_get_logger", return_value=gl):
        # Must not propagate.
        chat_log.emit_chat_turn(**TURN_KW)


def test_emit_chat_turn_noop_when_no_logger():
    with patch.object(chat_log, "_get_logger", return_value=None):
        # No logger (LOCAL_MODE / no creds) — silent no-op, no raise.
        chat_log.emit_chat_turn(**TURN_KW)


def test_get_logger_none_in_local_mode():
    chat_log._clients.clear()
    with patch.object(chat_log, "is_local_mode", return_value=True):
        assert chat_log._get_logger(chat_log.LOG_ID_CHAT_TURN) is None


def test_emit_workbench_event_payload_shape():
    gl = MagicMock()
    with patch.object(chat_log, "_get_logger", return_value=gl):
        chat_log.emit_workbench_event(**WB_KW)
    gl.log_struct.assert_called_once()
    payload = gl.log_struct.call_args.args[0]
    assert set(payload.keys()) == WB_EVENT_KEYS
    assert payload["server"] == "boldkast"
    assert payload["value"] == "17.5"


def test_emit_workbench_event_uses_correct_log_id():
    captured = {}
    with patch.object(chat_log, "_get_logger", side_effect=lambda lid: captured.update(log_id=lid) or MagicMock()):
        chat_log.emit_workbench_event(**WB_KW)
    assert captured["log_id"] == chat_log.LOG_ID_WORKBENCH_EVENT == "aipla_workbench_event"


def test_emit_workbench_event_stringifies_complex_value():
    gl = MagicMock()
    with patch.object(chat_log, "_get_logger", return_value=gl):
        chat_log.emit_workbench_event(**{**WB_KW, "value": {"x": 1, "y": 2}})
    payload = gl.log_struct.call_args.args[0]
    # value column is STRING in the view — complex values must be serialised.
    assert isinstance(payload["value"], str)


def test_emit_workbench_event_coerces_list_field_to_scalar_string():
    """Regression for the aipla-chat-logs BQ sink failure: a sim state-change
    passes its ``changed`` key ARRAY as ``field``, but the BQ ``field`` column
    is a non-repeated STRING. The emitter must join it to a scalar — otherwise
    the sink rejects every row with 'Array specified for non-repeated field'."""
    gl = MagicMock()
    with patch.object(chat_log, "_get_logger", return_value=gl):
        chat_log.emit_workbench_event(**{**WB_KW, "field": ["v0", "theta"]})
    payload = gl.log_struct.call_args.args[0]
    assert payload["field"] == "v0,theta"
    assert isinstance(payload["field"], str)


def test_emit_workbench_event_never_raises_on_client_error():
    gl = MagicMock()
    gl.log_struct.side_effect = RuntimeError("down")
    with patch.object(chat_log, "_get_logger", return_value=gl):
        chat_log.emit_workbench_event(**WB_KW)


# --- group_code_from_owner_uid (M2) ---


def test_group_code_from_owner_uid():
    f = chat_log.group_code_from_owner_uid
    assert f("anon-bold-kazoo-87-ab12cd") == "bold-kazoo-87"
    assert f("anon-grp1-deadbeef") == "grp1"
    assert f("workshop-user") is None
    assert f("some-firebase-uid") is None  # doesn't start with anon-
    assert f("") is None
    assert f(None) is None
    assert f("anon-") is None  # malformed: no trailing hex segment


# --- after-agent chat-turn emission (M2) ---


class _FakePart:
    def __init__(self, text):
        self.text = text


class _FakeContent:
    def __init__(self, parts):
        self.parts = parts


class _FakeEvent:
    def __init__(self, author, text, invocation_id="inv-1"):
        self.author = author
        self.content = _FakeContent([_FakePart(text)]) if text is not None else None
        self.usage_metadata = None
        self.invocation_id = invocation_id


class _FakeSession:
    def __init__(self, events, id="sess-1"):
        self.events = events
        self.id = id


class _FakeCtx:
    def __init__(self, session, state, invocation_id=None):
        self.session = session
        self.state = state
        # CallbackContext.invocation_id may not exist on older ADK versions;
        # leave unset to exercise the events[-1] fallback when None.
        if invocation_id is not None:
            self.invocation_id = invocation_id


def test_after_agent_emits_only_current_invocation_events():
    """Filter by invocation_id — robust to event compaction (the original cursor bug)."""
    from adk.callbacks import make_after_agent_response

    # Mixed invocations in session.events: prior turns + this turn. Only THIS
    # invocation's events must emit (compaction/prior turns aren't re-emitted).
    events = [
        _FakeEvent("user", "old user msg", invocation_id="inv-prior"),
        _FakeEvent("model", "old reply", invocation_id="inv-prior"),
        _FakeEvent("user", "hello", invocation_id="inv-current"),
        _FakeEvent("model", "hi there", invocation_id="inv-current"),
    ]
    ctx = _FakeCtx(_FakeSession(events), {}, invocation_id="inv-current")
    mock_emit = MagicMock()
    with patch.object(chat_log, "emit_chat_turn", mock_emit):
        make_after_agent_response("anon-bold-kazoo-87-ab12", "boldkast")(ctx)
    assert mock_emit.call_count == 2
    assert [c.kwargs["role"] for c in mock_emit.call_args_list] == ["student", "tutor"]
    # turn_index is the event index in session.events (NOT a per-turn counter).
    assert [c.kwargs["turn_index"] for c in mock_emit.call_args_list] == [2, 3]


def test_after_agent_falls_back_to_latest_event_invocation_id():
    """When CallbackContext has no invocation_id, use the latest event's."""
    from adk.callbacks import make_after_agent_response

    events = [
        _FakeEvent("user", "older", invocation_id="inv-prior"),
        _FakeEvent("user", "hello", invocation_id="inv-cur"),
        _FakeEvent("model", "hi", invocation_id="inv-cur"),
    ]
    ctx = _FakeCtx(_FakeSession(events), {})  # no invocation_id on ctx -> fallback
    mock_emit = MagicMock()
    with patch.object(chat_log, "emit_chat_turn", mock_emit):
        make_after_agent_response("anon-bold-kazoo-87-ab12", "boldkast")(ctx)
    assert mock_emit.call_count == 2
    assert [c.kwargs["turn_index"] for c in mock_emit.call_args_list] == [1, 2]


def test_after_agent_emits_non_anon_owner_WITH_content():
    """CONTRACT CHANGED 2026-08-12 (ACCESS-1 Ring 3).

    This used to assert `call_count == 0` — a non-anonymous owner (teacher,
    workshop stub) was dropped entirely. That protected student PII, but far too
    broadly: it also threw away the token counts, so the co-pilot,
    analytics-chat and manage-class produced NO cost telemetry at all and the
    most tool-heavy skills in the product were invisible to every spend view.

    The turn is now emitted under the billing identity the budget enforcer
    meters on. Since 2026-09-30 it also carries the transcript — a co-pilot
    turn nobody can read cannot be debugged. The `teacher:` prefix keeps it out
    of the research lens.
    """
    from adk.callbacks import make_after_agent_response

    ctx = _FakeCtx(_FakeSession([_FakeEvent("user", "hello")]), {})
    mock_emit = MagicMock()
    with patch.object(chat_log, "emit_chat_turn", mock_emit):
        make_after_agent_response("workshop-user", "boldkast")(ctx)

    assert mock_emit.call_count == 1
    kwargs = mock_emit.call_args_list[0].kwargs
    assert kwargs["group_id"] == "teacher:workshop-user"
    assert kwargs["content"] == "hello"


def test_after_agent_no_chatlog_without_owner_skill():
    from adk.callbacks import make_after_agent_response

    ctx = _FakeCtx(_FakeSession([_FakeEvent("user", "hello")]), {})
    mock_emit = MagicMock()
    with patch.object(chat_log, "emit_chat_turn", mock_emit):
        make_after_agent_response()(ctx)  # back-compat: no args -> no chat-logging
    assert mock_emit.call_count == 0


def test_after_agent_skips_state_delta_only_events():
    from adk.callbacks import make_after_agent_response

    # Second event has no content (e.g. an iframe-context state-delta event).
    events = [_FakeEvent("user", "real question"), _FakeEvent("user", None)]
    ctx = _FakeCtx(_FakeSession(events), {})
    mock_emit = MagicMock()
    with patch.object(chat_log, "emit_chat_turn", mock_emit):
        make_after_agent_response("anon-grp-1-xx", "boldkast")(ctx)
    assert mock_emit.call_count == 1  # only the text event emitted


def test_after_agent_prefers_real_group_id():
    from adk.callbacks import make_after_agent_response

    # owner_uid is the hyphen-stripped synthetic uid; the real display code
    # (user.group_id) is passed and MUST win so BQ keys by 'aipla-demo-1'.
    ctx = _FakeCtx(_FakeSession([_FakeEvent("user", "hi")]), {})
    mock_emit = MagicMock()
    with patch.object(chat_log, "emit_chat_turn", mock_emit):
        make_after_agent_response("anon-aiplademo1-abc", "boldkast", "aipla-demo-1")(ctx)
    assert mock_emit.call_args.kwargs["group_id"] == "aipla-demo-1"


def test_after_agent_falls_back_to_derived_group_when_no_real():
    from adk.callbacks import make_after_agent_response

    ctx = _FakeCtx(_FakeSession([_FakeEvent("user", "hi")]), {})
    mock_emit = MagicMock()
    with patch.object(chat_log, "emit_chat_turn", mock_emit):
        make_after_agent_response("anon-aiplademo1-abc", "boldkast")(ctx)  # no real group_id
    # Derived (cleaned) form — still emits, just hyphen-stripped.
    assert mock_emit.call_args.kwargs["group_id"] == "aiplademo1"


# --- emit_voice_cost (1.1.9 voice-cost integration) -------------------------

VOICE_COST_KEYS = {"group_id", "kind", "provider", "units", "cost_usd", "skill_id", "session_id"}


def test_emit_voice_cost_payload_shape():
    gl = MagicMock()
    with patch.object(chat_log, "_get_logger", return_value=gl):
        chat_log.emit_voice_cost(
            group_id="bold-kazoo-87",
            kind="tts",
            provider="gcp_chirp3hd",
            units=420,
            cost_usd=0.0126,
            skill_id="boldkast",
        )
    gl.log_struct.assert_called_once()
    payload = gl.log_struct.call_args.args[0]
    assert set(payload.keys()) == VOICE_COST_KEYS
    assert payload["group_id"] == "bold-kazoo-87"
    assert payload["kind"] == "tts"
    assert payload["cost_usd"] == 0.0126
    assert payload["session_id"] is None  # optional, defaults None


def test_emit_voice_cost_uses_correct_log_id():
    captured = {}

    def fake_get_logger(log_id):
        captured["log_id"] = log_id
        return MagicMock()

    with patch.object(chat_log, "_get_logger", side_effect=fake_get_logger):
        chat_log.emit_voice_cost(group_id="g", kind="stt", provider="gemini", units=3000, cost_usd=0.11)
    assert captured["log_id"] == chat_log.LOG_ID_VOICE_COST == "aipla_voice_cost"


def test_emit_voice_cost_no_pii():
    gl = MagicMock()
    with patch.object(chat_log, "_get_logger", return_value=gl):
        chat_log.emit_voice_cost(group_id="g", kind="stt", provider="gemini", units=1, cost_usd=0.0)
    payload = gl.log_struct.call_args.args[0]
    assert not (set(payload.keys()) & FORBIDDEN_KEYS)


def test_emit_voice_cost_never_raises_and_noops():
    gl = MagicMock()
    gl.log_struct.side_effect = RuntimeError("sink unreachable")
    with patch.object(chat_log, "_get_logger", return_value=gl):
        chat_log.emit_voice_cost(group_id="g", kind="tts", provider="x", units=1, cost_usd=0.0)
    with patch.object(chat_log, "_get_logger", return_value=None):
        chat_log.emit_voice_cost(group_id="g", kind="tts", provider="x", units=1, cost_usd=0.0)


# --- Version stamping (A/B arm key) ---------------------------------------
#
# Every research row must record WHICH BUILD produced it. Cloud Run traffic tags
# route to revisions, so `revision` is what separates two versions serving side
# by side. This is unrecoverable if missed: you cannot backfill which build
# answered a turn that has already been logged.


def test_chat_turn_records_the_build_that_produced_it(monkeypatch):
    monkeypatch.setenv("K_REVISION", "aipla-v01-frontend-00004-flv")
    monkeypatch.setenv("APP_VERSION", "v0.1.4")
    gl = MagicMock()
    with patch.object(chat_log, "_get_logger", return_value=gl):
        chat_log.emit_chat_turn(**TURN_KW)
    payload = gl.log_struct.call_args.args[0]
    assert payload["revision"] == "aipla-v01-frontend-00004-flv"
    assert payload["app_version"] == "v0.1.4"


def test_workbench_event_records_the_build_too(monkeypatch):
    # Workbench interactions are research data as much as chat turns; segmenting
    # an experiment by arm has to work across both surfaces or the analysis is
    # split-brained.
    monkeypatch.setenv("K_REVISION", "rev-2")
    monkeypatch.setenv("APP_VERSION", "v0.2.0")
    gl = MagicMock()
    with patch.object(chat_log, "_get_logger", return_value=gl):
        chat_log.emit_workbench_event(**WB_KW)
    payload = gl.log_struct.call_args.args[0]
    assert (payload["revision"], payload["app_version"]) == ("rev-2", "v0.2.0")


def test_version_fields_are_null_not_faked_when_unset(monkeypatch):
    # Off Cloud Run (local runs, tests) there is no revision. Emit None rather
    # than a plausible-looking default like "dev": a null is honest and filters
    # cleanly in BigQuery, whereas a fake value silently pollutes an arm.
    monkeypatch.delenv("K_REVISION", raising=False)
    monkeypatch.delenv("APP_VERSION", raising=False)
    gl = MagicMock()
    with patch.object(chat_log, "_get_logger", return_value=gl):
        chat_log.emit_chat_turn(**TURN_KW)
    payload = gl.log_struct.call_args.args[0]
    assert payload["revision"] is None
    assert payload["app_version"] is None


def test_empty_env_is_treated_as_unset(monkeypatch):
    # An unsubstituted Cloud Build variable can land as the empty string; that
    # must read as "unknown", not as an arm named "".
    monkeypatch.setenv("K_REVISION", "")
    monkeypatch.setenv("APP_VERSION", "")
    gl = MagicMock()
    with patch.object(chat_log, "_get_logger", return_value=gl):
        chat_log.emit_chat_turn(**TURN_KW)
    payload = gl.log_struct.call_args.args[0]
    assert payload["revision"] is None and payload["app_version"] is None


# ── what the conversation was taught with (TUTOR-5) ──────────────────────────


def test_teaching_fields_are_emitted_and_match_the_view():
    """The keys must be EXACTLY the columns views.tf selects.

    The module docstring's contract, applied to the fields added on 2026-09-11:
    the flattened view reads `jsonPayload.<key>` by name, so a key renamed here
    and not there produces a silently all-NULL column rather than an error.
    """
    with patch.object(chat_log, "_get_logger") as gl:
        logger = MagicMock()
        gl.return_value = logger
        chat_log.emit_chat_turn(
            **TURN_KW,
            tutor_id="sofie",
            framework_id="esru",
            persona_id="sofie",
            class_id="cls-1",
            activity_id="act-7",
            interaction_style="socratic",
            teaching_source="tutor",
        )
    payload = logger.log_struct.call_args[0][0]
    assert payload["tutor_id"] == "sofie"
    assert payload["framework_id"] == "esru"
    assert payload["persona_id"] == "sofie"
    assert payload["class_id"] == "cls-1"
    assert payload["activity_id"] == "act-7"
    assert payload["interaction_style"] == "socratic"
    assert payload["teaching_source"] == "tutor"


def test_view_selects_every_teaching_key_the_emitter_writes():
    """Guard the lockstep the module docstring demands, mechanically.

    Nothing else checks it. A key added to the payload without a matching line
    in views.tf lands in the raw table and never becomes a column, so the data
    looks present in Cloud Logging and absent in BigQuery — which is exactly
    how someone concludes the pipeline dropped it.
    """
    from pathlib import Path

    views = (Path(__file__).resolve().parents[3] / "infrastructure" / "modules" / "chat-logs" / "views.tf").read_text(
        encoding="utf-8"
    )

    with patch.object(chat_log, "_get_logger") as gl:
        logger = MagicMock()
        gl.return_value = logger
        chat_log.emit_chat_turn(**TURN_KW)
    emitted = set(logger.log_struct.call_args[0][0])

    # Accept BOTH selection styles. The view moved from struct members
    # (`jsonPayload.framework_id`) to `JSON_VALUE(..., "$.framework_id")` on
    # 2026-09-11, because the sink omits never-populated fields from the STRUCT
    # and a struct-member SELECT over an absent one fails the whole view. This
    # guard exists to check that every emitted key IS selected — not how — so it
    # matches either form rather than breaking the next time the style changes.
    missing = [k for k in emitted if f'"$.{k}"' not in views and f"jsonPayload.{k}" not in views]
    assert not missing, (
        f"emit_chat_turn writes key(s) the chat-turn view does not select: {missing}. "
        "Add them to infrastructure/modules/chat-logs/views.tf or they never become columns."
    )


def test_teaching_fields_default_to_null_for_callers_that_have_no_context():
    """Optional on purpose. Rows written before this shipped carry NULL, and a
    caller with no teaching context must log NULL rather than fail — telemetry
    never breaks the chat path."""
    with patch.object(chat_log, "_get_logger") as gl:
        logger = MagicMock()
        gl.return_value = logger
        chat_log.emit_chat_turn(**TURN_KW)
    payload = logger.log_struct.call_args[0][0]
    for key in ("tutor_id", "framework_id", "persona_id", "class_id", "activity_id"):
        assert payload[key] is None


# ── what a workbench event was (1.1.136 M0) ──────────────────────────────────


def test_workbench_event_carries_activity_class_and_label():
    with patch.object(chat_log, "_get_logger") as gl:
        logger = MagicMock()
        gl.return_value = logger
        chat_log.emit_workbench_event(**WB_KW, activity_id="act-7", class_id="cls-1", label="Table shared (3 cells)")
    payload = logger.log_struct.call_args[0][0]
    assert payload["activity_id"] == "act-7"
    assert payload["class_id"] == "cls-1"
    assert payload["label"] == "Table shared (3 cells)"


def test_workbench_event_label_fields_default_to_null():
    """Old callers keep working and log NULL — never a guessed label."""
    with patch.object(chat_log, "_get_logger") as gl:
        logger = MagicMock()
        gl.return_value = logger
        chat_log.emit_workbench_event(**WB_KW)
    payload = logger.log_struct.call_args[0][0]
    for key in ("activity_id", "class_id", "label"):
        assert payload[key] is None


def test_workbench_view_selects_every_key_the_emitter_writes():
    """The workbench twin of the chat-turn lockstep guard: a key emitted but not
    selected by the ``workbench_events`` view lands in the raw table and never
    becomes a column."""
    from pathlib import Path

    views = (Path(__file__).resolve().parents[3] / "infrastructure" / "modules" / "chat-logs" / "views.tf").read_text(
        encoding="utf-8"
    )
    wb_view = views[views.index('table_id            = "workbench_events"') :]
    with patch.object(chat_log, "_get_logger") as gl:
        logger = MagicMock()
        gl.return_value = logger
        chat_log.emit_workbench_event(**WB_KW)
    emitted = set(logger.log_struct.call_args[0][0])
    missing = [k for k in emitted if f'"$.{k}"' not in wb_view]
    assert not missing, f"emit_workbench_event writes key(s) the workbench_events view does not select: {missing}"
