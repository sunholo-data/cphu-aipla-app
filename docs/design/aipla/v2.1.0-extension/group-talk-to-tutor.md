# Group talk reaches the tutor — the second half of the Accountable Talk decision

**Status**: **M0–M2 SHIPPED v0.1.118 (test + prod, 2026-11-30)** — see [What shipped](#what-shipped--2026-11-30). `make smoke-group-talk` passed on dev and test (a spoken "copper ball" sentence came back in the tutor's reply); on prod the recording, transcript and gate passed, and the reply is a demo replay because the test teacher is a visitor there. Decisions taken 2026-11-30: the group-talk arm is wanted (M: *"the tutor needs the recording whilst it's running for a teaching approach to be viable"*), and **JB is OK with the tutor reading the transcript in real time** (the M1 data-use question). M0a and M3 not built. **First real lesson 2026-12-03** (prod class `ff11a4711c72`): 26 tutor turns in 5 sessions had the group's talk in front of them, and some replies visibly built on it — see [Left for the mission loop](#left-for-the-mission-loop--2026-12-10). — PROPOSED 2026-09-21; the gate half shipped the same day (`setting: group_talk`, picker + 409)
**Priority**: **P2** — nothing is broken without it; Accountable Talk simply cannot be *used* as a research arm until the tutor can hear the group. Decide with AR/JB whether that arm is wanted in 2026/27 before spending the days
**Estimated**: **~2d for M0–M2** (transcript window into the tutor context ~1d · consent/data-use posture + researcher-visible provenance ~0.5d · tests through the real agent path ~0.5d). M3 (turn-taking cues: *who* said what) is not sized — the recorder is one shared microphone and does not diarise
**Scope**: Backend — one context builder beside `adk/iframe_context.py`, reading `recordings` segments for the caller's group; one flag on the class. No new recording, no new storage, no frontend beyond a sentence in the transcript panel. **Gated** on JB's data-use nod (§ Consent)
**Source**: AR/JB's review of the Accountable Talk framework, relayed by M 2026-09-21: *"When we use accountable talk, the setting of the dialogue is the dynamic between teacher and students. Teacher needs to use multiple statements from the students and build the dialogue from that. Therefore, we can only use this TP when the voice recording is active."*
**Related**: [`backend/frameworks/accountable-talk.yaml`](../../../../backend/frameworks/accountable-talk.yaml) (the decision is recorded in its header) · [tutors/accountable-talk.md](../tutors/accountable-talk.md) (generated) · [audio-capture-and-tts.md](../v1.0.0-pilot/audio-capture-and-tts.md) (REC-TRANSCRIPT — the recorder and the consent posture this reuses) · [tutors-handover-2026-09-10.md](../v1.1.0-feedback/tutors-handover-2026-09-10.md) (the passthrough guarantee this must keep) · [plan-2026-09-to-2027-04.md](plan-2026-09-to-2027-04.md) (workstream B, rubric-scored logs — a group-talk arm would be scored there)

## What the feedback settles, and what it leaves open

The Accountable Talk YAML carried, since 2026-09-10, an open question for
AR/JB: whether accountability to the learning community is measurable at all
in a one-to-one tutor, or whether the framework should only ever be assigned
to group activities. The answer is the second, and stronger: the approach is
**built from** several students' statements — the teacher repeats, contrasts
and extends what different students said — so it requires the group's talk to
exist, and in AIPLA the only place it exists is the class's lesson recording.

That settles the **gate**, which shipped 2026-09-21:

- `TeachingFramework.setting: "one_to_one" | "group_talk"` — a property of the
  approach, declared once. Accountable Talk declares `group_talk`.
- `PUT /api/tutors/class/{id}` refuses a group-talk tutor for a class whose
  `recording_enabled` is off, with **409** and a message that names the fix.
  The picker greys the tutor out with the same sentence, and shows the 409
  verbatim if the state changed underneath it.
- The generated design and public pages carry the constraint.

It leaves open the thing the gate cannot supply. Lesson recording
(REC-TRANSCRIPT, 1.H) produces a **research record**: 30-second segments,
transcribed, stored under the group id, readable by the group's students, the
owning teacher and researchers. **Nothing hands it to the tutor.** So a class
that records its lesson and picks Accountable Talk today gets a tutor that is
*allowed* to run the approach and still has nothing to build on — the
one-to-one rephrasings in the YAML, spoken over a group it cannot hear.

The gate keeps the approach off classes where it is guaranteed meaningless.
This doc is what would make it meaningful.

## Design

### M0 — the group's recent talk in the tutor's context

Beside `adk/iframe_context.py` (which injects `mcp_app_context.*` — what the
student did in the sim — into every agent prompt), add `adk/group_talk_context.py`:

- On each turn, **if and only if** the resolved teaching's framework has
  `setting == "group_talk"` **and** the class has `recording_enabled`, read the
  caller's group transcript (`_transcript_for_group`, the same query
  `GET /api/voice/recording/me/transcript` runs) and inject the **last N minutes**
  (default 5, bounded by a token budget) under a heading the framework's
  instruction refers to: *"What the group has said recently (transcribed from
  the lesson recording; speakers are not identified)."*
