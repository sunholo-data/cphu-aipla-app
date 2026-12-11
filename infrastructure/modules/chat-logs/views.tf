# Flattened views over the sink's raw jsonPayload tables.
#
# The Cloud Logging → BigQuery sink writes the full LogEntry shape, so the
# raw tables expose chat fields under a nested `jsonPayload` RECORD. These
# views present the clean, flat schema that chat-log-pipeline.md documents
# and that summarize_session_bq + the 2.5 rubric query against.
#
# IMPORTANT: the base tables (var.turn_table / var.event_table) are created by
# the sink on the first matching log write, so create_views must stay false
# until data is flowing. Enabled in env/modules.tf since 2026-09-11.
#
# ⚠️ EVERY FIELD IS READ WITH JSON_VALUE, NOT AS A STRUCT MEMBER, and that is
# load-bearing rather than a style choice.
#
# The sink infers the jsonPayload STRUCT from the fields it has actually SEEN
# with a non-null value. A field the emitter always sends as null never appears
# in the schema at all, and `SELECT jsonPayload.latency_ms` over a table that
# has never carried one fails the whole view with
#
#     Error 400: Field name latency_ms does not exist in STRUCT<...>
#
# which is exactly how the first attempt to enable these views failed
# (2026-09-11). `latency_ms` and `teacher_focus` are accepted by emit_chat_turn
# and never passed by its only caller; `tutor_id` / `framework_id` /
# `persona_id` are null until a class has a tutor assigned. So a struct-member
# view is only creatable once every column it names has been populated at least
# once — a chicken-and-egg that makes it un-deployable on a fresh environment
# and breaks retroactively whenever a column is added.
#
# JSON_VALUE reads the raw JSON and returns NULL for an absent path, so the view
# is independent of which fields happen to exist yet. Numbers come back as
# strings and go through SAFE_CAST(... AS FLOAT64) AS INT64 — the raw JSON holds
# integers but the inferred struct types them FLOAT, and a direct INT64 cast of
# "0.0" would fail.
#
# The cost is a per-row JSON parse. For a research dataset queried by humans
# that is the right trade against a view that cannot be created.

