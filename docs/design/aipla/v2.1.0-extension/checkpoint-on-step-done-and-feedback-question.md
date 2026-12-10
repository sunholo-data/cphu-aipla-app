# The tutor checks a concept when its step is done, and asks one feedback question while the group works

**Status**: **PROPOSED 2026-12-10** — **1.1.184**. Nothing built. **Part A** (checkpoint on a finished step) is buildable by a mission loop now for A1–A2; A3 waits on [1.1.162](tutor-interjects.md) M5. **Part B** (feedback question) is buildable for B1–B3 with a teacher-written question; **D1 and D2 below are M's decisions and a loop must not make them itself**
**Priority**: **P2**
**Estimated**: **~5.25d** in all. A0 ~0.25d · A1 ~1d · A2 ~0.5d · A3 ~0.5d · A4 ~0.25d · B1 ~0.75d · B2 ~1d · B3 ~0.5d · B4 ~0.5d
**Scope**: Backend: `db/models/activity_config.py` (`ChecklistItem.concept_id`, an `in_chat` question placement), `adk/progress_context.py` + `adk/checkpoint_tools.py` (a *checkpoint due* line), `adk/proactive_reactive.py` (guidance on `step_advance`), new `db/question_responses.py` + `protocols/question_response_routes.py`. Frontend: the checklist editor in `components/teacher/`, a `FeedbackQuestionCard` in `components/chat/`, copy in `frontend/messages/{da,en}/`
**Dependencies**: [living-concept-map](../v1.1.0-feedback/living-concept-map.md) + [CONCEPT-2](../v1.1.0-feedback/concept-map-steering-sprint.md) (**shipped**: `run_checkpoint`, `record_checkpoint`, `CheckpointCard`) · [1.1.162 tutor-interjects](tutor-interjects.md) (**designed, not built**: its M5 is what lets a ticked step start a tutor turn) · [1.1.154](../v1.1.0-feedback/tutor-pacing-and-reactivity.md) M1 *never interrupt a draft* (**not built**; needed by A3 and B2) · [1.1.78 question-set-element](../v1.1.0-feedback/question-set-element.md) (**designed, not built**: this doc builds its response store and reuses its question schema)
**Source**: M, 2026-11-12, in a Claude Code session: *"while students are learning, the tutor asks them whilst they are working a question, to get feedback. when they have completed X, the tutor checks understanding. concept maps to be incorporated. UI is still very busy"*
**Created**: 2026-12-10

## What the 12 Nov session asked for, and where each part lives

| Asked | Where it is now |
|---|---|
| A ticked step can start a tutor turn | [1.1.162](tutor-interjects.md): the `workbench: checklist` trigger (M5). **Do not rebuild it here** |
| The tutor never talks over a half-typed answer | [1.1.154](../v1.1.0-feedback/tutor-pacing-and-reactivity.md) M1, restated as 1.1.162's prerequisite |
| Fewer trust cards | The card half shipped as 1.1.155 M1 |
| A less busy student screen | [1.1.183](followups-2026-11-05-to-09.md) M1–M3 (look at the views, one ⋯ menu, views B and C) and [roadmap Phase 3](../../../notes-2026-12-10-roadmap.md) |
| A graded judgement per concept | [1.1.144 concept-assessment](concept-assessment.md), prod gated on JB |
| The class concept graph for teachers | [Roadmap 2.2](../../../notes-2026-12-10-roadmap.md) |
| A research survey and consent form | [1.1.178](research-survey-instrument.md), blocked on the instrument |
| **On finishing a step, the tutor checks the concept that step was for** | **Nowhere. Part A of this doc** |
| **One feedback question, asked in the chat while the group works** | **Nowhere. Part B of this doc** |

## What exists today

- **Checkpoints work, but nothing makes one happen.** `run_checkpoint` returns a
  node's check questions and its `doneWhen`; `record_checkpoint` writes the
  outcome and the student gets a `CheckpointCard`
  (`backend/adk/checkpoint_tools.py`). The tool's instruction is *"at a natural
  moment"*, so whether a concept is ever checked is the model's choice.
