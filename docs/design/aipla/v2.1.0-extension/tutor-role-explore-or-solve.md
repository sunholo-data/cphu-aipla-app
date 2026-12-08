# The activity says whether it is an exploration or a problem to solve, and the student can see which

**Status**: **PROPOSED 2026-12-08** — **1.1.168**. Nothing built
**Priority**: **P2**. Teachers in the 5 Nov workshop could not tell what the tutor's role was, and predicted students would not either. Students have not used the Bohr activity yet, so this is a teacher's prediction, not a measured student problem
**Estimated**: **~1.5–1.75d** (M0 read-only queries, M runs ~0.25d · M1 the field and what the tutor is told ~0.5d · M2 teacher control + student line ~0.5d · M3 stamp on the chat log ~0.25d · M4 one paired check ~0.25d)
**Scope**: Backend: `db/models/activity.py` + `db/models/activity_config.py` (one optional field, mirrored), `protocols/activity_routes.py` (`ActivityUpsert`), `adk/teacher_focus.py` (`_activity_to_config`), a new `adk/task_kind.py` (one block), `adk/agent.py` (one line in the composition), `adk/proactive_greet.py` (one fact line + the opening payload), `adk/tutor_resolution.py` + `observability/chat_log.py` + `infrastructure/modules/chat-logs/views.tf` + `analytics/research_logs.py` (the stamp). Frontend: `hooks/useActivityBuilder.ts`, `components/teacher/ActivityBuilderBody.tsx` (`SummaryBlock`), `components/teacher/activity-wizard/ReviewStep.tsx`, `components/chat/PinnedWelcome.tsx`, `lib/activityOpening.ts`, `messages/{da,en}/{teacher-activities,chat}.json`. No new collection, no new route
**Dependencies**: [1.1.141 activity-persona-precedence](../v1.1.0-feedback/activity-persona-precedence.md) (**shipped**, in `v0.1.106` and `v0.1.118`; this doc sits on the activity side of its line) · [1.1.153 lesson-opening-what-do-i-do](../v1.1.0-feedback/lesson-opening-what-do-i-do.md) (**shipped** in `v0.1.118`; the panel and greeting this adds one line to) · [1.1.111 register-belongs-to-the-approach](../v1.1.0-feedback/register-belongs-to-the-approach.md) (**shipped**; the reason `interaction_style` cannot carry this) · [1.1.92 session-benchmark-tutor-activity](../v1.1.0-feedback/session-benchmark-tutor-activity.md) (M1–M2 **open**; the comparison this stamp feeds) · [1.1.166 tutor-comparison-view](tutor-comparison-view.md) (**proposed** 2026-12-08 in a parallel session; a `task_kind` column is a natural filter there) · [1.1.91 tutors handover](../v1.1.0-feedback/tutors-handover-2026-09-10.md) (the passthrough guarantee)
**Source**: [notes-2026-11-05.md](../../../notes-2026-11-05.md), "Tutor role": *"Teaching and exploration are muddled for students: what exactly is the role? Henrik responded as if it were a numerical problem. How [would it respond to it] as an exploration problem? Make it easier to give teachers tools to compare not just teaching approaches but the role, or the conversation."*
**Created**: 2026-12-08 · **Last Updated**: 2026-12-08

## Keep two problems apart

On the 7 Dec demo the tutor said it had not seen a group's answer to a sim
mission. That was a **state-overwrite bug**: the sim's next push replaced the
completion on one latest-value key. It is fixed in `6b96c013` (on `dev`, not
yet in `v0.1.118`). It is not about the tutor's role and this doc does not
touch it. The commit message names the `sol-jord-maane` sim; it does not name
Henrik.

## What the tutor is told about the kind of task today

**Short answer: nothing that a teacher sets, and three things that disagree.**

1. **Every teacher-built activity runs the `concept-dialogue` skill.** The
   wizard looks it up by name (`frontend/src/app/teacher/activities/new/page.tsx:51`,
   `:185`) and creates every activity with it (`:344`). A Bohr-sim activity
   runs it too. Its body says the task is **not** a problem: *"Unlike a
   problem-set tutor, you are NOT working a numbered exercise with a single
   right answer"* (`backend/skills/templates/concept-dialogue/SKILL.md:106-107`).
2. **The opening block says the opposite.** Whenever an activity has a title
   or goal, the greeting guidance starts *"Today's activity is not
   open-ended — the teacher has set it"* (`backend/adk/proactive_greet.py:76`).
   It means "the topic is fixed". A model can read it as "there is a right
   answer".