resource "google_bigquery_table" "chat_turns" {
  count               = var.create_views ? 1 : 0
  project             = var.project_id
  dataset_id          = google_bigquery_dataset.chat_logs.dataset_id
  table_id            = "chat_turns"
  deletion_protection = false

  description = "Flattened view of chat turns (see chat-log-pipeline.md schema). Source: ${var.turn_table} (sink-created)."

  view {
    use_legacy_sql = false
    query          = <<-SQL
      SELECT
        timestamp                              AS ts,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.group_id") AS group_id,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.session_id") AS session_id,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.skill_id") AS skill_id,
        SAFE_CAST(SAFE_CAST(JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.turn_index") AS FLOAT64) AS INT64) AS turn_index,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.role") AS role,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.content") AS content,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.model") AS model,
        SAFE_CAST(SAFE_CAST(JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.token_in") AS FLOAT64) AS INT64) AS token_in,
        SAFE_CAST(SAFE_CAST(JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.token_out") AS FLOAT64) AS INT64) AS token_out,
        SAFE_CAST(SAFE_CAST(JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.latency_ms") AS FLOAT64) AS INT64) AS latency_ms,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.teacher_focus") AS teacher_focus,
        -- What this conversation was taught WITH (TUTOR-5, 2026-09-11). The
        -- pipeline's first four months recorded skill_id and nothing about the
        -- pedagogy, so "every chat taught with ESRU" was not an answerable
        -- question. These are stamped at emit time in
        -- adk/tutor_resolution.resolve_teaching_context, from the SAME
        -- resolution the tutor's prompt is built from.
        --
        -- ⚠️ NULL on every row written before 2026-09-11, and deliberately not
        -- backfilled. A class's tutor changes over time, so joining
        -- group -> class -> tutor -> framework after the fact files old turns
        -- under arms they never ran under. Treat NULL as "not recorded", never
        -- as "no framework" — `teaching_source` is how you tell the difference
        -- going forward: 'tutor' means a Tutor object decided, 'fields' means
        -- the pre-tutor activity/class fields did.
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.tutor_id") AS tutor_id,
        -- 1.1.92 M0 (2026-09-30): which EDIT of the tutor taught. An edited
        -- tutor bumps its version, so (tutor_id, tutor_version) is the arm.
        -- NULL on every earlier row — unknown, never "version 1".
        SAFE_CAST(SAFE_CAST(JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.tutor_version") AS FLOAT64) AS INT64) AS tutor_version,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.framework_id") AS framework_id,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.persona_id") AS persona_id,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.class_id") AS class_id,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.activity_id") AS activity_id,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.interaction_style") AS interaction_style,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.teaching_source") AS teaching_source,
        -- 1.1.152 M1a (2026-10-26): the tools the tutor called for this reply,
        -- comma-joined in call order, and how many. Each call is credited to
        -- exactly one tutor row, so SUM(tool_call_count) is a true total. On a
        -- tutor row '' / 0 means recorded, and no tools were called. NULL means
        -- not recorded: every earlier row, and every student row.
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.tools_called") AS tools_called,
        SAFE_CAST(SAFE_CAST(JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.tool_call_count") AS FLOAT64) AS INT64) AS tool_call_count,
        -- 1.1.142 M4 (2026-10-26): why the reply ran on the smart tier — failover |
        -- escalation | opt_in. NULL = default route, or not recorded (earlier rows).
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.model_route") AS model_route,
        -- group-talk-to-tutor M1 (2026-11-30): the group's recorded talk was in
        -- this reply's prompt. TRUE / FALSE only on tutor rows of a group-talk
        -- approach in a recording class (FALSE = nothing transcribed in the
        -- window). NULL otherwise, and on every earlier row.
        SAFE_CAST(JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.group_talk_injected") AS BOOL) AS group_talk_injected,
        -- 1.1.162 M2 (2026-12-08): what triggered this turn — student | greet |
        -- sim_event | workbench | idle | stuck | group_talk. NULL on earlier rows.
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.trigger") AS trigger,
        -- 1.1.171 M4 (2026-12-08): deterministic tutor-reply length metrics.
        SAFE_CAST(SAFE_CAST(JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.reply_words") AS FLOAT64) AS INT64) AS reply_words,
        SAFE_CAST(SAFE_CAST(JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.reply_sentences") AS FLOAT64) AS INT64) AS reply_sentences,
        SAFE_CAST(SAFE_CAST(JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.reply_questions") AS FLOAT64) AS INT64) AS reply_questions,
        -- Which build produced this turn. `revision` is Cloud Run's K_REVISION
        -- and is the A/B ARM KEY: traffic tags route to revisions, so when two
        -- versions serve side by side this is what separates the arms. Without
        -- it an experiment is unanalysable after the fact — and unrecoverable,
        -- since you cannot backfill which build answered a past turn.
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.revision") AS revision,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.app_version") AS app_version
      FROM `${var.project_id}.${var.dataset_id}.${var.turn_table}`
    SQL
  }
}

resource "google_bigquery_table" "workbench_events" {
  count               = var.create_views ? 1 : 0
  project             = var.project_id
  dataset_id          = google_bigquery_dataset.chat_logs.dataset_id
  table_id            = "workbench_events"
  deletion_protection = false

  description = "Flattened view of workbench events (see chat-log-pipeline.md schema). Source: ${var.event_table} (sink-created)."

  view {
    use_legacy_sql = false
    query          = <<-SQL
      SELECT
        timestamp                AS ts,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.group_id") AS group_id,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.session_id") AS session_id,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.skill_id") AS skill_id,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.server") AS server,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.tool") AS tool,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.field") AS field,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.value") AS value,
        -- 1.1.136 M0 (2026-09-29): which activity/class, and the trust-card
        -- text the student saw. NULL on every earlier row — not backfilled.
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.activity_id") AS activity_id,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.class_id") AS class_id,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.label") AS label,
        -- A/B arm key — see the chat_turns view for why this matters.
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.revision") AS revision,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.app_version") AS app_version
      FROM `${var.project_id}.${var.dataset_id}.${var.event_table}`
    SQL
  }
}

# 1.1.152 M1b (2026-10-26): one row per tool call the tutor made. Gated on its
# own flag because the base table only exists after the first `aipla_tool_call`
# write, and a view over a missing table fails the whole apply (see the
# variable). `args` / `result` are JSON strings and are non-NULL ONLY for
# `calculate` / `show_calculation` (observability/chat_log.TOOL_CALL_DETAIL_TOOLS):
# no other tool's arguments are logged, because they can quote the student.
# `turn_index` is the chat_turns tutor row the call served, by the same
# attribution as chat_turns.tools_called, so the two join on
# (session_id, turn_index). NULL turn_index = the invocation had no tutor text.
# NULL ok = no response was seen for the call.
resource "google_bigquery_table" "tool_calls" {
  count               = var.create_tool_calls_view ? 1 : 0
  project             = var.project_id
  dataset_id          = google_bigquery_dataset.chat_logs.dataset_id
  table_id            = "tool_calls"
  deletion_protection = false

  description = "Flattened view of tool calls (1.1.152 M1b). Source: ${var.tool_call_table} (sink-created)."

  view {
    use_legacy_sql = false
    query          = <<-SQL
      SELECT
        timestamp AS ts,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.group_id") AS group_id,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.session_id") AS session_id,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.skill_id") AS skill_id,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.invocation_id") AS invocation_id,
        SAFE_CAST(SAFE_CAST(JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.turn_index") AS FLOAT64) AS INT64) AS turn_index,
        SAFE_CAST(SAFE_CAST(JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.call_index") AS FLOAT64) AS INT64) AS call_index,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.tool") AS tool,
        SAFE_CAST(JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.ok") AS BOOL) AS ok,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.error") AS error,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.args") AS args,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.result") AS result,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.calc_id") AS calc_id,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.class_id") AS class_id,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.activity_id") AS activity_id,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.revision") AS revision,
        JSON_VALUE(TO_JSON_STRING(jsonPayload), "$.app_version") AS app_version
      FROM `${var.project_id}.${var.dataset_id}.${var.tool_call_table}`
    SQL
  }
}
