# Researchers compare two or more tutors on real classroom sessions

**Status**: **PROPOSED 2026-12-08** — **1.1.166**. Nothing is built. M0 (questions for the master's student, and read-only prod queries for M) comes first
**Priority**: **P1** once M0 is answered. A master's student will compare the two tutors' teaching approaches for this project, and *"let's make sure this is a nice UI for him"* (notes 2026-11-19). Until then it is P2: without his research question, only M1 is safe to build
**Estimated**: **~5–6.5d** in total, but **only M0 + M1 (~3d) are recommended before showing it to him** (M0 questions and queries ~0.25d · M1 arm metrics, balance and export ~2.5–3d · M2 side by side and blind sampling ~1d · M3 judge-lens column ~1–1.5d · M4 read-only research access, only if needed ~1d)
**Scope**: Backend: a new `analytics/tutor_compare.py` (one BigQuery read for session rows, rollup in Python), a new `protocols/research_compare_routes.py` (`/api/research/compare/*`, researcher-gated, off the event loop). Frontend: a new researcher tab `app/teacher/insights/tutors/page.tsx` ("Compare tutors"), `components/teacher/insights/InsightsTabs.tsx` (one tab), `lib/teacherApi.ts` (client functions), `frontend/messages/{da,en}/teacher-research.json` (copy). Reuses `ChatLogTranscript` and the timeline endpoint. No new collection, no new log field
**Dependencies**: [1.1.109 researcher chat-log lens](../v1.1.0-feedback/researcher-chat-log-lens.md) (**shipped**: `analytics/research_logs.py`, the projection and exclusions this reuses) · TUTOR-5 / [1.1.91](../v1.1.0-feedback/tutors-handover-2026-09-10.md) (**shipped**: the teaching stamp on every chat row) · [1.1.92 session-benchmark-tutor-activity](../v1.1.0-feedback/session-benchmark-tutor-activity.md) (**M0 shipped**: `tutor_version` on rows and rubric runs) · [1.1.107 framework-fit-profile](../v1.1.0-feedback/framework-fit-profile.md) (**M0/M5 shipped**: the fidelity judge M3 reads) · 1.1.152 M1a/M1b (**shipped**: `tools_called` on chat rows, `observability/chat_log.py:141-142`, and the `aipla_tool_call` table, `:430`) · [1.1.162 tutor-interjects](tutor-interjects.md) (**proposed**: its M5 `trigger` field becomes one more metric, optional) · the DPIA (plan decision 2, **open**, JB)
**Source**: [notes-2026-11-19.md](../../../notes-2026-11-19.md), actions 1 and 2 and "Checked against the repo": *"We have a master's student who will compare the two tutors' learning approaches for this project. Let's make sure this is a nice UI for him."* Also [notes-2026-11-23-session-feedback.md](../../../notes-2026-11-23-session-feedback.md), "Usage 27–30 November": on 29 Nov the class *Mat IPA (S)* ran 67 short sessions as a 2 × 2 of tutors `sokratisk-tutor-ansigt` and `didaktisk-tutor-ansigt` × two activities. That was **probably a pilot of this comparison** (inferred, not confirmed)
**Created**: 2026-12-08
**Last Updated**: 2026-12-08

## The problem in one paragraph

A researcher can read every conversation, grouped by **teaching approach**. A
researcher cannot put **two tutors** side by side and ask *how did they differ
on the same kind of lesson?* The master's student's whole project is that
question. Today he would have to export rows and rebuild the comparison by
hand, and he would not see the main risk: the two tutors may have run in
different classes, activities or weeks, so any difference could be the class
and not the tutor. This doc designs one researcher page that picks the tutors,
shows how comparable their sessions are, puts the numbers and example
conversations side by side, and exports the lot for analysis.

## What exists today, checked in the code

| Piece | Where | What it gives this design |
|---|---|---|
| Teaching stamp on every chat row | `observability/chat_log.py:120` (`emit_chat_turn`), payload at `:172-206`; called from `adk/callbacks/session.py:350` | `tutor_id`, `tutor_version`, `framework_id`, `persona_id`, `class_id`, `activity_id`, `interaction_style`, `teaching_source`, `tools_called`, `tool_call_count`, `model_route`, plus `revision` / `app_version`. Stamped at emit time, null before 2026-09-11 and never backfilled |
| Which tutor taught | `adk/tutor_resolution.py:65` | An **activity's** tutor wins over the **class's** tutor. So two tutors can run in one class, one per activity |
| The researcher chat-log lens | `analytics/research_logs.py` (`framework_tabs` `:176`, `list_sessions` `:229`, `session_timeline` `:435`, `export_turns` `:473`); routes `protocols/research_logs_routes.py:72-191`; page `app/teacher/insights/conversations/page.tsx` | Conversations **per framework**, transcript plus workbench timeline, CSV/JSONL export. Every read goes through `asyncio.to_thread` (`research_logs_routes.py:63`) and `assert_researcher` |
| Exclusions | `research_logs.py:65` (`teacher:`, `preview:`, `preview-`), `:86` (`[session_start]`) | Teacher chats, tutor previews and "Try as student" groups are not classroom evidence |
| The raw-table projection | `research_logs.py:98` (`_turns_cte`), `:307` (`_work_cte`), `:332` (`_tool_calls_cte`) | Works on dev, which has no views. `_tool_calls_cte` has **no production caller** today (only `tests/unit/test_research_logs_sql.py:51`); this design is its first consumer |
| Cross-class compare | `frontend/src/lib/insightsApi.ts:233` → `protocols/insights_routes.py:176` → `insights/aggregates.py:368` | One row **per class**: active groups, messages, sim runs. It runs four queries per class, in a loop. Not reusable for tutors, and the shape not to copy |
| Tutor and approach catalogue with usage | `analytics/tutor_crossview.py:73`, usage from `framework_tabs` (`:54`) | Usage **per approach**, and the span tag `auth.researcher_bypass` (`:45`) every researcher read should set |
| Rubric and fidelity runs | `observability/chat_log.py:312` (`emit_rubric_run`) → BigQuery `chat_logs.aipla_rubric_run`; reader pattern `analytics/framework_fidelity.py:952-960` | Every judged session, with the arm it ran under (`tutor_id`, `tutor_version`, `framework_id`, `revision`). Fidelity runs are `rubric_id = 'fidelity:<framework>'` |
| When fidelity runs | `protocols/reports_routes.py:152` (`resolve_fidelity` on report open) | **Lazily**, when someone opens a session report. So which sessions have a score is not random |
| Sim reactions in the log | `protocols/proactive_routes.py:63` and the `[event_reactive:<kind>]` format (`:88-92`); `adk/callbacks/session.py:40-55` | A tutor turn the sim triggered is preceded by a **student-role row** whose content is the sentinel. Countable per arm |
| Tutor moving a sim, tutor recording an assessment | `adk/sim_control_tools.py:61, :329-345` (`tool = 'control_sim'`, value carries `tutorId`); `adk/assessment_tools.py:39, :191` (`record_assessment`) | Workbench rows, joinable on `session_id` |
| Real-session discrimination, offline | `analytics/session_discrimination.py` (1.1.140 M3), `scripts/bench-tutor-discrimination.py --from-sessions --tutor …` | Judges real sessions blind against every approach. Writes report files, not the run store. Salted group hash at `session_discrimination.py:310` |
| Researcher claim | `auth/guards.py:57` (`assert_researcher`); granted per env with `make grant-researcher ENV=prod UID=<email>` | One claim, present or absent. **Not read-only**: see [Data access](#data-access-consent-and-the-masters-student) |
| A/B by version | `docs/ops/runbooks/deploy.md` "Running two versions at once" | Tagged revisions, `revision` as the arm key. **Versions, not tutors.** This view can take `revision` as an arm key for free |

### Two gaps the notes did not mention

1. **The existing lens splits by approach, not by tutor.** `list_sessions` groups
   by `(session_id, framework_id)` (`research_logs.py:271`). Two tutors that
   share an approach, or that both carry none, land in **one tab**. The pilot pair
   are tutors, and whether they carry different approaches is unknown (M0 Q2). If
   they do not, the current lens cannot tell them apart at all.
2. **Sim-reaction sentinels count as student turns.** `SYNTHETIC_CONTENT` marks
   only `[session_start]` (`research_logs.py:86`). The emitter logs every user
   event's text as `role = 'student'` (`adk/callbacks/session.py:326`), and a
   sim-reactive turn's user text is `[event_reactive:<kind>]` (inferred from the
   code path; M0 Q3 confirms it on prod). So `student_turns` and `readable_turns`
   in today's lens probably over-count students in sim activities. For a tutor
   comparison this is not cosmetic: a tutor in a sim activity would look like it
   drew out more student talk. This design excludes both sentinels. Fixing the
   existing lens is a one-line follow-up and is left out of this doc's scope.

## How this differs from what already compares tutors

| | Offline benchmarks ([BENCH-1](../v1.1.0-feedback/tutor-discrimination-benchmark-sprint.md), [1.1.107](../v1.1.0-feedback/framework-fit-profile.md) M1–M2) | Real-session discrimination (1.1.140 M3) | A/B arms ([deploy.md](../../../ops/runbooks/deploy.md)) | **This view** |
|---|---|---|---|---|
| Sessions | Scripted students, preview-composed tutors | Real classroom sessions | Real sessions | **Real sessions** |
| Question | Do the seven approaches teach differently at all? | Does a real session fit its own approach best? | Does version B behave differently from A? | **How did tutor A and tutor B differ, in the sessions they actually ran, and how comparable were those sessions?** |
| Unit | Approach | Approach | Cloud Run revision | **Tutor (with version), or approach, or revision** — the researcher picks |
| Who runs it | M, from the CLI, costs money | M, from the CLI, costs money | M, from `gcloud` | A researcher in the app, no model call in M1 |
| Output | Markdown report | Markdown report and files | A BigQuery query | **A page, plus CSV/JSONL** |
| Matching | Built in (same scripts) | None; said in prose | By assignment | **Shown on screen** (the balance panel) |

The benchmarks answer *can the tutors differ?* This view answers *did they, in
class, and can we trust the comparison?* They are complements. M3 links the two
by showing the judge's scores beside the descriptive numbers.

## Who uses it, and what we do not know yet

**Users:** a researcher (AR, JB, M) and the master's student. AD may maintain it.

**We do not know the research question.** The notes call it a comparison of
*"the two tutors' learning approaches"*. That could be at least three studies:

| Kind of study | What it needs from the platform |
|---|---|
| **Descriptive**: how do the two tutors talk? | Per-arm metrics on tutor behaviour; example conversations; turn-level text to code by hand |
| **Evaluative**: which tutor helps students more? | The same, plus a join from session or group to an outcome (survey, test, the coming OpenStax instrument). Outcomes are not in AIPLA |
| **Mechanism**: what in the tutor causes the difference? | Matched sessions, judged moves (M3), interjection counts ([1.1.162](tutor-interjects.md) M5) |

**Design rule: M1 must be useful for all three.** So M1 is the common floor:
pick arms, see how comparable they are, see descriptive numbers, export session
rows and turn rows with stable keys. Everything evaluative happens outside the
app, on the export. The app makes **no inferential claim**: no p-values, no
"tutor A is better". It shows medians, spreads and *n*, and it says out loud
when the arms are not comparable.

## The design

### 1. The arm: what is being compared

A picker with up to **four** arms (two is the expected case). The researcher
chooses what an arm **is**, from a fixed list:

| Arm key | SQL | Use |
|---|---|---|
| **Tutor** (default) | `tutor_id` | The master's student's case, if the two tutors are two tutor objects |
| **Tutor and edit** | `CONCAT(tutor_id, '#v', CAST(tutor_version AS STRING))` | When a tutor was edited mid-study. A warning appears if one arm has more than one version |
| **Approach** | `IFNULL(framework_id, '__unassigned__')` | Comparing pedagogies across tutors |
| **Version** | `revision` | The deploy.md A/B case, at no extra cost |

The arm key is an **enum on the wire**, mapped to a fixed SQL fragment in a
Python dict. Caller text never reaches the SQL. Arm values bind as query
parameters, as in `research_logs._filter_sql` (`research_logs.py:145`).

The picker lists arms **that have sessions** in the window, with their session
counts, merged with the tutor catalogue (`tutor_crossview`) so names show
instead of ids.

### 2. The population: which sessions count

Defaults, all visible as chips the researcher can change:

- **Window**: from, to (default: the last 90 days, and never before 2026-09-11,
  when the stamp began. The page says why).
- **Classes** and **activities**: any by default; multi-select.
- **Excluded, always**: `teacher:` and `preview:` groups (nobody was taught);
  rows with no `session_id`. Counted and shown, as `excluded_counts` does
  (`research_logs.py:202`).
- **Excluded by default, switchable**: "Try as student" groups (`preview-`), shown
  as their own cohort when included (the `session_discrimination` rule); demo
  classes (`Class.demo`, `db/models/class_.py:139`); sessions that ran under
  **more than one arm** (a tutor changed mid-session).
- **Minimum length**: default 2 real student messages. The 29 Nov pilot averaged
  about 2 per session, so this default would keep most of it. It is a chip, not a
  constant.

### 3. The balance panel: confounds on screen, above the numbers

This is the part that makes the view honest, and it sits **above** the metrics.

- **Arm × activity grid** with *n* sessions per cell. The 29 Nov pilot is a 2 × 2
  and would show as four filled cells. A cell with *n* < 5 is greyed.
- **Arm × class grid**, with the teacher (owner label, as
  `_attach_owner_labels` does on the compare route) beside each class.
- **Per arm**: dates (first, last), models used (`model`), share of turns on the
  smart route (`model_route`), tutor versions, persona ids, app versions.
- **Plain-language warnings**, one line each, computed not written by hand:
  - *"Tutor A ran only in class X; tutor B only in class Y. Differences may be
    the class, not the tutor."*
  - *"The arms share no activity."*
  - *"Tutor B was edited during the window (v2 → v3)."*
  - *"The arms ran on different models."*
  - *"Tutor A has 6 sessions. Medians on fewer than 10 sessions move a lot."*
  - *"Tutor A and tutor B use different faces/voices"* (persona differs), because
    then "the tutor" is not only the approach.
- **"Matched only" switch**: keep only activities (or activity × class cells)
  where **every** arm has at least *k* sessions (default 3). The metrics below
  recompute. The switch states how many sessions it dropped.

### 4. The metrics

One row per metric, one column per arm. Each cell: **median, interquartile
range, and *n*** (sessions). Means hide the long tail of short sessions.

| Metric | Definition (per session, then rolled up) | Source | Caveat shown on hover |
|---|---|---|---|
| Sessions, groups, classes, activities | distinct counts | `chat_turns` | — |
| Student messages | `role = 'student'` and content not `[session_start]` and not `[event_reactive:*]` | `chat_turns` | — |
| Tutor turns | `role = 'tutor'` | `chat_turns` | — |
| Tutor words per turn | words in tutor content / tutor turns | `chat_turns` | Word split on spaces; Danish compounds count once |
| Student words per message | as above, real student messages only | `chat_turns` | — |
| **Tutor turns that ask** | share of tutor turns containing `?` | `chat_turns` | **A lexical proxy**, not a judged move. A rhetorical question counts |
| **Tutor turns that tell** | share of tutor turns with ≥ 60 words and no `?` | `chat_turns` | **A lexical proxy** for a long explanation. M3's judged moves replace both |
| Opened by the tutor | sessions whose first row is `[session_start]` | `chat_turns` | — |
| Sim reactions | `[event_reactive:*]` rows per session, and by kind | `chat_turns` | Today gated by one 30 s cooldown (`proactive_routes.py:86`) for every arm. **Once [1.1.162](tutor-interjects.md) lands, each approach sets its own triggers, spacing and cap — interjection is a research variable (M, 2026-12-08)** — so split by the logged `trigger` column, and record each arm's `interjection:` block with the comparison |
| Tool calls per tutor turn | `tool_call_count` on tutor rows; top tools from `tools_called` | `chat_turns`, `aipla_tool_call` | Recorded only since 2026-10-26; rows before are "not recorded", not zero |
| Tutor moved the sim | `tool = 'control_sim'` events | `workbench_events` | — |
| Student sim and workbench actions | workbench rows per session by `server` (sim ids from `backend/artefacts/*.yaml` vs elements) | `workbench_events` | Not stamped with the arm; joined on `session_id` |
| Session length | `MAX(ts) - MIN(ts)` | `chat_turns` | Logged time, not engaged time |
| Tutor reply time | median `latency_ms` | `chat_turns` | A model property more than a tutor property |
| Interjections by cause | `trigger` | `chat_turns` | **Only after [1.1.162](tutor-interjects.md) M5 ships.** Hidden until then |

### 5. Judge lenses (M3)

A column of judged scores beside the descriptive ones, read from
`aipla_rubric_run`, joined on `session_id` and filtered to the arm already
stamped on the run row.

Two rules the UI must state:

- **Coverage first.** Each cell says *"judged 12 of 40"*. Fidelity runs only when
  someone opens a report (`reports_routes.py:152`), so the judged sessions are the
  ones people looked at. A **"Judge the rest"** button scores the unjudged
  sessions in the current selection, after showing the call count and an
  estimated cost, through the existing `resolve_fidelity`. Researcher only.
- **Fidelity is not comparable across approaches.** Each session is judged
  against **its own** approach (`framework_fidelity.py:1-20`: *"it doesn't need
  to compare across"*). "Tutor A fits ESRU 0.8, tutor B fits POE 0.6" says nothing
  about which taught better. The column is labelled *"fit to its own approach"*.
  The cross-fit matrix (every session judged against **both** arms' approaches)
  is what a comparison needs, and today it exists only as the offline
  `--from-sessions` report. M3's optional half stores those fit-all results in
  the run store as `rubric_id = 'fit:<framework>'`, so this view can show the
  matrix. That half is **+0.75d** and only worth it if M0 says the study needs
  judged moves.

Competency lenses (MAPS, SAAR) appear the same way when runs exist. They score
student-initiated turns only (`session_rubric.py:11-14`), so they are the closest
in-app proxy for an outcome, and they abstain without an anchor pack.

### 6. Side by side (M2)

- **Examples**: two (or more) transcript columns, one per arm, from the **same
  activity** where possible. Each column reuses `ChatLogTranscript` over the
  existing timeline endpoint (`GET /api/research/logs/sessions/{id}/timeline`,
  `research_logs_routes.py:134`), so the workbench events show in place.
- **Sampling is random with a shown seed**, stratified by activity and by length
  band (short, middle, long). "Show another" moves the seed. This stops the view
  from becoming a cherry-picking tool, and a seed in the export makes a chosen
  sample reproducible.
- **Blind mode** (a switch): arm labels and tutor names hidden as *Arm 1 / Arm 2*
  until "Reveal". Useful if the master's student codes transcripts by hand. The
  persona name inside the tutor's own text cannot be hidden, and the page says so.
- Nothing is quoted outside the researcher gate.

### 7. Export

Two files, both for the current selection, both with a short codebook:

- **`sessions.csv`**: one row per (session, arm) with every metric above, the arm
  fields, `class_id`, `activity_id`, dates, cohort, and the sample seed. No text.
- **`turns.jsonl`**: one row per turn with text, for coding. The same fields as
  `export_turns` (`research_logs.py:473`) plus the arm key.
- **`codebook.md`**: the definitions from §4, the filters used, the exclusion
  counts, the export time and the app version. A file without its definitions is
  a file nobody can reuse a year later.

**Group ids are replaced by a salted hash per export** by default (the
`session_discrimination.group_hash` rule, `:310`), so rows from one group stay
countable together without naming the code. A researcher can switch raw codes on
for their own use. ADR-001 holds either way: no student identity is stored or
added. **Free text can still contain a name a student typed**; the export dialog
says so.

The current export caps at 500 rows (`research_logs.py:90`). A study selection
will pass that. The new export streams up to **20 000 turns**, and says so if it
was cut.

### 8. The screen

```
Indsigt ▸ Sammenlign tutorer                                   [Eksportér ▾]
┌───────────────────────────────────────────────────────────────────────────┐
│ Sammenlign  [Tutor ▾]   (● Sokratisk tutor 31)  (● Didaktisk tutor 36) [+] │
│ Hvornår 29 nov – 29 nov · Klasser: alle · Aktiviteter: alle · Mere ▾       │
├───────────────────────────────────────────────────────────────────────────┤
│ Hvor sammenlignelige er de?                     [ ] Kun matchede          │
│                    Aktivitet 1   Aktivitet 2                               │
│  Sokratisk tutor        15           16                                    │
│  Didaktisk tutor        17           19                                    │
│  ⚠ Samme klasse, samme dag, samme model. Ingen advarsler.                 │
├──────────── Tal ─────────── Eksempler ─────────── Bedømmelser ────────────┤
│                         Sokratisk tutor        Didaktisk tutor             │
│  Elevbeskeder           2  (2–3)  n=31         2  (1–3)  n=36              │
│  Ord pr. tutortur       38 (25–51)             71 (55–90)                  │
│  Tutorture der spørger  81 %                   34 %                        │
│  …                                                                         │
└───────────────────────────────────────────────────────────────────────────┘
```

(Illustrative numbers, not data.) One primary action per state: pick arms,
then read. Three tabs below the balance panel: **Numbers**, **Examples**,
**Judged**. The balance panel is never behind a tab. The page follows the
`ui-simplify` rules: at most four visible filters, the rest under *More*.

### 9. Where it lives

`/teacher/insights/tutors`, a third researcher tab beside *Conversations* and
*Cost* (`InsightsTabs.tsx:37`). Reasons: it is a reading surface like
Conversations, and the master's student lands where the evidence is. The
*Tutors* tab of `/teacher/research/frameworks` gets a "Compare" link per tutor
that opens this page with that tutor preselected.

## Data access, consent and the master's student

### What the repo says

- **Google as processor.** On 2026-11-05 KU's DPA legal office said yes, *"provided
  the head of department is OK with Google"*; Google's terms are to be obtained
  ([notes-2026-11-05.md](../../../notes-2026-11-05.md), "Data protection and
  hosting"). Research gathered on Google can be used.
- **The DPIA is a separate, open document**, owned by JB
  ([plan](plan-2026-09-to-2027-04.md), decision 2, line 429). The 11-05 notes say to
  assume it is still open.
- **Consent.** The only consent the platform records is the teacher's
  attestation that signed **recording** forms exist
  (`db/models/class_.py:131-136`). Nothing records consent for **research use of
  chat logs** per class. A consent form plus survey is coming as part of the
  research instrument (notes 2026-11-19, items 7–8). The November school visit
  was planned with informed consent
  ([hosting-off-google-options.md](hosting-off-google-options.md), question 8).
- **ADR-001.** No student identity is stored server-side, and
  `make check-student-identity` enforces it. Group codes are random words. This
  design adds no identity field.

### What the researcher claim actually grants

Granting the master's student the researcher claim on prod is one command
(`make grant-researcher ENV=prod UID=<email>`). It is **not a read-only role**:

- read every class, session and transcript on prod (`analytics/auth.py`, span-tagged);
- **set the tutor of any class** (`PUT /api/tutors/class/{id}`, `protocols/tutors_routes.py:320`);
- **edit, unpublish or delete any teacher's activity** (ALS-SHARE M3b; see
  [researcher-acts-for-teacher.md](researcher-acts-for-teacher.md) table);
- give tutors approaches, author tutors and approaches (`tutors_routes.py:354, :467`);
- run judge lenses that cost money.

A master's student who can change a live class's tutor mid-study can also
invalidate the study. And he would see **every** class, not only the classes in
his study.

### Options

| | A. Full researcher claim | B. A read-only research claim | C. No app access; a researcher exports for him |
|---|---|---|---|
| Build | 0d | ~1d (M4) | 0d beyond M1 |
| Sees | Everything, can write | Every class's evidence, cannot write | Only what is handed over, hashed groups |
| Audit | Span tag on reads | Span tag on reads | The export's codebook records the filter |
| Risk | Writes to live classes; scope wider than the study | Scope still all classes unless also scoped (M4b) | Slower for him; every new cut needs a researcher |

**Recommendation: C to start, B if he needs to read transcripts over months.**
M1's export is built for C. A is not recommended unless JB accepts the write
powers. Whichever is chosen, **JB decides whether the data agreement and DPIA
cover a master's thesis**, and whether only consented classes may enter the
selection. If they say "only consented classes", M4b adds a per-class study tag
that a researcher sets, and the view filters to tagged classes by default.

## Milestones

### M0 — ask, and look (~0.25d, M)

**Questions for the master's student** (one meeting, or a mail):

1. Your research question in one sentence. Is it about **how the tutors talk**,
   **what students do**, or **what students learn**?
2. Which two tutors exactly: the tutor objects `sokratisk-tutor-ansigt` and
   `didaktisk-tutor-ansigt`, or two teaching approaches? Is the face and voice
   meant to be the same for both ("-ansigt" suggests a shared face; inferred)?
3. Was the 29 Nov *Mat IPA (S)* session your pilot? Were those students or a
   script?
4. How are tutors assigned: by you, per activity, per class, per group, at
   random? (This decides what the comparison can claim.)
5. Your unit of analysis: turn, session, group, or class?
6. Outcomes: anything outside AIPLA (test, survey, the OpenStax-based instrument,
   interviews)? How will you join them to sessions?
7. Will you code transcripts by hand? Do you need them blind? Do you read Danish?
8. Which tool will you analyse in (R, Python, NVivo, Excel)? Which file format?
9. Is "how readily the tutor interjects" a variable for you
   ([1.1.162](tutor-interjects.md) decision 1)?
10. Dates: start, data collection window, thesis deadline.
11. Affiliation: are you enrolled at KU under JB/AR's supervision, and does the
    project's data agreement name you? Where will you store the data?
12. How many classes and schools do you expect?

**Read-only queries for M to run on prod** (BigQuery console or
`bq query --project_id=aipla-prod-2026 --use_legacy_sql=false '…'`; gcloud/bq
are at `/Users/voightkampff/dev/google-cloud-sdk/bin`). The `chat_turns` view
exists on prod.

Q1 — which arms exist since the stamp began:

```sql
SELECT tutor_id, tutor_version, framework_id, persona_id, teaching_source,
       COUNT(DISTINCT session_id) AS sessions, COUNT(DISTINCT group_id) AS groups_seen,
       COUNT(DISTINCT class_id) AS classes, COUNT(DISTINCT activity_id) AS activities,
       MIN(ts) AS first_ts, MAX(ts) AS last_ts
FROM `aipla-prod-2026.chat_logs.chat_turns`
WHERE ts >= TIMESTAMP('2026-09-11')
  AND NOT STARTS_WITH(IFNULL(group_id, ''), 'teacher:')
  AND NOT STARTS_WITH(IFNULL(group_id, ''), 'preview:')
  AND NOT STARTS_WITH(IFNULL(group_id, ''), 'preview-')
GROUP BY 1, 2, 3, 4, 5
ORDER BY sessions DESC;
```

Q2 — the 29 Nov pilot grid (do the two tutors carry different approaches?):

```sql
SELECT class_id, activity_id, tutor_id, tutor_version, framework_id, persona_id, model,
       COUNT(DISTINCT session_id) AS sessions, COUNT(DISTINCT group_id) AS groups_seen,
       COUNTIF(role = 'student' AND content != '[session_start]'
               AND NOT STARTS_WITH(IFNULL(content, ''), '[event_reactive:')) AS student_msgs,
       COUNTIF(role = 'tutor') AS tutor_turns,
       MIN(ts) AS first_ts, MAX(ts) AS last_ts
FROM `aipla-prod-2026.chat_logs.chat_turns`
WHERE DATE(ts) = '2026-11-29'
  AND NOT STARTS_WITH(IFNULL(group_id, ''), 'teacher:')
  AND NOT STARTS_WITH(IFNULL(group_id, ''), 'preview:')
GROUP BY 1, 2, 3, 4, 5, 6, 7
ORDER BY class_id, activity_id, tutor_id;
```

Q3 — do sim-reaction sentinels land as student rows (confirms gap 2):

```sql
SELECT REGEXP_EXTRACT(content, r'^\[([a-z_]+)') AS kind, COUNT(*) AS student_rows
FROM `aipla-prod-2026.chat_logs.chat_turns`
WHERE role = 'student' AND STARTS_WITH(IFNULL(content, ''), '[')
  AND ts >= TIMESTAMP('2026-10-01')
GROUP BY 1 ORDER BY 2 DESC;
```

Q4 — sessions that ran under more than one tutor:

```sql
SELECT COUNT(*) AS mixed_sessions FROM (
  SELECT session_id FROM `aipla-prod-2026.chat_logs.chat_turns`
  WHERE ts >= TIMESTAMP('2026-09-11') AND tutor_id IS NOT NULL
  GROUP BY session_id HAVING COUNT(DISTINCT tutor_id) > 1);
```

Q5 — how many sessions per arm have a judged score:

```sql
SELECT JSON_VALUE(TO_JSON_STRING(jsonPayload), '$.tutor_id') AS tutor_id,
       JSON_VALUE(TO_JSON_STRING(jsonPayload), '$.rubric_id') AS rubric_id,
       COUNT(DISTINCT JSON_VALUE(TO_JSON_STRING(jsonPayload), '$.session_id')) AS sessions_scored,
       COUNTIF(SAFE_CAST(JSON_VALUE(TO_JSON_STRING(jsonPayload), '$.abstained') AS BOOL)) AS abstained
FROM `aipla-prod-2026.chat_logs.aipla_rubric_run`
GROUP BY 1, 2 ORDER BY sessions_scored DESC;
```

Q6 — tool-call recording per tutor (since 2026-10-26):

```sql
SELECT tutor_id, COUNTIF(tool_call_count IS NOT NULL) AS recorded_turns,
       SUM(IFNULL(tool_call_count, 0)) AS tool_calls
FROM `aipla-prod-2026.chat_logs.chat_turns`
WHERE role = 'tutor' AND ts >= TIMESTAMP('2026-10-26')
GROUP BY 1 ORDER BY 2 DESC;
```

In the app, signed in as a researcher: open both pilot tutors
(`GET /api/tutors/{id}`, `tutors_routes.py:272`, or *Tutors* tab) and note each
one's approach, persona, version and author; and find *Mat IPA (S)* under
Classes → All to see who owns it and whether it is a demo or test class.

**Exit:** answers to Q1–Q12 written into this doc; M1's defaults (arm key,
window, minimum length) set from them.

### M1 — arms, balance, numbers, export (~2.5–3d)

Backend (~1.5d):

- `backend/analytics/tutor_compare.py`:
  - `ARM_KEYS = {"tutor": "tutor_id", "tutor_version": "CONCAT(...)", "approach": "IFNULL(framework_id, …)", "revision": "revision"}`.
  - `arm_options(window)` → arms with session counts (for the picker).
  - `session_rows(arm_key, arms, window, class_ids, activity_ids, include_trials, min_student_msgs)` →
    **one query**: `_turns_cte()` → per-(session, arm) aggregate with every §4
    metric, `LEFT JOIN` a per-session aggregate of `_work_cte()` (sim actions,
    `control_sim`), capped at 5 000 sessions. Reuses `research_logs._turns_cte`,
    `_work_cte` and `NON_STUDENT_PREFIXES`; adds `[event_reactive:*]` to the
    sentinel test.
  - `balance(rows)` and `rollup(rows)` in Python: grids, warnings, medians and
    IQR. Pure functions, unit-tested without BigQuery.
  - Demo classes filtered by a Firestore read of `Class.demo`, off the loop.
- `backend/protocols/research_compare_routes.py`, prefix `/api/research/compare`:
  - `GET /arms?armBy=&since=&until=`
  - `GET /summary?armBy=&arm=&arm=&since=&until=&classId=&activityId=&matched=&minStudentMsgs=&includeTrials=` → `{balance, metrics, excluded, cappedAt}`
  - `GET /export?format=sessions.csv|turns.jsonl|codebook.md&rawGroups=&…same filters`
  - Each: `assert_researcher`, `asyncio.to_thread` (the `_read` helper shape,
    `research_logs_routes.py:63`), `auth.researcher_bypass` span tag, 503 on an
    unreadable BigQuery (never an empty table).
  - Register in `fast_api_app.py` beside `research_logs_router` (`fast_api_app.py:354`).

Frontend (~1–1.25d):

- `frontend/src/app/teacher/insights/tutors/page.tsx` and `_BalancePanel.tsx`,
  `_MetricsTable.tsx`; `InsightsTabs.tsx` gains `{ href: "/teacher/insights/tutors", key: "compareTutors" }`
  in `RESEARCHER_TABS`.
- `frontend/src/lib/teacherApi.ts`: `listCompareArms`, `getTutorComparison`,
  `tutorComparisonExportUrl`. Each must be mounted (`make check-client-api`).
- Copy in `frontend/messages/{da,en}/teacher-research.json` under a
  `TutorComparePage` namespace; `useT()`; no literals (`make check-i18n`).
- State in the URL (`?armBy=&arm=&arm=&…`), so a researcher can send the
  master's student a link to exactly one comparison.
- `LoadError` with Retry on any failed read; the 403 state as on Conversations.

**Exit:** the 29 Nov pilot renders as a 2 × 2 with its metrics, and its
`sessions.csv` opens in a spreadsheet with the codebook beside it.

### M2 — side by side, sampled, optionally blind (~1d)

- `tutor_compare.sample_sessions(selection, per_arm, seed)`: stratified by
  activity and length band; deterministic for a seed.
- `GET /api/research/compare/sample?seed=&perArm=&…filters`.
- `_Examples.tsx`: columns of `ChatLogTranscript` over the existing timeline
  endpoint; "Show another"; blind switch; the seed shown and exported.

### M3 — judged scores beside the numbers (~1d, +0.75d optional)

- `tutor_compare.judged(selection)`: reads `aipla_rubric_run` (pattern of
  `framework_fidelity.py:952`), latest run per (session, rubric), coverage per arm.
- `_Judged.tsx`: coverage first, "fit to its own approach" label.
- `POST /api/research/compare/judge` with a dry-run cost estimate, then
  `resolve_fidelity` per unjudged session, bounded concurrency, researcher only.
  **Costs money**, so it shows the estimate and needs a confirm.
- **Optional (+0.75d):** persist the fit-all results of `framework_discrimination`
  as `rubric_id = 'fit:<framework>'` so the cross-fit matrix shows here. Only if
  M0 says judged moves matter to the study.

### M4 — access, only if decided (~1d)

- **M4a, read-only research claim**: a second claim value (e.g. `role:
  research_reader`) surfaced on `User`, a guard `assert_research_reader` that
  admits it and researchers, used on the GET routes of `research_logs_routes`,
  `research_compare_routes` and the class reads; writes stay on
  `assert_researcher`. Grant and revoke via the existing admin path, a `make`
  target, and a test that a reader gets 403 on every write route.
- **M4b, study scoping**: a per-class study tag a researcher sets, with the time
  it was set (the `recording_consent_attested_at` shape), and a reader sees only
  tagged classes. Only if JB requires consent-scoped access.

## Testing strategy

- **SQL**: a unit test that the query binds every arm and filter as a parameter
  (no caller text in the SQL), and that the sentinel exclusion covers both
  `[session_start]` and `[event_reactive:*]` (shape of
  `tests/unit/test_research_logs_sql.py`).
- **Rollup and balance**: pure-function tests over fixture rows: a 2 × 2 balanced
  case, a fully confounded case (each arm in its own class) that must produce the
  warning, a mixed-arm session that must be excluded and counted, an arm with two
  versions.
- **Auth**: a teacher without the claim gets 403 on every route; a group token
  through the real dispatcher gets 401/403 (the `test_dual_auth_rejection`
  pattern, not a `dependency_overrides` of the wrong symbol).
- **Off the loop**: the summary route beside a `/ping` (the
  `test_blocking_queries_off_the_loop.py` shape).
- **Unreadable is not empty**: BigQuery raising returns 503, and the page shows
  the failed-read state, not an empty comparison.
- **Frontend**: page test for the 403 state, the warnings rendering, the URL
  round-trip, and the export link carrying the filters. CI-parity:
  `npm run quality:check`, `make check-i18n`, `make check-client-api`,
  `make check-routes-tracked`.

## What this does not do

- **No statistics beyond description.** No tests of significance, no effect
  sizes, no "winner". The export is where analysis happens.
- **No new logging.** Interjection causes arrive with 1.1.162 M5; outcome data
  is outside AIPLA.
- **No assignment tool.** Assigning tutors to groups at random is a study-design
  feature. If M0 says the study needs it, it is its own doc.
- **Does not fix the existing lens's sentinel count** (gap 2); that is a separate
  one-line fix to `SYNTHETIC_CONTENT` handling, worth doing first.

## Capacity

At 2.5 days a week, M0 + M1 is about a week and a half. The plan affords about
two substantial workstreams, and the sims import work from the same 19 Nov
meeting competes for the same days. This view fits the plan's "rubric-scored
logs as assessment evidence" strand. **Recommendation: build M0 + M1, show it to
the master's student, and let his answers decide M2–M4.** M3's judging costs
model money on every use, so it waits until the study shows it needs judged
moves.

## Open decisions

| # | Question | Who decides | Options | Recommendation | Blocks |
|---|---|---|---|---|---|
| 1 | What is the master's student's research question, and what is an "arm" for him (tutor object, approach, or both)? | The master's student, with AR/JB | Descriptive · evaluative · mechanism; tutor vs approach | Ask in M0. Build M1 with the arm key as a switch, default **tutor**, so either answer works | M1 defaults; whether M2/M3 are worth building |
| 2 | How does the master's student get at the data? | JB (with M) | A. full researcher claim on prod · B. a read-only research claim (M4a) · C. no app access; a researcher exports hashed files for him | **C now, B if he needs transcripts over months.** Not A: the claim lets him change live classes' tutors and edit any activity | M4a; when he can start |
| 3 | Do the data agreement and the DPIA cover a master's thesis using classroom chat logs, and only from consented classes? | JB (DPO/legal as needed) | Covered as a project member · covered for consented classes only · not yet | Ask JB before any transcript leaves the app. If "consented classes only", build M4b | Any export to him; M4b |
| 4 | Are group codes hashed in exports by default? | M, with JB | Hashed per export (salt never written) · raw codes | **Hashed by default**, raw only by explicit switch for a researcher | M1 export |
| 5 | Should the view judge sessions on demand (M3 "Judge the rest"), which costs money each time? | M | Read existing runs only · on-demand with cost estimate · a scheduled batch | **Read existing runs in M3; add on-demand with a confirm only if M0 needs judged moves** | M3 scope and cost |
| 6 | Is interjection a variable in the study? | AR/JB with the master's student | Research variable (differs, logged) · product default | Follow [1.1.162](tutor-interjects.md) decision 1; this view shows the `trigger` counts as soon as M5 ships | The interjection metric |
| 7 | Where does the page live? | M | Insights → researcher tab · Tutors page → fifth tab | **Insights → "Compare tutors"**, linked from each tutor on the Tutors tab | M1 frontend |
| 8 | Fix the existing lens's sentinel over-count now? | M | Fix now (one line + test) · leave | **Fix now**, before anyone reads per-approach student counts from Conversations | Nothing here; correctness of the existing lens |