- **A step does not know its concept.** `ChecklistItem` is `id` + `label`
  (`backend/db/models/activity_config.py`). `ConceptNode` carries
  `check_questions` and `done_when`. Nothing links the two.
- **The tutor already reads both every turn.** `adk/progress_context.py`
  composes `checklist_state_summary` and `checkpoint_state_summary` into the
  prompt, so a *due* line costs no new read.
- **No question can be asked in the chat.** 1.1.78 designs `questionSet` with
  two placements, `workspace` and `session_end`. Its store
  (`db/question_responses.py`) does not exist.

## Decisions for M (a loop must not make these)

| # | Question | Options | Recommendation |
|---|---|---|---|
| **D1** | Who is the feedback answer for? | the teacher, as a class aggregate · research data in BigQuery | The teacher first. Research capture stays 1.1.78 M4 and JB's consent decision. B4 waits on this |
| **D2** | Fixed wording on a card, or the tutor asks in its own words? | fixed card · tutor's words | Fixed card. Answers are only comparable across groups if every group read the same question. B2 is written for this option |
| **D3** | Is "completed X" a checklist step? | a step · the whole activity | A step. The whole activity is 1.1.78's `session_end` placement, already designed |
| **D4** | Does a checkpoint that was not passed hold the group on that step? | no · yes | No. It is recorded as *på vej* and the group carries on; holding is view C in 1.1.183 M3 |

Part A is written for D3 = a step and D4 = no. If M decides otherwise, stop and
update this doc before building.

## Part A: a finished step checks its concept

### The link (A1)

`ChecklistItem.concept_id: str | None` (alias `conceptId`), the id of a node in
the same activity's concept map.

- Validate on the activity model: a `concept_id` that names no node is refused.
- An activity with no map, or a step with no link, behaves exactly as today.
- The checklist editor shows a small *Concept* select on each step, only when
  the activity has a map.
- The authoring co-pilot can set it (`add_element` for the checklist, both
  sides, per `workbench-element-builder` step 5b).
- ⚠️ Full-overwrite save: add the field to `useActivityBuilder.elementPayload()`
  and its key-set test, and carry it through every activity store and adapter
  (`_activity_to_config`). The headline test saves through the builder route and
  reads the field back from the student's `/active`, against one store.

### The *due* line (A2), no new turn

When a linked step is done and its node is not `demonstrated`, and the node has
check questions or a `doneWhen`, `checkpoint_state_summary` adds one line:
*step "…" is done; concept "…" has not been checked; run the checkpoint on
`<node_id>` before moving on*. Bounded by the existing `CHECKPOINT_SUMMARY_CAP`.

- This rides the group's next message, so it works for every approach today,
  including teacher-built activities whose skill opts out of proactive turns.
- At most one due line per turn: the earliest finished step.
- A node checked once in this session and recorded *partial* is not due again
  until another linked step finishes.
- Group students only, like the rest of the block.

### The proactive version (A3), after 1.1.162 M5

When a `checklist` trigger fires for a linked step, the guidance injected by
`adk/proactive_reactive.inject_reactive_guidance` names the node and says to
start its checkpoint. No new trigger, sentinel or gate: this is one more branch
in the guidance for a kind 1.1.162 already delivers. It counts against that
approach's `max_per_session`.

### Evidence and tests (A0, A4)

- **A0, read-only, for M or a session with prod read:** how many prod
  activities have both a checklist and a concept map; `run_checkpoint` calls
  per session over 30 days from `aipla_tool_call`. If no activity has both, do
  A1 and stop until one does.
- **A4:** unit tests for the validator and the due line (linked and done,
  linked and already demonstrated, unlinked, no map); one eval case in
  `backend/tests/eval/` where a group ticks a linked step and the tutor's next
  turn calls `run_checkpoint` on that node.

