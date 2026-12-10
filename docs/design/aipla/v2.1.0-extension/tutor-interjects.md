# The tutor interjects when its teaching approach says to

**Status**: **DESIGNED 2026-12-08 — M decided the shape; JB/AR confirm the starting values; nothing built** — **1.1.162**. Was PROPOSED 2026-11-24. The hard prerequisite, [1.1.154](../v1.1.0-feedback/tutor-pacing-and-reactivity.md) M1 *never interrupt a draft*, is **not built** (checked 2026-12-08: `app/chat/[...path]/page.tsx:1281` still locks on any run, and `onProactiveTrigger` at `:1322-1331` sends without looking at the composer)
**Last Updated**: 2026-12-08
**Priority**: **P1** since 2026-12-08. M made interjection a **research variable** (decision 4), so it must be logged before the tutor comparison ([1.1.166](tutor-comparison-view.md)) reads a lesson that used it
**Estimated**: **~5.5d** (see [Milestones](#milestones-re-sequenced-2026-12-08)): M0 prod queries for M ~0.25d · prerequisite 1.1.154 M1 ~0.5d · M1 policy as approach data + sim events ~1.25d · M2 every proactive turn logged with its trigger ~0.5d · M3 the tick: idle and stuck ~1d · M4 group talk ~1d · M5 workbench entries ~0.5d · M6 first lesson and re-measure ~0.5d. **At M's 2.5 days/week that is about 2.5 weeks.** The ~3.5d of dependencies the first estimate waited on are done: [1.1.161](live-status-counts-workbench-work.md) is released (v0.1.118) and [group-talk-to-tutor](group-talk-to-tutor.md) M0–M2 shipped in v0.1.118
**Scope**: Backend: `db/models/teaching_framework.py` (an optional `interjection` block), `backend/frameworks/*.yaml` (values only after JB/AR confirm), `protocols/proactive_routes.py` (the gate reads the resolved approach; a `tick` kind for the time-based triggers), `adk/proactive_reactive.py` (guidance per trigger), `analytics/live_class.py` (one shared *stuck* predicate), `db/group_work.py` + `protocols/recording_routes.py` (transcribed talk counts as work), `config/models.yaml` (one `purposes:` key), `observability/chat_log.py` + `adk/callbacks/session.py` (a `trigger` field), `infrastructure/modules/chat-logs/views.tf` (one column, a `tf-apply`). Frontend: `lib/proactiveEventCheck.ts`, `hooks/useSimSnapshotPush.ts`, a new `hooks/useInterjectionTick.ts`, the chat page. Then `make tutor-docs` regenerates the public tutor pages
**Dependencies**: [proactive-sim-reactive-tutor](../v1.1.0-feedback/implemented/proactive-sim-reactive-tutor.md) (**shipped**, the gate) · [1.1.154 tutor-pacing-and-reactivity](../v1.1.0-feedback/tutor-pacing-and-reactivity.md) (**open**: M1 is a hard prerequisite; its M4 is superseded by this doc, see its *Decisions 2026-12-08*) · [1.1.161](live-status-counts-workbench-work.md) (**released**, the work stamps *stuck* reads) · [group-talk-to-tutor](group-talk-to-tutor.md) (**M0–M2 shipped**, the tutor hears the room) · [1.1.166 tutor-comparison-view](tutor-comparison-view.md) (**proposed**, counts the `trigger` field) · [tutors-handover-2026-09-10](../v1.1.0-feedback/tutors-handover-2026-09-10.md) (the passthrough guarantee)
**Source**: [notes-2026-11-23-session-feedback.md](../../../notes-2026-11-23-session-feedback.md), point 4: *"we are also contemplating the tutor could be more active and interject as needed."* Decisions: M, 2026-12-08 (below)

## Decisions 2026-12-08

M decided four things. They are recorded here as given, with what each one
settles.

1. **The tutor should react to sim events, and whether it does is set per
   teaching approach.** Not a global switch and not a per-skill switch: some
   approaches call for it and others do not.
   - This answers 1.1.154's **open question 1** in a different shape from its
     recommendation. That recommendation was a per-skill opt-in
     (`proactiveEventReactive: true` on `concept-dialogue`, for `completion`
     and `measurement_commit`). It is **not** taken.
   - Today a teacher-built activity runs `concept-dialogue`, which opts in to
     the greeting (`backend/skills/templates/concept-dialogue/SKILL.md:34`) and
     not to sim reactions, so gate 2 answers *skill opted out*
     (`protocols/proactive_routes.py:373-379`). On prod on 23 November that was
     84 checks and 0 proactive turns ([M0](#m0--evidence-done-2026-11-24-and-what-it-changes)).
   - Where it lives: the `interjection:` block below, on the approach. The
     skill keeps a ceiling. It no longer decides which triggers fire for a
     tutor whose approach has a block.
2. **An idle check-in, perhaps, as a per-approach trigger.** It was retired on
   2026-06-03 because *"idle-heartbeat overlaps with Phase A's 'blank session'
   coverage and risks anti-Socratic interrupts"*
   ([proactive-tutor.md:3](../v1.0.0-pilot/proactive-tutor.md)). Why that
   objection is now answered:
   - **Anti-Socratic interrupts** were a risk of a *global* heartbeat, imposed
     on every approach. Per approach, it is **off unless an approach turns it
     on**, and an approach built on restraint (Accountable Talk's wait time,
     `backend/frameworks/accountable-talk.yaml:38-42`) simply does not.
   - **Overlap with the greeting** came from firing on a blank session. Here
     idle fires only after the group **has worked** and then stopped, so a
     blank session is the greeting's case alone.
   - **Misreading thinking as idleness** was the other half of the risk. Idle
     now means no chat, **no workbench work and no transcribed talk** from any
     device of the group (1.1.161's stamps, plus talk, below). A group that is
     discussing out loud is not idle.
   - **Repetition**: idle fires at most once per quiet spell, and re-arms only
     after the group does something.
3. **Listening to group talk, and interjecting when needed.** While a lesson is
   recorded and transcribed, a tutor whose approach is a group-talk approach can
   take a turn without a student turn, when new talk warrants it. The design
   (trigger, judge, spacing, caps, never mid-draft) is
   [Trigger: group talk](#trigger-group-talk).
4. **Interjection is a research variable, not a product default.** Approaches
   differ in how much they need it. Every proactive turn is logged with its
   trigger, so [1.1.166](tutor-comparison-view.md) can count interjections per
   arm ([Logging](#logging-every-proactive-turn-names-its-trigger)). This
   answers the old *Decision with AR/JB* question 1. Question 2 (which approach
   gets which trigger) becomes the starting-values table, for JB/AR.

## What the tutor does today

It speaks without being asked in exactly these cases
(`protocols/proactive_routes.py`, `lib/proactiveEventCheck.ts`):

| Trigger | Since | Gates |
|---|---|---|
| Group joins (greeting) | Phase A, June 2026 | once per session, outside the cooldown |
| Sim events: `sim_run`, `step_advance`, `measurement_commit`, `completion` | 1.1.2, 1.1.140 | 30 s session-wide cooldown, optional `proactive_max_per_session` per skill, an allowlist |
| Checklist step marked done | via `step_advance` | the same |

It never speaks because of **silence**, a **table or writing** entry, the
group's **spoken discussion**, or a *stuck* flag on the teacher's screen.

> **Correction 2026-12-08 — table, calculator and writing entries DO reach the
> gate, as `measurement_commit`.** The table pushes `table.commit` on every cell
> blur (`components/workspace/WorkbenchTable.tsx:258`), the calculator
> `calculator.commit` (`WorkbenchCalculator.tsx:132`), the writing sheet
> `writing.commit` (`tutorNotes.tsx:194`). The mapper tokenises the suffix, and
> `commit` is a measurement keyword (`lib/proactiveEventCheck.ts:68-71`,
> `:148`), so all three map to `measurement_commit` and `useSimSnapshotPush`
> asks the gate (`hooks/useSimSnapshotPush.ts:163-187`). The comments that say
> they do not (`WorkbenchTable.tsx:212-214`, `WorkbenchCalculator.tsx:101-102`)
> are wrong. Checked by reading the mapper and running its keyword test on the
> three kinds, not in a browser. Two consequences:
> - On `concept-dialogue` the gate refuses them at gate 2, which is why nobody
>   saw it. Some of the 84 checks on 23 November were probably table commits
>   (inferred: the request body is not logged).
> - **Any switch that turns `measurement_commit` on for a teacher-built activity
>   also turns on a tutor turn per table cell**, held back only by the 30 s
>   cooldown. That includes the per-skill opt-in 1.1.154 recommended. M5 below
>   separates them.

## The history this has to respect

- **June 2026: the idle check-in was retired before it was built**
  ([proactive-tutor.md](../v1.0.0-pilot/proactive-tutor.md), Phase B): it
  overlapped with the greeting and *"risks anti-Socratic interrupts"*.
- **22 October 2026: the opposite complaint.** *"Needs to be more reactive to
  the student (although a flood of notifications)"* and *"the students were
  trying to answer"*. 1.1.154 found that the flood was mostly **trust cards**,
  and that a proactive turn could start **while a student was typing**.
- **23 November 2026: "more active, interject as needed".**
- **8 December 2026: M's four decisions** (above).

These are not contradictory. The complaints are about interjections that were
**badly timed** (mid-draft) or **about nothing** (every press of *Run*). The
request is for interjections that are **about something** (a group stuck, a
wrong reading, a claim worth challenging in the discussion). So the design
problem is the triggers and the timing, not the volume.

## Decision (proposed 2026-11-24, kept as written)

> Kept for the record. The 2026-12-08 design below replaces the YAML sketch and
> the precedence paragraph; the passthrough and never-mid-draft rules stand
> unchanged.

**How readily the tutor interjects is a property of its teaching approach,
declared as data, like everything else about a tutor since 1.1.91.**

Some approaches want restraint. Accountable Talk turns Rowe's wait time into
*"do not answer your own question, do not fill the turn"*
(`frameworks/accountable-talk.yaml:38-42`). Others, such as a didactic arm or
POE's observe step, want the tutor to step in. A single global setting would be
wrong for one of them, and a per-approach setting makes interjection
**measurable in the tutor comparison**, which is where the master's student's
study lands.

```yaml
# backend/frameworks/<approach>.yaml — optional; absent = today's behaviour
interjection:
  triggers: [completion, measurement_commit, stuck, group_talk_claim]
  min_spacing_seconds: 90       # replaces the 30 s constant for this approach
  max_per_session: 6
  on_silence: never             # never | after_minutes: N (only with `stuck`)
  rationale: >                  # rendered on /project/tutors, like every other field
    Why this approach steps in when it does, with a citation.
```

**Precedence.** The skill sets the ceiling (1.1.154 M4: `proactiveMaxPerSession`,
`proactiveMinSpacingSeconds`), and the approach decides **which triggers** and
**how readily** within it. The skill is the activity, the approach is the
pedagogy: a teacher can turn the noise down for a lesson, and the tutor cannot
exceed that.

**Passthrough guarantee.** A framework without an `interjection` block, or no
framework at all, behaves byte-for-byte as today. That is the same rule as
`load_framework(None)`.

**Never mid-draft.** Every trigger in this doc rides 1.1.154 M1: a proactive
turn waits while the composer has text in it. Without M1, a more active tutor
is the 22 October complaint made worse. **M1 of 1.1.154 ships first or this
doc does not start.**

## Design (2026-12-08)

### The `interjection:` block

An optional field on `TeachingFramework`
(`db/models/teaching_framework.py:238`). The model is `extra="forbid"`
(`:345`), so the block must be a typed sub-model, not free YAML. It loads
through the existing path: `frameworks/loader.py:24-31` validates every YAML
file, and `db/framework_overrides.effective_framework` (`:103`) is what the gate
reads, so a custom approach stored whole in Firestore can carry one too.

```yaml
# backend/frameworks/<approach>.yaml — optional.
# Absent = today's behaviour, byte for byte (the passthrough guarantee).
# Present = this approach decides which triggers fire, under the skill's ceiling.
interjection:
  min_spacing_seconds: 90     # between two interjections; floor 30 (today's constant)
  max_per_session: 6          # interjections, not counting the greeting
  triggers:                   # a trigger that is not listed never fires
    sim_events:
      kinds: [completion, measurement_commit]   # ⊆ sim_run | step_advance | measurement_commit | completion
    workbench:
      kinds: [table_row]      # ⊆ table_row | calculation | writing | checklist
    idle:
      after_seconds: 240      # no chat, work or talk from ANY device; min 180
      max_per_session: 1      # and it re-arms only after the group does something
    stuck: {}                 # exactly the teacher's *stuck* (1.1.161), no parameters
    group_talk:               # only valid when the approach's setting is group_talk
      min_new_chars: 200      # new transcribed talk since the last look
      when: >                 # what in the talk is worth stepping in for (judged)
        A claim stated without evidence, or two incompatible claims left
        standing, that the group has not taken up itself.
      max_per_session: 3
  rationale: >                # rendered on /project/tutors, never into the prompt
    Why this approach steps in when it does, with a citation.
```

**Validation** (in the model, so a bad block fails at load, in CI):

- `group_talk` is refused unless `setting == "group_talk"`
  (`teaching_framework.py:260`). The transcript reaches the prompt only for
  those approaches (`adk/group_talk_context.py:191-210`), so a one-to-one tutor
  would be interjecting about talk it cannot see.
- Kinds are checked against the shared sets, the way gate 3 and the guidance
  already share one (`adk/proactive_reactive.py:50-57`).
- `min_spacing_seconds >= 30`, `idle.after_seconds >= 180`. 180 s because
  transcribed talk arrives 1–2 minutes late (segments are ~50 s,
  `protocols/recording_routes.py:58-60`, then long-running recognition), so a
  shorter idle would fire on a group that is mid-sentence.
- `triggers: {}` is legal and means *never interject* (the greeting still
  happens). That is an approach's way of saying "restraint" explicitly.

**Precedence (replaces the 2026-11-24 paragraph).**

| | Who sets it | Today's field |
|---|---|---|
| Whether the tutor may interject at all | the **skill**, as a ceiling | a tutor skill (`isTutor`) may; a teacher tool never does |
| Hard cap per session, all proactive turns | the **skill** | `proactiveMaxPerSession` (`db/models/__init__.py:228`) |
| Floor on spacing | the **platform** | `PROACTIVE_COOLDOWN_SECONDS = 30` (`proactive_routes.py:86`) |
| Which triggers, how far apart, how many | the **approach** | new `interjection` block |
| No approach, or no block | **today's rules** | `proactiveEventReactive` etc. on the skill |

The skill's per-kind opt-in (`proactiveEventReactive`) keeps working for a
tutor with no approach block. That is how KineBot, LED Planck and problem-set
hints work today, and they are unchanged. The per-skill spacing and kind list
that 1.1.154 M4 proposed are **not built**: decision 1 puts them on the
approach.

⚠️ `isTutor` is parsed by the seed (`admin/platform_seed.py:152`) but is **not
a field on `SkillConfig`**, so the gate cannot read it today. M1 adds it (one
field, written by the seed on both pipelines).

**Passthrough, stated as tests.** No approach, an approach with no block, or a
skill that is not a tutor: the gate returns the same answer for the same input
as today, the sentinel strings are the same, and the agent prompt is
byte-identical. The block is added to **no** YAML file in the commit that adds
the mechanism. Values arrive in a separate commit after JB/AR confirm them,
because every class whose tutor uses that approach changes when they land.

### How the server decides to fire

Path B stays: the backend decides, the browser fires the turn through the normal
AG-UI chat stream (`lib/proactiveEventCheck.ts:1-21`). Nothing here makes the
server start a turn on its own. That matters for one reason: **only the browser
knows a draft is being typed**, so a server-started turn could not honour
1.1.154 M1.

`POST /api/sessions/{id}/proactive-event-check` gains:

- `composing: bool` (1.1.154 M1's field). `true` → refuse with `composing`.
- `eventKind: "tick"` for the time-based triggers (below). The client never
  names `idle`, `stuck` or `group_talk`. The server decides which, if any,
  holds.
- `eventPayload.element` on `workbench_commit` (`table_row | calculation |
  writing | checklist`).
- Response: `nextCheckSeconds` — when to tick again, or absent to stop ticking.
  An approach with no time-based trigger answers absent on the first tick, so a
  passthrough session makes **one** extra request per page load and then none.

The gate, in order. Gates 1, 4, 5 and 7 are today's; 2, 3 and 6 change only
when a block is present:

1. Skill exists.
2. **Resolve the approach** with `resolve_active_teaching(session.activity_id,
   group_tags=user.group_tags)` (`adk/tutor_resolution.py:178-211`), then
   `effective_framework(framework_id)`. The session index already carries the
   activity (`db/models/chat_session.py:54`). Block present → the skill must be
   a tutor. Block absent → today's `skill.proactive_event_reactive` check
   (`proactive_routes.py:373-379`), unchanged.
3. The kind is allowed: block present → listed in its triggers; absent →
   today's allowlist (`:381-387`).
4. Session exists.
5. Student silence: `last_student_message_at` against the skill's
   `proactive_heartbeat_seconds` (`:405-412`), as today, plus `composing`.
6. Spacing: block present → `max(30, min_spacing_seconds)`; absent → 30
   (`:414-424`). Reads `max(last_proactive_turn_at, proactive_claimed_at)`, see
   *claim*.
7. Caps: the skill's `proactiveMaxPerSession` (`:433-439`), then the approach's
   `max_per_session` and any per-trigger cap, read from a new
   `proactiveCountsByTrigger` map on the session index.
8. **Claim** (new, only for block-present sessions). A Firestore transaction
   stamps `proactiveClaimedAt` on the session index and fails if another device
   claimed within the spacing. Today the cooldown is stamped only *after* the
   turn runs (`adk/callbacks/session.py:597-603`). That was fine for a sim press
   on one device. With every device of a group ticking, two could both pass gate
   6 in the 2–5 s a turn takes, and the second would then hit the group turn
   lock (1.1.53). The claim makes the first one win cleanly.

All new Firestore reads in this `async def` route go through
`asyncio.to_thread` (the *Blocking I/O inside an `async def` route* footgun).
The existing `get_session_index` call at `:391` is synchronous on the loop
today; move it at the same time.

The sentinel stays `[event_reactive:<kind>]`. That buys three things already
built for any kind matching the pattern: the browser hides it
(`lib/proactiveSentinels.ts:35`), the after-agent callback counts it and stamps
the cooldown (`adk/callbacks/session.py:41`, `:597-603`), and telemetry tags it.

**The guidance has to cover every kind.** The reactive block is appended only
when the skill opts in and has a `reactiveTemplate`
(`adk/proactive_reactive.py:120-124`, wired at `adk/agent.py:955`), and
`concept-dialogue` has neither. Its text also says *"the student has just
committed a meaningful action in the workbench"* (`:63-66`), which is false for
idle, stuck and group talk. So M1 adds:

- a platform default per kind (short, written once in `proactive_reactive.py`),
  used when the approach has a block and the skill has no `reactiveTemplate`;
- the block is appended when *either* the skill opts in (today) *or* the
  resolved approach has an interjection block. Only those prompts change.
- One rule in every kind's text: **one short turn, one question, about what
  just happened; never repeat a question the student has not answered yet.**

### Trigger: sim events (decision 1)

Exactly today's path, with the approach choosing the kinds. This alone is most
of what the teachers asked for on 23 November, and it ships in M1.

- The catalogue rule `tutorTurnOn` still narrows a sim's own events first
  (`lib/proactiveEventCheck.ts:161-170`, 1.1.155 M2).
- `sim_run` is listed only where the approach needs it (POE's *observe*). Every
  press of *Run* is the "about nothing" complaint.

### Trigger: workbench entries

A deliberate entry, never a keystroke:

| `element` | Fires when | Today's push |
|---|---|---|
| `table_row` | a row's last empty cell is filled, the first time | `table.commit` on every cell blur |
| `calculation` | a result is committed | `calculator.commit` |
| `writing` | the student saves a sheet (it already makes a card) | `writing.commit` |
| `checklist` | a step is marked done | `progress.advance` → `step_advance` |

The elements name `workbench_commit` explicitly instead of relying on the token
mapper, and `commit` stops matching `measurement_commit` for them (the
correction above).

**Passthrough for this change:** with no block, the gate maps
`workbench_commit` back to the kind it maps to today (`measurement_commit`, or
`step_advance` for the checklist) and mints today's sentinel. A KineBot lesson
with a table therefore behaves as it does now. Only an approach with a block
sees the difference.

### Trigger: idle and stuck — where they run

**Client timer, server decision.** The retired Phase B put the timer in the
browser because only the browser knows about tab visibility and the composer
(`proactive-tutor.md:71`). That is still true. But a group has several devices,
and one quiet screen is not a quiet group. Only the server sees all of them.
So:

- **Browser** (`hooks/useInterjectionTick.ts`, mounted where `onProactiveTrigger`
  is, `app/chat/[...path]/page.tsx:1322`): ticks only while the tab is visible,
  the composer is empty, no run is in flight, and the last answer asked for
  another tick. Interval: the server's `nextCheckSeconds` (default 30). It owns
  *can this screen be interrupted now?*
- **Server**, on `tick`: owns *is the group idle or stuck?*
  - **idle**: `now − max(last student message, lastWorkAt, lastTalkAt) ≥
    after_seconds`, the group has worked (≥ 1 student message or a work stamp),
    no idle has fired since the last work, and the per-trigger cap allows.
  - **stuck**: the **same predicate** the teacher's chip uses. Today it is
    inline in `compute_group_signals` (`analytics/live_class.py:115-120`, with
    the thresholds at `:32-34`). M3 lifts it into one pure function both call,
    the way the event kinds are one set. A tutor that called a group stuck
    when the teacher's screen did not would be two answers to one question.
  - **group talk** (next section).
  - Precedence when several hold: group talk > stuck > idle.
- **No device is composing.** The draft rule has to hold for the group, not the
  tab. The presence heartbeat already runs every ~2.5 s per visible device
  (`db/group_sessions.py:400`, `touch_presence`). It gains `composing`, and the
  gate refuses if any device of the group reported composing in the last 10 s.

**Talk counts as work.** Today the work stamp has no talk kind
(`WORK_KINDS` at `db/group_work.py:44` is `table, writing, checklist,
concept_map, sim, document`, and `touch_work` drops any other kind at `:70`).
A group discussing out loud with the recorder on reads as quiet, then *stuck*,
on the teacher's screen, and would read as idle here. M3 adds `talk` to
`WORK_KINDS`, and the background transcription task
(`protocols/recording_routes.py:55-103`) calls `touch_work(group, "talk")` when
a segment comes back with text. That fixes the
teacher's chip too, which is 1.1.161's surface: say so in its doc when it ships.

⚠️ **An interjection clears the teacher's *stuck* chip.** The chip's clock is
`last_message_at` (`live_class.py:101`), which every tutor turn updates,
including a proactive one (`db/models/chat_session.py:75`). So a tutor that
steps in on *stuck* also turns the chip back to *active* for the teacher, while
the group may still be stuck. Either the live view reads the student's last
message instead, or the tutor leaves *stuck* to the teacher. That is open
decision 3.

### Trigger: group talk

Only for an approach whose `setting` is `group_talk` and a class that records
(`group_talk_applies`, `adk/group_talk_context.py:191-210`). Since 2026-11-30
that tutor already reads the last 5 minutes of transcript on every turn
(`WINDOW_SECONDS`, `MAX_CHARS` at `:44-46`). What is new is a turn **without** a
student turn.

1. **Is there new talk?** The transcription task stamps `lastTalkAt` (above).
   On `tick`, the gate compares it with `groupTalkSeenUntil` on the session
   index. No new talk → no further work. This keeps the gate to Firestore doc
   reads; it queries `recordings` only when there is something new.
2. **Is there enough of it?** The segments newer than the watermark
   (`read_recent_group_talk`, `:168`, the same window the prompt sees) must add
   up to `min_new_chars`. The watermark moves forward either way.
3. **Is it worth stepping in?** A one-shot judge,
   `llm.generate(purpose="interjection_check")`, with the approach's `when`, the
   new talk, and the tutor's last message. It returns `{interject: bool,
   reason}` (reason ≤ 120 characters, logged). A new `purposes:` key in
   `config/models.yaml` (`:193-203`), flash-lite, so `make check-model-calls`
   stays green.
4. Then the normal gates: composing, spacing, caps, claim.
5. The turn is `[event_reactive:group_talk]`. The tutor's prompt already
   carries the transcript block, so it sees what it is reacting to.

**Why a judge, not "fire on any new talk".** Without one, the tutor speaks
every time the spacing allows, which is the *about nothing* complaint again. The
alternative, letting the turn itself decide to stay silent, would still show a
bubble or need a hidden "no reply" path through AG-UI. The judge costs about a
second, inside a request nobody waits on.

**Consent.** JB agreed on 2026-11-30 that the tutor may read the transcript in
real time ([group-talk-to-tutor](group-talk-to-tutor.md) M1). The judge sends
the same text to the same model, region and retention, as a separate call.
*Inferred* to be inside that agreement. **Confirm with JB** (open decision 4)
before M4 ships.

**Known limits.** Talk reaches the tutor 1–2 minutes after it is said. One
shared microphone, no speakers (group-talk-to-tutor M3), so the tutor says
"someone in your group said …". Two devices recording one group are de-duplicated
by `pick_segments` already (`:120`).

### Logging: every proactive turn names its trigger

**Chat-turn rows.** `emit_chat_turn` (`observability/chat_log.py:120-145`)
gains `trigger: str | None`. Values: `greeting`, `sim_run`, `step_advance`,
`measurement_commit`, `completion`, `workbench_commit`, `idle`, `stuck`,
`group_talk`. It is set on the student-role sentinel row **and** on the tutor
rows of the same invocation. NULL means a turn a student started, and every row
before this ships.

- Where it is computed: the emit loop at `adk/callbacks/session.py:316-385`
  already has the invocation's user text. Parse it with the existing
  `_EVENT_REACTIVE_PATTERN` (`:41`) and the greet sentinel (`:40`). No new state.
- BigQuery: one line in the `chat_turns` view
  (`infrastructure/modules/chat-logs/views.tf`, beside `group_talk_injected` at
  `:103`), and the research projection (`analytics/research_logs.py:125`,
  `:492`). **The view change needs `make tf-plan ENV=<env>` then
  `make tf-apply ENV=<env> GO=1` on test and prod** (dev's plan runs on push),
  in the same change window as the release, or the column reads NULL.
- It fixes 1.1.166's *gap 2* as a side effect. The research lens excludes only
  `[session_start]` (`analytics/research_logs.py:86`), so sim sentinels count
  as student turns. `role = 'student' AND trigger IS NOT NULL` is every
  synthetic row.

**Gate decisions.** One structured log line per check: `event:
"proactive_check"`, session, group, framework id, kind, the trigger chosen,
fired or the refusal reason, and the judge's reason. Cloud Logging only. No new
table, no `tf-apply`. M0 on 2026-11-24 could not tell *why* 84 checks fired
nothing, because only a fire is logged (`proactive_routes.py:455-461`).

**Keeping an arm stable.** A YAML edit to an approach's block changes the arm
without changing `tutor_id`, `tutor_version` or `framework_id`. During a study,
freeze the block. Git history is then the record (open decision 6).

### Agent Engine quota

Prod's quota is **600 session-event appends per minute**, raised from 100 after
the 25 November lesson lost chat turns
([notes-2026-11-23-session-feedback.md](../../../notes-2026-11-23-session-feedback.md),
*Found in the same logs*). A session write that hits it is now retried with
backoff (`adk/session.py:386`, `_append_with_retry`).

- **The gate and the tick append nothing.** They read Firestore only. A test
  asserts no session-service call on a `tick`.
- **A proactive turn appends about 3–5 events** (*inferred*: two appends before
  the model, `docs/upstream-feedback.md:1546-1549`, then the reply and its state
  delta). M0 Q4 measures it.
- **Worst case**, 9 groups, one interjection per group every 90 s: 6 turns a
  minute, ~30 appends. The 25 November lesson ran 20–60 sim pushes a minute.
  Well inside 600.
- **The real risk is the burst**, not the average. The spacing floor, the claim
  and the per-session caps bound it by construction.

### Cost per lesson

*Inferred*, from list prices: flash-lite at $0.30 / $2.50 per million input /
output tokens (`observability/llm_metrics.py:33`).

| Item | Assumption | Per lesson, 9 groups |
|---|---|---|
| Interjection turns | cap 6 per group, ~15k input + ~150 output tokens each | 54 turns × ~$0.005 ≈ **$0.27** |
| Group-talk judge | at most one per new segment (~50 s), ~1.5k tokens | ≤ ~650 calls ≈ **$0.30** |
| Ticks | Firestore reads only, ~4 per tick, every 30 s per device | ≈ **$0.01** |

**Under $1 a lesson** even at every cap. The 15k-token prompt is a guess. M0 Q2
replaces it with prod's median.

### Starting values per approach — **for JB/AR to confirm**

Nothing below ships until they do. Each row's reason is drawn from the
approach's own summary in its YAML.

| Approach | Sim events | Workbench | Idle | Stuck | Group talk | Spacing | Cap | Why |
|---|---|---|---|---|---|---|---|---|
| ESRU | `completion`, `measurement_commit` | `table_row` | off | on | — | 90 s | 6 | A reading or a row is *information collected*; *Use* is the move most often skipped (`esru.yaml` summary) |
| Authentic Dialogue (+ three) | `completion` | — | off | on | — | 120 s | 4 | The dialogue is built from the student's own utterance; stepping in on events drifts towards IRE |
| POE | `sim_run`, `measurement_commit`, `completion` | — | off | on | — | 60 s | 8 | *Observe* happens at the run: the moment to ask what they saw against what they predicted |
| 5E | `completion`, `measurement_commit` | `table_row` | **candidate: 240 s** | on | — | 90 s | 6 | Explore before explain; idle is the one candidate for a trial, as re-engagement in *Explore* |
| CER (+ components) | `measurement_commit`, `completion` | `table_row`, `writing` | off | on | — | 90 s | 6 | Evidence just taken, or a claim just written, is when to ask for the missing component |
| Toulmin | `completion` | `writing` | off | on | — | 120 s | 4 | A written claim is when to ask what would count against it |
| Accountable Talk (+ moves) | — | — | off | on | on, `min_new_chars` 200 | 180 s | 4 | Built from the group's talk; restraint is its wait time (`accountable-talk.yaml:38-42`) |
| No approach | today's skill rules | | | | | 30 s | skill's | Passthrough |

Two things JB/AR may want to know before confirming:

- On prod, **a tutor with no approach is still silent on sims** in a
  teacher-built activity. Decision 1 changes nothing for those classes. M0 Q1
  says how many there are.
- The two tutors piloted on 29 November (`sokratisk-tutor-ansigt`,
  `didaktisk-tutor-ansigt`) are prod Firestore tutors. If they carry a custom
  approach rather than a YAML one, their block is set in Firestore, and there is
  no editor for it yet (see *What this doc does not do*).

## Milestones (re-sequenced 2026-12-08)

The milestone list of 2026-11-24 is kept [below](#milestones-as-proposed-2026-11-24)
for the record.

### M0 — read-only prod queries, for M (~0.25d)

Read-only, `aipla-prod-2026`. Nobody but M runs them.

- **Q1. Which approach do live classes teach with?** Firestore `classes` →
  `tutor_id` → `tutors.framework_id`, for classes with a turn in the last 30
  days. Counts by framework id, including none. Tells us how many classes
  decision 1 reaches at all.
- **Q2. How big is a tutor turn?** `chat_turns`, last 30 days, role `tutor`,
  skill `concept-dialogue`'s prod id: p50 / p90 `token_in`, `token_out`.
  Replaces the cost table's guess.
- **Q3. The 29 November arms.** Firestore `tutors` docs
  `sokratisk-tutor-ansigt`, `didaktisk-tutor-ansigt`: `framework_id`, and if it
  is `custom-*`, the `authored_frameworks` doc. Says where their block would
  live.
- **Q4. Appends per turn.** Cloud Monitoring, Agent Engine session-event append
  count (`europe-west1`) over the 25 November lesson, divided by `chat_turns`
  rows plus `workbench_events` rows in the same minutes.
- **Q5. Transcription lag.** Firestore `recordings` for one 25 November group:
  `createdAt` against the time the transcript was written, if a timestamp for
  that exists. If none does, say so; M4 then stamps one.

### Prerequisite — 1.1.154 M1, never interrupt a draft (~0.5d)

Built there, not here. Nothing below ships before it.

### M1 — interjection policy as approach data, and sim events (~1.25d)

- `InterjectionPolicy` sub-model + validation; `TeachingFramework.interjection`.
- `SkillConfig.is_tutor`, written by the seed.
- Gate changes 2, 3, 6, 7, 8; `composing`; the decision log line; reads off the
  loop.
- Guidance per kind; the block appended when the approach has a policy.
- `generate_tutor_docs.py` renders the block and its `rationale`; `make
  tutor-docs`, `make check-tutor-docs`.
- **No YAML gets a block in this commit.** A second commit adds the confirmed
  values.
- Correct the stale comments found 2026-12-08: `protocols/proactive_routes.py`
  `:264-266` and `:427` still say "90s cooldown" (the constant is 30), and
  `skills/routes.py:101-104` says the frontend reads `proactiveEventReactive`
  before calling the gate (nothing does).

### M2 — every proactive turn names its trigger (~0.5d)

`trigger` on chat rows, the view, the research projection, the
`tf-apply` on test and prod. **Ships in the same release as M1**, so no lesson
runs an interjecting approach unlogged (decision 4).

### M3 — the tick: idle and stuck (~1d)

`useInterjectionTick`; the shared *stuck* predicate; `touch_work(…, "talk")`
(the 2026-12-10 addendum on [1.1.161](live-status-counts-workbench-work.md)
proposes `touch_work("recording")` from `recording_routes.py` as a ~30 min fix;
if that lands first, reuse its kind rather than adding a second);
`composing` on the presence heartbeat; idle's re-arm; `nextCheckSeconds`.

### M4 — group talk (~1d, after JB confirms decision 4)

`lastTalkAt` and the watermark; the `interjection_check` purpose and prompt;
the judge's reason in the decision log.

### M5 — workbench entries (~0.5d)

`workbench_commit` with `element`; the table's row-complete detection; `commit`
no longer maps the three elements to `measurement_commit`; the legacy mapping
for no-block sessions. Fix the two wrong comments.

### M6 — first lesson and re-measure (~0.5d)

After a lesson with an approach that has a block: interjections per group by
trigger, refusals by reason, how long after the last student message each one
landed, and whether a student message followed within ~10 s (the *trying to
answer* signature from 22 October).

## Acceptance criteria

1. A framework with no `interjection` block, no framework, or a non-tutor skill:
   the gate's answers, the sentinels and the prompt are the same as today. The
   existing proactive tests pass unchanged.
2. An approach whose block omits a trigger never fires it, even on a skill that
   opts in.
3. No proactive turn exceeds the skill's cap, the platform's 30 s floor, or the
   approach's caps.
4. No proactive turn starts while **any** device of the group is composing.
5. Two devices ticking at the same moment produce at most one turn.
6. *stuck* fires exactly when the teacher's chip would say *stuck*, from one
   function.
7. A group whose only activity is transcribed talk is not idle.
8. A group-talk interjection fires only on new talk the judge accepts, and only
   for a group-talk approach in a recording class.
9. Every proactive turn's student and tutor rows carry `trigger`. Every gate
   check logs its decision.
10. A `tick` makes no Agent Engine call.

## Tests

- `test_proactive_event_check.py`: each gate with and without a block; the
  no-block answers equal a recorded table of today's answers (passthrough as a
  test); `composing`; the claim under two concurrent calls; caps per trigger.
- `test_teaching_framework.py`: the validators (group talk on a one-to-one
  approach refused; unknown kinds; floors).
- `test_proactive_reactive.py`: the client kinds equal the frontend's
  `MEANINGFUL_EVENT_KINDS` plus `tick`; guidance exists for every sentinel kind.
- `test_tutor_framework_injection.py`: prompt byte-identical with no block;
  guidance present with one.
- `test_live_class.py`: the shared *stuck* predicate gives the same answers as
  before; talk counts as work.
- `test_interjection_group_talk.py`: no new talk → no judge call; new talk
  under `min_new_chars` → none; judge says no → no fire, watermark moves;
  one-to-one approach → never.
- Chat-log: `trigger` on both rows of a sentinel invocation; NULL on a typed
  turn.
- A `tick` through the real route with a fake session service that fails on any
  call.
- Frontend: `useInterjectionTick` (hidden tab, non-empty composer, run in
  flight → no request; absent `nextCheckSeconds` stops it); the mapper
  (`table.commit` no longer maps to `measurement_commit`). Fresh in-memory
  `localStorage` per test, and `make test-frontend-ci-node`.
- Smoke: a variant of `make smoke-group-talk` that waits for an unprompted
  turn after the spoken sentence.

## Open decisions

| # | Question | Who | Options | Recommendation |
|---|---|---|---|---|
| 1 | Starting values per approach | JB/AR | the table above · their own | Confirm or edit the table; nothing ships to YAML until then |
| 2 | Is idle on for any approach in the first lesson? | JB/AR | off everywhere · 5E only, as a trial | 5E only, 240 s, once per session, and read M6 before widening |
| 3 | When a group is *stuck*, does the tutor step in or leave it to the teacher? | JB/AR, then M | tutor steps in (and the live view reads the student's last message, so the chip stays) · teacher only | Tutor steps in, **and** change the chip's clock in the same release, so the teacher still sees it |
| 4 | Is the group-talk judge inside JB's 2026-11-30 data-use OK? | JB | yes · no (then fire on new talk without a judge, or not at all) | Ask before M4. Same model, region and retention as the tutor turn |
| 5 | Is the platform default guidance per kind acceptable, or does each approach need its own? | AR/JB | platform default · per-approach `guidance` field | Platform default now; a per-approach field only if M6 shows it is needed |
| 6 | Freeze approach blocks during the master's study? | M with the student | freeze · log a block revision on every row | Freeze. Git history is the record, at no build cost |
| 7 | Custom approaches (Firestore): may they carry a block, and who edits it? | M | YAML only for now · an editor field | YAML only until M0 Q3 says the study arms need it |

## What this doc deliberately does not do

- It does not choose final numbers. 1.1.154 records why: JB retracted the last
  ones. The table is a starting point for JB/AR.
- It does not bring back the idle heartbeat as a global feature. Idle is only
  ever a trigger an approach opts into, off by default, and only after the group
  has worked.
- It does not let a server start a turn. The browser always fires it, because
  only the browser knows about a draft.
- It does not add an in-app editor for the block. Published approaches are
  edited in YAML, the same as `explainPolicy` and `simControl`
  (`teaching_framework.py:270`, `:284`), which have no editor either. That
  corrects the 2026-11-24 M1 line *"Researcher-editable in-app like the rest of
  the tutor"*: those knobs are not.
- It does not tell a non-group-talk tutor that a recording is running. That is
  group-talk-to-tutor M0a.

---

## Earlier milestones and evidence (kept as written)

### M0 — evidence (**done 2026-11-24**), and what it changes

Prod, class `f2b1419f2e54`, 23 November, 13:53–14:51 local time:

- **84** `POST …/proactive-event-check` calls, all 200, and **0** proactive
  turns. The student-side messages were 76 typed turns and 8
  `[session_start]` greetings, with no `[event_reactive:*]` sentinel at all.
- The tutor said nothing unprompted about **505** sim pushes
  (`bohr-spektrum` 404, `li-ion-batteri` 101).
- This matches [1.1.154](../v1.1.0-feedback/tutor-pacing-and-reactivity.md)
  F4: teacher-built activities run `concept-dialogue`, which opts in to
  `proactiveGreet` but not `proactiveEventReactive`, so gate 2 answers *skill
  opted out*. (Inferred: the skill's prod Firestore id was not resolved to a
  name. Refusal reasons are not logged, which is worth fixing in M5.)

**What this changes.** On 23 November the tutor was not too restrained. It
was **switched off for the sims**. The first step towards "more active" is not
this doc. It is 1.1.154's **open question 1**: should `concept-dialogue` opt in
to sim-reactive turns for `completion` and `measurement_commit`? That is a
decision for M and JB plus about half a day (1.1.154 M4). It should be decided
and tried in a lesson **before** M1–M5 here are sized, because it may be most
of what the teachers meant.

> **2026-12-08:** decided, in a different shape: per approach, not per skill
> (decision 1). It is M1 above.

Still to measure once reactive turns are on: how long after the last student
message each proactive turn lands, and whether a student message follows
within ~10 s (the *trying to answer* signature from 22 October).

### Decision with AR/JB (~0.25d) — as proposed 2026-11-24

1. Is interjection a **research variable** (differs between the compared tutors
   and is logged), or a **product default** (same everywhere, tuned)? The schema
   above serves both, but the defaults differ.
   — **Answered 2026-12-08 by M: a research variable** (decision 4).
2. Which approaches get which triggers, and is any trigger off-limits for
   pedagogical reasons, for example silence for Socratic?
   — **Now the starting-values table, for JB/AR.**

### Milestones as proposed 2026-11-24

Superseded by the re-sequenced list above. Kept for the record.

- **M1 — interjection policy as tutor data (~0.75d).** The `interjection` block
  in the framework schema and loader, read by the proactive gate after the
  skill ceiling. Generated docs regenerate (`make tutor-docs`; `make
  check-tutor-docs` is CI-gated). Researcher-editable in-app like the rest of
  the tutor.
- **M2 — the *stuck* trigger (~0.5d, needs 1.1.161).** A new
  `MEANINGFUL_EVENT_KINDS` entry `stuck`, raised server-side from the corrected
  live signal. It is never raised from the client, because the server knows the
  signal. Keep the backend/frontend set equality in `test_proactive_reactive.py`.
- **M3 — a workbench trigger (~0.5d).** A deliberate workbench commit (a
  completed table row, a submitted writing draft) becomes an event kind, as
  `measurement_commit` already is for sims. Keystrokes never count.
- **M4 — the group-talk trigger (~0.5d, needs group-talk-to-tutor M0).** With
  the recent transcript in context, the tutor may interject on a claim in the
  discussion, only for approaches whose `setting` is `group_talk`. This
  inherits group-talk-to-tutor's consent gate unchanged.
- **M5 — every interjection says why (~0.5d).** The chat-log row gains
  `trigger` (`greeting | completion | stuck | …`) instead of the reader parsing
  it out of a sentinel string. The research views can then count interjections
  per tutor, which is the comparison the study needs.

Acceptance criteria as proposed 2026-11-24 (all carried into the list above):
a framework with no block produces exactly today's proactive turns; a framework
that lists `stuck` interjects once when a group goes from working to stuck, and
not while the composer has text; no proactive turn exceeds the skill's ceiling;
each proactive turn's log row names its trigger.