3. **The activity's own text decides the rest.** The teaching goal goes into
   `{teacher_focus}` inside the skill body (`backend/adk/teacher_focus.py`,
   `inject_teacher_focus`). A Bohr activity naturally mentions energy levels,
   wavelengths and formulas. *Inferred:* with (1) and (2) pulling both ways,
   the most concrete text wins, and that text is numerical. This is the likely
   mechanism behind "Henrik answered it like a numerical problem". M0 checks
   it against the logged `teacher_focus`.

**What does not carry it:**

- **`interaction_style`.** `_activity_to_config` still defaults it to
  `socratic` (`backend/adk/teacher_focus.py:146`), but since 1.1.111 the style
  no longer reaches the prompt. `inject_interaction_style_preamble`
  (`backend/adk/interaction_style.py:58`) has no caller outside tests; its only
  mention in `agent.py` is a comment (`backend/adk/agent.py:1012`). The column
  `chat_turns.interaction_style` now records the approach's register
  (`backend/adk/tutor_resolution.py:116-125`). It was also a *tone* axis, not a
  task axis.
- **The teaching approach.** Approaches are pedagogy: how to teach within a
  turn. They arrive with the **class** tutor (`resolve_teaching`,
  `backend/adk/tutor_resolution.py:49-86`), and the tutor is picked per class,
  not per activity (handover, "Class-level picker, not per-activity",
  `tutors-handover-2026-09-10.md:150`). One class runs a Bohr exploration on
  Monday and a calculation exercise on Wednesday with the same tutor. So the
  approach cannot say which kind of task today's is.
- **Henrik himself.** The base tutor in git has `frameworkId: null` and
  `interactionStyle: rigorous` (`backend/tutors/henrik.yaml:24-25`). His
  Authentic Dialogue approach is a **prod Firestore assignment** (recorded
  2026-09-30 in `meeting-2026-09-29-followups.md:39`), not part of the base
  tutor. Authentic Dialogue is built on questions "that have no prespecified
  answer" (`backend/frameworks/authentic-dialogue.yaml:31-41`). If it was
  active, the numerical answer came from the activity side, not the approach.
- **Picking another skill.** `problem-set-hints` is the "solve" skill, but it
  is written for one problem (Boldkast, `problem-set-hints/SKILL.md:21-26`)
  and has no `{teacher_focus}` placeholder, so it never receives the
  activity's text (1.1.149 F1).

### Does 1.1.141 already fix it?

**No, and it can make it worse.** 1.1.141 says *the activity says what to
learn and do; the approach says how to teach* (`backend/adk/teaching_precedence.py:43-49`).
That rule is sound, but it does not tell the tutor which kind of task this is.

Worse, a teacher's natural fix is to write *"let them explore, don't calculate
it for them"* in the goal. The 1.1.141 lint is built to flag exactly that as
`answer_policy` (`backend/analytics/teaching_goal_lint.py:45`, `:123`), and
offers to move it to tutor notes. Tutor notes reach the tutor **only when no
approach is teaching** (`backend/adk/teaching_precedence.py:85-87`). For
Henrik on prod, an approach is teaching, so the line is withheld. *Inferred
from code; not observed in a session.*

**Which build ran the Bohr session is still unknown.** `v0.1.106` (the first
tag with 1.1.141, commits `e9168fdd`, `b70f3f99`, `c5c973d3`) was tagged
**2026-11-05 11:29**, the workshop day. The notes recorded test on `v0.1.105`
and prod on `v0.1.99` that day. Both 1.1.141 and 1.1.153 (`95b18cda`) are
ancestors of `v0.1.118`, now on test and prod. M0 settles the version; the
design below does not depend on the answer.

## Decision (proposed)

**One optional field on the activity: `taskKind`, `"explore"` or `"solve"`,
default unset.** It belongs on the activity side of 1.1.141's line. It says
what the students are doing, not how the tutor teaches. That is why it does
not repeat the 1.1.111 mistake of a second pedagogy axis that contradicts the
approach.

Unset means today's behaviour, byte for byte. That is the passthrough
guarantee (handover rule 1): every existing activity composes exactly as
before.

### What the tutor is told (M1)

A new `adk/task_kind.py` returns one short block, or `""` when unset. It is
composed in `adk/agent.py` next to the ILO block (`build_ilo_precedence_block`,
`agent.py:1028`), so it stays **inside** the approach wrapper
(`inject_framework_preamble_with_precedence`, `agent.py:991`). The approach
and the 1.1.141 block still come last. Language-neutral English prose; the
language directive comes from config, as everywhere.