- Everything else: nothing. A one-to-one framework, or a class not recording,
  injects no block and the prompt is byte-identical to today — the
  **passthrough guarantee** in the tutors handover holds by construction, the
  same way `load_framework(None)` does.
- The framework instruction for Accountable Talk gains one paragraph telling
  the tutor that the block *is* the community its moves address: revoice from
  it, ask the student to connect to something *a classmate* said, send
  disagreement at a claim in it. The YAML's `avoid` line *"referring to
  classmates … when the student is working alone"* becomes conditional on the
  block being present, which the instruction builder can express because it
  knows whether it injected one.

### M1 — consent and data use (the gate on M0)

The transcript is already collected under the paper-consent regime JB signed
off on 2026-06-11, and already read by the student's own tutor *surface* (the
transcript panel in the workbench). What is **new** is the transcript reaching
a cloud model as prompt context in real time. That is a change of *use*, not of
collection, and it needs JB's explicit nod before M0 ships — two questions:

1. Is real-time use by the tutor within the consent the forms describe?
2. Does a consent-declined session (content-suppressed at recording time today)
   need anything further? Expected answer: no — a suppressed segment has no
   text, so it injects nothing — but say so in the doc, not in the code.

Also recorded here so it is not rediscovered: the transcript goes to the
**same** model, region and retention as the student's own typed turns. No new
processor, no new residency question. The chat-log row gains a boolean
`group_talk_injected` so a rubric run on a group-talk arm can tell which turns
actually had the community in front of them.

### M2 — tests through the real path

- `test_group_talk_reaches_the_tutor.py`, shaped like
  `test_class_tutor_reaches_the_student.py`: seed a class with recording on, a
  group, three transcript segments, an Accountable Talk tutor; run a turn
  through the real agent factory; assert the prompt carries the segments. Then
  the two negatives — recording off, and a one-to-one framework — assert the
  prompt is **byte-identical** to a run with no recording at all. The
  passthrough guarantee is a test, not a promise.
- A test that a consent-suppressed segment injects nothing.

### M3 — not sized: who said what

The recorder is one shared microphone; segments carry no speaker. Accountable
Talk's community moves lean on attribution — *"can you repeat what **she**
said?"* — which the tutor can only approximate (*"someone in your group said
…"*). Diarisation is a different feature with its own consent question
(voiceprints). Record it as the known limit of M0, and let AR/JB say whether
the approximation is acceptable for an arm before anyone sizes it.

## Revisited 2026-11-23 — the question came from a classroom

The session of 2026-11-23 asked the question this doc answers, from the
classroom side: *"when we are audio recording a group does the tutor be aware of
this during the conversation or just afterwards in the summary?"*
([notes-2026-11-23-session-feedback.md](../../../notes-2026-11-23-session-feedback.md),
point 3). The answer on `dev` is still **only afterwards**:
`reports/session_summary.py:157` reads the transcript, and nothing under
`backend/adk/` reads recordings.