## Part B: one feedback question in the chat

### What the student sees

After the group ticks a step the teacher chose, one card appears in the chat
thread under the tutor's name: the question, and either a 4-point named scale
or a short text box, with **Skip**. Answering or skipping collapses it to one
line. No modal, no new panel, nothing added to the header.

- At most **one** in-chat question per session by default (the 2026-06-29
  fatigue note in 1.1.78).
- Never shown while the composer holds a draft or the tutor is streaming; it
  waits for the next quiet moment (the 1.1.154 M1 check).
- Named radio buttons, no emoji. Three stored states: never shown, skipped,
  answered.
- **No default question ships.** The teacher writes it. A platform default
  waits for Aswin's question set, as in 1.1.78.

### The store (B1)

Build 1.1.78's `db/question_responses.py` and
`protocols/question_response_routes.py` as that doc specifies (group-keyed,
copied from `writing_progress`). 1.1.78's other placements then reuse it.

- ⚠️ Import `get_current_user` from `auth`, never `auth.firebase_auth`. Test
  with a real minted group token through the real dispatcher
  (`tests/api_tests/test_dual_auth_rejection.py` is the model).
- `make check-student-identity` after adding the model.

### The placement and the card (B2)

- `QuestionPlacement` gains `"in_chat"`; an in-chat set has `after_step:
  <checklist item id>` and at most **2** items of kind `rating` or `free_text`.
- `FeedbackQuestionCard` in `components/chat/`, rendered by the client when the
  step is ticked. No model call is needed to show it.
- The answer reaches the tutor as element state (a low rating is something a
  tutor should adapt to, per 1.1.78's *Who sees what*). Follow
  `workbench-element-builder`: state push and the trust card, then
  `make audit-trust-cards`.
- Copy in `frontend/messages/{da,en}/chat.json`; `make check-i18n`.

### Authoring (B3) and the teacher's view (B4)

- **B3:** in the activity editor, on a checklist step: *Ask a question after
  this step*, with the question text and the answer type. Full-overwrite save
  rules as in A1.
- **B4, after D1:** the class aggregate per question (distribution, free-text
  list), suppressed below 3 responding groups, as 1.1.78 specifies. Never per
  group for an ungraded answer.

## Milestones

| | What | Est. | Waits on |
|---|---|---|---|
| A0 | Prod evidence | ~0.25d | M or prod read |
| A1 | Step → concept link, editor, co-pilot | ~1d | — |
| A2 | The *due* line | ~0.5d | A1 |
| A3 | Proactive guidance on a ticked step | ~0.5d | 1.1.162 M5, 1.1.154 M1 |
| A4 | Tests and one eval case | ~0.25d | A2 |
| B1 | Response store and routes | ~0.75d | — |
| B2 | `in_chat` placement and the card | ~1d | B1, D2, 1.1.154 M1 |
| B3 | Authoring | ~0.5d | B2 |
| B4 | Teacher aggregate | ~0.5d | D1 |

## Acceptance criteria

- A step linked to an unchecked concept, once ticked, produces a
  `run_checkpoint` call on that node within the tutor's next two turns in the
  eval case.
- An activity with no links has a byte-identical prompt to today's.
- A group answers or skips an in-chat question; the answer is stored under the
  group, survives a reload, and the card does not come back.
- The card never appears over a draft.
- The student screen gains no permanent control.

## What this doc deliberately does not do

- It does not add a trigger. Ticked steps starting a turn is 1.1.162.
- It does not grade. Levels are 1.1.144.
- It does not send answers to BigQuery or decide consent. That is 1.1.78 M4.
- It does not build the workspace or session-end question placements.
- It does not simplify the student screen. That is 1.1.183 and roadmap Phase 3.

## How a loop should run this

A1 → A2 → A4 first; they depend on nothing. B1 can run alongside. Stop before
A3, B2 and B4 unless their *Waits on* column is satisfied, and say which
decision or milestone is missing.