> **explore** — *"## What kind of task this is. The teacher has marked this
> activity as an exploration. There is no single answer the students must
> reach. Progress means noticing, predicting, trying a change and explaining
> what happened. Numbers the students meet in the simulation, a table or a
> calculation are observations to reason about, not results to produce."*
>
> **solve** — *"## What kind of task this is. The teacher has marked this
> activity as a problem to solve. The students are working towards a definite
> result. Progress means a sound method, correct units and a result they can
> check. The activity description says which problem."*

Draft wording, for JB to review (Open decision 4). For `solve` the block
deliberately outranks the skill body's "not a numbered exercise", by position.

The opening facts (`_activity_facts`, `proactive_greet.py:104-147`) gain one
line when set: `- Kind of task: an exploration` / `a problem to solve`. When
`explore` is set, the header `"not open-ended"` (`:76`) is replaced by a
neutral *"the teacher has set this activity"*. Both changes happen only when
the field is set.

### What the teacher does (M2)

One row in the builder's summary block (`SummaryBlock`,
`components/teacher/ActivityBuilderBody.tsx:213-298`), beside *Tutor*,
*Student view* and *Students see first*:

> **Kind of task** · Not set · [Change] → *Explore — no single answer* · *Solve — a result to reach* · *Not set*

The same row in the wizard's "Check and start" step (`ReviewStep.tsx`). No new
step: the wizard stays at three. Teacher copy in
`messages/{da,en}/teacher-activities.json`.

⚠️ **Full-overwrite PATCH.** `taskKind` goes into `ActivityUpsert`,
`useActivityBuilder`'s state, `toSavePayload()` and its `useMemo` deps, and
the duplicate/adopt copy (`activity_routes.py:637`, `:657`). Test: *save an
unrelated edit and the kind survives* (as 1.1.153 did).

### What the student sees (M2)

`build_activity_opening` (`proactive_greet.py:189-204`) adds
`taskKind` to the `opening` block. `PinnedWelcome` renders one line from
`messages/{da,en}/chat.json`, in `activity.language`. No string is built in
Python.

> da: **Udforskning** — der er ikke ét rigtigt svar. Prøv jer frem, og sig hvad I ser.
> en: **Exploration** — there is no single right answer. Try things and say what you see.
>
> da: **Opgave** — I skal nå frem til et resultat. Tutoren hjælper jer undervejs.
> en: **Problem** — you are working towards a result. The tutor helps you on the way.

The greeting already names the tutor as an AI that helps students think
(`proactive_greet.py:83-85`). With the fact line above, sentence 2 can name the
kind of task. When unset, nothing changes on screen.

### What researchers can compare (M3)

Stamp `task_kind` on every chat turn, like `tutor_version`: on
`TeachingContext` (`tutor_resolution.py:243-252`), into `emit_chat_turn`
(`observability/chat_log.py:120`, the pattern at `:140` and `:190`), one
`JSON_VALUE` line in `views.tf` (beside `:82`), and the projection in
`analytics/research_logs.py:115`. `test_research_logs_sql.py`
(`test_projection_selects_every_field_the_view_does`) fails until both match.
Needs `make tf-apply` on test and prod for the view.