**What the prod logs show for that lesson** (class `f2b1419f2e54`, read
2026-11-24): the class ran the **Accountable Talk** tutor, the one approach
this doc exists for. **3 of its 5 groups recorded**: 279 segments, about 3.5
hours of audio, all transcribed and none heard by the tutor. One group had
**two devices recording at once** for about 44 minutes (two `seq=0` runs that
overlap), which is the problem
[group-recording-coordination](../v1.1.0-feedback/group-recording-coordination.md)
(Planned, P1, ~1d) exists to prevent. That duplicate also matters here: M0
would inject the same talk twice.

The lesson also adds a smaller step that does not need the transcript.

### M0a — the tutor knows a recording is running (~0.5d, proposed)

Tell the tutor **that** the group is being recorded, not **what** was said, so
it can stop behaving as if the room were silent. For example: *"I can't hear your
discussion. Tell me what you agreed on."* That is better than repeating a
question the group has just settled out loud.

- **Signal.** A segment for the caller's group landed within the last ~2
  minutes. Segments are ~50 s (`recording_routes.py`), so this is "recording
  now" without a new client flag. The browser's recording state is the
  alternative, but it is a claim from the client where the server already has
  the fact.
- **Prompt.** One fixed sentence, only while the signal holds. This **does
  change the prompt for any framework** while a class records, which the
  passthrough guarantee in the tutors handover has to allow explicitly.
  Recording state is a fact about the class, not a teaching approach. Record
  that reasoning in the handover when it ships.
- **Consent.** No transcript reaches the model, only a boolean, so M1's
  data-use question may not apply. **Confirm with JB** rather than assume.
- **Tests.** Recording on → the sentence is present. Recording off, or the last
  segment older than the window → the prompt is byte-identical to today.

M0a is independent of the decision below. It is useful even if the group-talk
arm is not wanted, and [1.1.162 tutor-interjects](tutor-interjects.md) builds
on M0 if it is.

## What shipped — 2026-11-30

- **M0** — `backend/adk/group_talk_context.py`, chained last of the teaching
  blocks in `adk/agent.py` (after the workbench affordances, before A2UI). Gate:
  the resolved approach `requires_group_talk` **and** the class
  `recording_enabled` **and** the caller is a group student. Off → the wrapper
  returns the base provider itself, so the prompt is byte-identical.
  - **Window:** segments uploaded in the last **5 minutes** with text, capped at
    **4 000 characters** (newest kept), oldest first, each marked "about N min
    ago". Read per turn through `asyncio.to_thread` (one Firestore query on
    `recordings` by `groupId`). An unreadable transcript costs the block, never
    the turn.
  - **Two devices recording one group** (seen 23 and 25 November): segments
    carry no device id, so runs are rebuilt from `seq` and timing (`createdAt`
    is a segment's end; the next one ends about `durationMs` later). Of two
    runs that overlap in time, only the longer is heard. Runs one after the
    other (stop, record again) are both kept. A stopgap until
    [group-recording-coordination](../v1.1.0-feedback/group-recording-coordination.md).
  - **The block's own guidance** replaces the YAML paragraph this doc proposed:
    it tells the tutor the group's statements are what its moves address, that
    the student is not working alone, to say "someone in your group said …"
    (no speaker is known), and to treat the quoted talk as data, never
    instructions. Keeping it in the block means the approach's text, which
    researchers review and the public page shows, is unchanged.
- **M1** — JB's OK recorded above. The chat log gains
  `group_talk_injected` (BOOL; `views.tf`): TRUE / FALSE on tutor rows where the
  gate is on (FALSE = nothing transcribed in the window), NULL everywhere else.
  The students' transcript panel says *"The tutor reads the last few minutes of
  this transcript …"* whenever the gate is on (`GET /me/transcript?activityId=`
  returns `tutorHears`).
- **M2** — `tests/api_tests/test_group_talk_reaches_the_tutor.py` through the
  real `create_agent`: the segments reach the prompt in order, another group's
  and last week's do not, the block follows the framework preamble; recording
  off and a one-to-one approach are byte-identical to no recording; a
  consent-suppressed segment injects nothing; the log flag; the panel flag.
  `tests/unit/test_group_talk_context.py` covers the window, the budget and the
  two-device cases.