That is the "compare the role" ask, without a new tool: a researcher
duplicates an activity, flips the kind, and the same tutor runs both. The
1.1.92 matrix (M1, open) can then split by `task_kind`. Stamped at emit time,
not joined later, because an activity can be edited (TUTOR-5's reasoning).

### M4 — one paired check (~0.25d)

Duplicate the Bohr activity (or a built-in sim activity if M0 cannot find it)
as `explore` and `solve`. Preview both with the same tutor on dev. Ask the same
three student questions, including *"what is the wavelength?"*. Paste both
transcripts here. Pass: the explore version answers a numeric question by
connecting it to what the student observes; the solve version works the
method with units. This is a smoke check, not evidence; evidence is 1.1.92.

## M0 — read-only queries for M to run (~0.25d)

No code. I did not run these.

1. **Which build and tutor ran the Bohr session?** Run in prod, then test.
   (Dev has no `chat_turns` view; query the raw sink table the way
   `analytics/research_logs.py` does.) Teacher turns are logged as
   `teacher:<uid>` since 2026-09-30 (`adk/callbacks/session.py:248-273`), so a
   teacher-only session is visible.

   ```sql
   SELECT app_version, revision, skill_id, tutor_id, persona_id, framework_id,
          activity_id, COUNTIF(role = 'student') AS student_turns,
          COUNTIF(role = 'tutor') AS tutor_turns, MIN(ts) AS first, MAX(ts) AS last
   FROM `aipla-prod-2026.chat_logs.chat_turns`
   WHERE DATE(ts, 'Europe/Copenhagen') = '2026-11-05'
     AND (persona_id = 'henrik' OR tutor_id LIKE 'henrik%')
   GROUP BY 1, 2, 3, 4, 5, 6, 7
   ORDER BY first;
   ```

   If `app_version` is older than `v0.1.106`, 1.1.141 was not there. The
   design stands either way, for the reasons above.
2. **What was the tutor told, and what did it say?** For the `activity_id`
   from (1):
   ```sql
   SELECT session_id, turn_index, role, content, teacher_focus
   FROM `aipla-prod-2026.chat_logs.chat_turns`
   WHERE activity_id = '<from 1>' AND DATE(ts, 'Europe/Copenhagen') = '2026-11-05'
   ORDER BY session_id, turn_index;
   ```
   Look for: does `teacher_focus` ask for calculation? Did the student ask a
   numeric question first, or did the tutor go numeric on its own?
3. **Is Henrik still on Authentic Dialogue on prod?** `make deploy-status`
   prints the `assign` line.
4. **Optional, sizing:** how many prod activities have goals that read as
   exploration vs calculation? A by-eye pass over `teacher_focus` values for
   the last 30 days is enough. It decides whether the default (Open decision 2)
   matters.

## Tests

- Unit: `build_task_kind_block` returns `""` for unset and each text for each
  value.
- **Passthrough**, the one that matters: extend
  `test_teaching_precedence_reaches_the_model.py`. With `taskKind` unset, the
  composed instruction is byte-identical to today; with it set, the block sits
  before the approach preamble and the 1.1.141 block still follows the
  preamble.
- Opening: `_activity_facts` byte-identical when unset; the fact line and the
  neutral header when set. `build_activity_opening` carries `taskKind`.
- Frontend: the summary row saves and reloads; an unrelated edit keeps it;
  `PinnedWelcome` renders the line in the activity's language and nothing when
  unset. `make check-i18n` passes (no Danish in code).
- Chat log: the projection test above; `make check-client-api` stays green
  (no new client function).

## Out of scope

- Per-turn detection of the task kind from text. Authoring time is the lever,
  as 1.1.141 concluded.
- Changing the approaches. That is the researchers' remit (1.1.91).
- A comparison UI. 1.1.92 M1 owns it; this adds the column it needs.
- Holding calculator results for `solve` (1.1.152's `calculationResults` is
  per skill, `db/models/__init__.py:248`).
- The 7 Dec mission bug (`6b96c013`).

## Open decisions

| Question | Who decides | Options | Recommendation | What it blocks |
|---|---|---|---|---|
| 1. Two kinds, or more (e.g. *practice*, *discuss*)? | M + JB | (a) explore / solve; (b) add practice; (c) free text | (a). Two kinds answer the 5 Nov report; a third can be added without migration because unset stays the default | M1 enum, M2 copy |
| 2. Default for new activities | M | (a) unset, teacher may set it; (b) the wizard requires a choice; (c) default to explore, matching `concept-dialogue` | (a). Keeps every existing and new activity byte-identical until a teacher chooses. Revisit after M0 (4) | M2 |
| 3. Show the kind to students, and where | JB | (a) panel line + greeting; (b) panel only; (c) tutor-only | (a). The 5 Nov complaint was that *students* cannot tell the role. One line, unset shows nothing | M2 student half |
| 4. Wording of the two tutor blocks, and the clash with some approaches (Authentic Dialogue wants questions with no prespecified answer; a `solve` activity has one) | JB / AR | (a) ship as drafted, the 1.1.141 rule already says the approach decides how; (b) add a line per approach; (c) refuse `solve` with some approaches | (a), and read the M4 transcripts with this question in mind. (c) is a pedagogical call, not a technical one | M1 text |
| 5. Should the 1.1.141 lint stop flagging "explore, don't calculate" lines and point the teacher at the new field instead? | M | (a) no change; (b) one line in the lint prompt: a statement of the task's kind is not a span; (c) a deterministic nudge when the goal says "explore"/"udforsk" and the kind is unset | (a) for now. With the field in place the lint's move is harmless; revisit if M0 shows teachers writing it in the goal | nothing; follow-up |
| 6. Add `task_kind` to the 1.1.92 matrix (and the proposed 1.1.166 comparison view) as a split | AR / JB | (a) yes, as a filter; (b) a full third axis; (c) no | (a). It is a column, not a new arm design | 1.1.92 M1, not this doc |