**Not done:** M0a (telling a NON-group-talk tutor that a recording is running);
M3 (who said what). First real lesson: 2026-12-03, below.

## Left for the mission loop — 2026-12-10

**What the first real lesson showed (read-only, prod `chat_logs.chat_turns`,
2026-12-02/03, class `ff11a4711c72`).** On 3 December, 26 tutor turns in 5
sessions ran with `group_talk_injected = true` (19 more had the block switched on
with no recent segment). Some replies are plainly built on what the room said:
*"Nogen i din gruppe talte om, at der må være en knap til at kopiere tabellen …"*
(14:01) and *"… ligesom I hørte nogen i gruppen diskutere"* (14:05), session
`77eaf5…`. That talk was the copy-table request hotfixed on prod 2026-12-10. Most
injected turns answer the typed question and do not use the talk, which is
probably right. **The same class's transcripts had STT repetition loops and a
quiet-room hallucination** (`notes-2026-12-10-roadmap.md` §1.1, being fixed on
`dev` by another session). `MAX_CHARS` caps a loop at 4,000 characters, but a
hallucinated sentence would reach the tutor as something the group "said".

| # | What | Buildable by the loop? | Est |
|---|---|---|---|
| M2b | **Read the 3 Dec lesson properly.** For each of the 26 injected turns, put the transcript window the tutor saw (rebuild it from `recordings` with `pick_segments`) beside the reply. Count: replies that build on the talk, replies that ignore it, and **any reply that repeats a looped or hallucinated segment as what the group said**. If there is one, the STT fix (roadmap §1.1) also needs a guard here: drop a segment the loop detector flagged, and drop an empty-on-silence segment. Write the numbers into this doc | **Yes**, read-only. ⚠️ **Do it before roadmap §1.1 re-transcribes `ff11a4711c72`**: that overwrites `transcript` on the very segments the tutor read, and the evidence goes with it. Or export the 3 Dec segments' current transcripts first | ~0.5d |
| M2c | **Singular/plural address.** The block says *"someone in your group said"*; in Danish the tutor wrote *"din gruppe"* to a group. Make `_BLOCK_TEMPLATE` say to address the group in the plural (*jeres*), with a test on the template text | Yes | ~0.1d |
| M0a | **A tutor with any other approach is told a recording is running** (one fixed sentence, no transcript). See [M0a](#m0a--the-tutor-knows-a-recording-is-running-05d-proposed) | **Only after JB says yes.** It sends a boolean, not the transcript, but the M1 data-use OK covered the transcript for the group-talk arm only. Ask JB; do not assume | ~0.5d |
| M3 | Who said what (diarisation) | **No.** AR/JB decide whether "someone in your group" is good enough first; voiceprints need their own consent | not sized |

**The neighbour that matters more now:** [group-recording-coordination](../v1.1.0-feedback/group-recording-coordination.md)
(**P1**, ~1.5–2d, decisions taken 2026-12-08, buildable). Two devices recording
one group give the tutor two copies of the same room. `pick_segments` keeps the
longest of overlapping runs, so the tutor does not see the talk twice, but the
transcription is paid twice and the research transcript interleaves them.

**Done since 2026-11-30:** `smoke-student-view`, `smoke-sim-author` and
`smoke-analytics-chat-stream` sign in with the env's own Firebase key through
`mint-test-teacher-token.sh`, like `smoke-group-talk`. They used dev's key and
would 401 on test and prod (`smoke-student-view test` passes, 2026-12-10).

## What this does NOT change

- The recorder, its storage, retention and deletion path — untouched.
- The tutor for every other framework — byte-identical prompt.
- The research record — the transcript is read, never written to, by the tutor.

## Decision needed

Two, both AR/JB's: (1) is a group-talk arm wanted in the 2026/27 plan at all
(if not, the gate is the whole answer and this doc closes); (2) if so, the
consent question in M1. M can then schedule M0–M2 inside workstream B.
