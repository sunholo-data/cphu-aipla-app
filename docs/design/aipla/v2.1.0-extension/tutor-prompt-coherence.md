# The tutor's prompt can be read whole, its contradictions are flagged, its dead parts are gone, and its replies are measured

**Status**: **PROPOSED 2026-12-08** — **1.1.171**. Nothing built. M0 is read-only queries for M
**Last Updated**: 2026-12-08
**Priority**: **P1**. Tutor behaviour is the product. Today nobody can read the whole prompt a student's tutor runs on, three sources disagree about the kind of task, a teacher-visible setting ("tone") does nothing, and replies are too long. Everything below M6 changes no prompt, so it is safe to build in any order of urgency
**Estimated**: **~7d in total; ~4.25d for the deterministic core (M0–M4)**. M0 queries ~0.25d (M) · M1 prompt inventory ~1.25d · M2 contradiction rules + CI ~1d · M3 dead code + guards ~1d · M4 reply metrics ~0.75d · M5 builder hint ~0.5d · M6 one length rule + before/after bench ~1d (+ model spend) · M7 model-judge tier ~1d · M8 comparison-view column ~0.25d. At 2.5 days a week the core is just under two weeks
**Scope**: Backend: a new `backend/prompt_audit/` package (composer, provenance recorder, rules, report), a new `backend/analytics/readability.py`, one `record_fragment` call per prompt builder in `backend/adk/` (records, never alters), `adk/callbacks/session.py` + `observability/chat_log.py` + `infrastructure/modules/chat-logs/views.tf` + `analytics/research_logs.py` (three reply-length fields), `config/models.py` + `config/models.yaml` (one purpose, M7), removals listed in [Dead code](#3-dead-code-in-the-tutor-path). Scripts: `scripts/check-prompt-path-callers.py`, two allowlist files, `Makefile` targets. Frontend: `lib/builderHints.ts`, `components/teacher/BuilderHints.tsx`, `components/teacher/TeachingGoalLint.tsx`, `components/teacher/InheritedTutor.tsx`, `messages/{da,en}/teacher-hints.json`, one researcher panel (M7)
**Dependencies**: [1.1.91 tutors handover](../v1.1.0-feedback/tutors-handover-2026-09-10.md) (**shipped**; the passthrough guarantee, rule 1) · [1.1.111 register-belongs-to-the-approach](../v1.1.0-feedback/register-belongs-to-the-approach.md) (**shipped**; retired the standalone style but left its code) · [1.1.141 activity-persona-precedence](../v1.1.0-feedback/activity-persona-precedence.md) (**shipped**; tutor notes and the lint) · [1.1.98 teaching-prompt-standardisation](../v1.1.0-feedback/teaching-prompt-standardisation.md) (**open**; its sections are what M1 makes visible first) · [1.1.168 tutor-role-explore-or-solve](tutor-role-explore-or-solve.md) (**proposed**; the task-kind contradiction) · [1.1.169 instruction-readability-hint](instruction-readability-hint.md) (**proposed**; the LIX function, twinned here) · [1.1.166 tutor-comparison-view](tutor-comparison-view.md) (**proposed**; where reply length is shown per arm) · [1.1.92 session-benchmark](../v1.1.0-feedback/session-benchmark-tutor-activity.md) and `scripts/bench-tutor-discrimination.py` (**shipped**; the before/after harness)
**Source**: M, 2026-12-08: *"we need to fix up tutor behaviour and stop dead code etc. We need a way to flag up contradictions etc."* And: *"outputs are too verbose, so asking the tutor to respond at a reading-score level is a good way to peg it?"*

## The problem in one paragraph

A student's tutor runs on one system prompt built from about twenty pieces:
the skill body, the activity's text, the teaching approach, house-style
blocks, per-turn workbench state and more. Each piece was added for a good
reason, by a different milestone, and tested on its own. Nobody tests them
together. So the prompt now tells the tutor *"you are not working a numbered
exercise"* and *"today's activity is not open-ended"* at once. It tells it to
*"match the student's language"* and *"change language only if the student
asks"*. A setting teachers can see ("Rigorous tone") reaches no prompt at all.
And the one rule about length sits on line 33 of 279. This doc makes the whole
prompt readable with its sources, flags contradictions mechanically, removes
what no longer runs, and measures every reply so "too verbose" becomes a
number.

## What is true today, checked in the code

### How the prompt is put together

`create_agent` builds the instruction in `backend/adk/agent.py:926-1191`. It
has two halves.

**Built once per request (a string).** From the inside out:

| Order | Piece | Where |
|---|---|---|
| 1 | Skill body (`SKILL.md`, seeded to Firestore) | `agent.py:1018` |
| 2 | Curriculum grounding, sources honesty, document links | `agent.py:1019-1027` |
| 3 | Teacher's learning outcomes (ILOs) | `agent.py:1028`, `teacher_focus.py:410` |
| 4 | Tutor notes, **only when no approach is teaching** | `agent.py:1033`, `teaching_precedence.py:85-87` |
| 5 | Group progress, concept-map steering | `agent.py:1052`, `:1070` |
| 6 | House style: maths notation, praise, calculation hold | `agent.py:1082`, `:1088`, `:1093` |
| 7 | Identity, shared screens, classroom authority (students only) | `agent.py:1099-1109` |
| 8 | Image guidance (when photos are on) | `agent.py:1003`, `:1112` |
| 9 | The teaching approach, then the 1.1.141 precedence block | `agent.py:991`, `teaching_precedence.py:71-74` |
| 10 | Opening guidance (greet turn), reactive guidance (sim turn) | `agent.py:956`, `:955` |
| 11 | `{teacher_focus}` substituted **inside** the body: language directive, sim block, element manifest, solution prompt, concept map, teaching goal | `agent.py:954`, `teacher_focus.py:295-407`, `:479-500` |

**Composed per turn (providers).** Iframe context, the greet-only filter,
element fill-state, workbench affordances, group talk, A2UI surface context
(`agent.py:1139-1190`, chained by `compose_instruction_providers`,
`instruction_provider_chain.py:52-98`).

The codebase runs on "later instruction wins" (`agent.py:1011`,
`teacher_focus.py:424-427`). That is our convention, not the model's.

### Measured locally, 2026-12-08

I composed the real prompt offline in `LOCAL_MODE`, the way
`tests/api_tests/test_teaching_precedence_reaches_the_model.py:100-105` does:
real `create_agent`, real `concept-dialogue` body, a Bohr-like activity whose
goal and tutor notes both say "explore, don't calculate", in two classes. No
deployed environment was touched.

| Class | Characters | Lines | Tutor notes in prompt | Approach in prompt |
|---|---|---|---|---|
| Tutor Henrik, Authentic Dialogue assigned (as on prod) | 18,407 | 279 | **no** | yes |
| No tutor | 13,211 | 236 | yes | no |

The length rule (*"Maximum 3 sentences…"*, `concept-dialogue/SKILL.md:137`) is
**line 33 of 279**, the weakest position on our own convention. The approach
and the precedence block are the last ~55 lines.

### The four findings from today's docs, verified

1. **`interaction_style` reaches no prompt.** `inject_interaction_style_preamble`
   (`backend/adk/interaction_style.py:58`) has no production caller; its only
   mention in `agent.py` is the comment at `:1012`. `_activity_to_config` still
   writes `socratic` (`teacher_focus.py:146`). `chat_turns.interaction_style`
   records the approach's register (`tutor_resolution.py:236-249`). **Confirmed.**
2. **Three sources disagree about the kind of task.** The skill body says
   *"you are NOT working a numbered exercise"* (`concept-dialogue/SKILL.md:106-107`).
   The greet block says *"Today's activity is not open-ended"*
   (`proactive_greet.py:76`). The activity's own goal says the rest.
   **Confirmed.**
3. **The lint moves "explore, don't calculate" into notes the tutor never
   sees.** The 1.1.141 lint flags `answer_policy` lines
   (`analytics/teaching_goal_lint.py:45`, `:123`) and offers to move them to
   tutor notes. Notes are withheld whenever an approach teaches
   (`teaching_precedence.py:85-87`). **Confirmed, and now observed in a composed
   prompt** (table above). The builder does say *"Used only when the class's
   tutor has no set approach"* (`messages/en/teacher-activities.json:285`,
   rendered at `TeachingGoalLint.tsx:169`), but always, in small grey text,
   whether or not this class has an approach.
4. **Henrik in git vs prod.** `frameworkId: null`, `interactionStyle: rigorous`
   (`backend/tutors/henrik.yaml:24-25`). The Authentic Dialogue pairing is a
   Firestore assignment (`db/tutors.py:86-126`, `db/tutor_assignments.py`).
   **Confirmed in git; prod not queried** (M0 Q1).

### Found while checking

5. **A test proves the tone reaches the student; it does not.**
   `test_class_tutor_reaches_the_student.py:139-160` asserts *"the prompt must
   carry the tutor's tone"* by calling `inject_interaction_style_preamble`
   directly. That function left the chain on 2026-09-11 (1.1.111); the test was
   written for 1.1.112 on 2026-09-14. It is the "a test on the function proves
   the function" footgun, on the prompt side. CLAUDE.md's footgun table cites
   this file as the per-axis end-to-end net.
6. **Teachers are shown a tone that does nothing.** The activity page and the
   wizard's review step show *"{style} tone"* under the tutor name
   (`components/teacher/InheritedTutor.tsx:154`; copy
   `messages/en/teacher-classes.json:70`). For Henrik it reads "Rigorous tone".
   1.1.111 says the tutor card stopped naming a tone; this one survived.
7. **`GET /api/personas` still serves the style texts as "exactly what the
   tutor is told"** (`protocols/personas_routes.py:58-66`,
   `interaction_style.py:151`). No `.tsx` file reads `interactionStyles`
   (checked by grep); the claim has been false since 1.1.111.
8. **The language rule was fixed in one place of four.** 1.1.63 removed *"Match
   the student's language"* from the solution prompt because it contradicts the
   language directive (`teacher_focus.py:253-259`). It survives in
   `concept-dialogue/SKILL.md:128-130`, `problem-set-hints/SKILL.md:223` and
   `skills/preambles/image_input.md:16`. The directive itself says *"Change
   language only if the student asks you to"* (`teacher_focus.py:274-282`).
9. **Only one tutor skill gets the activity at all.** Only `concept-dialogue`
   has a `{teacher_focus}` placeholder (`SKILL.md:217`; grep of all templates).
   `led-planck-tutor`, `kinebot-kinematics-tutor` and `problem-set-hints` get no
   goal, no manifest and **no language directive**, although
   `teaching_precedence.py:20-22` says the directive "decides" language.
10. **The researcher preview is not the lesson prompt, in two ways it does not
    say.** `analytics/tutor_preview.py:114-160` joins the skill body and the
    approach and adds house style. It never substitutes `{teacher_focus}`, so
    the literal placeholder reaches the model, and it has no precedence block.
    *Read from code; M1 prints it.* `notIncluded` names the missing activity
    pieces but not these two. BENCH-1's standard scenarios run on this
    composition (`scripts/bench-tutor-discrimination.py:22-28`).
11. **Length rules disagree.** The body says *"Maximum 3 sentences … Every
    response must end with a question"* (`concept-dialogue/SKILL.md:137`). The
    solution prompt says *"3-5 sentences"* (`teacher_focus.py:260`). The
    explain policy says *"two or three plain sentences, one everyday example …
    Then ask one short question"* (`frameworks/instruction.py:92-102`), which
    is four or five. A `concise` register says *"Do not end with a follow-up
    question"* (`skills/preambles/interaction_style/concise.md:7`).
12. **The greet turn is told two things.** The body: on a greeting, *"ask what
    concept the student would like to explore"* (`concept-dialogue/SKILL.md:141-144`).
    The opening block: *"Do NOT ask the student to choose a topic or what they
    would like to explore"* (`proactive_greet.py:87`).
13. **The register clash check exists twice already.**
    `RegisterPicker.tsx:43-44` and `critique_approach`
    (`adk/tutor_authoring_tools.py:302-311`) each implement *"concise/warm vs
    ask-moves"*. A third copy in this doc would be one too many; M2 makes the
    backend one the only one.
14. **The approach is resolved twice per request.** `agent.py:753` resolves the
    teaching context with the config; `inject_framework_preamble` resolves it
    again without (`tutor_framework.py:54`, `:69`). Notes are gated on the first
    (`agent.py:1033`), the approach text on the second. *Inferred:* when a
    framework id resolves but renders empty (an emptied custom approach,
    `instruction.py:146-149`), the tutor gets neither notes nor approach.

## Design

### 1. A prompt inventory (M1)

**One command composes the real prompt for a matrix of cases and says where
every character came from.**

```
make tutor-prompt-audit                    # git YAML only, LOCAL_MODE, no network
make tutor-prompt-audit ENV=prod           # M only: also reads Firestore overrides + assignments, read-only
```

**How it composes.** The same way the precedence test does: seed `LOCAL_MODE`
Firestore with a class, a group, an activity and a tutor assignment, call the
real `create_agent`, await `agent.instruction(ctx)`. Resolution runs for real;
nothing is patched. For per-turn providers the context carries a greet turn
(`[session_start]`), a normal turn, or a sim turn (`[event_reactive:run]`), and
an empty or a filled session state.

**The matrix.**

| Axis | Values | Why |
|---|---|---|
| Skill | the four `isTutor` skills | finding 9 |
| Approach | none + the seven + the three variants (`frameworks/loader.py:48-50`) | the main variable |
| Activity shape | none · goal only · sim + table + checklist · solution element · concept map · goal + tutor notes · opening by the teacher | each switches different blocks on |
| Language | `da`, `en` (and an explicit student choice on one cell) | finding 8 |
| Turn | greet · normal · sim reaction | findings 2, 12 |
| Surface | student lesson · teacher "Try as student" · researcher preview | finding 10 |

Persona is **not** an axis. A test asserts that swapping the base tutor changes
only the identity block (`agent.py:1099`) when no approach differs. That is
the passthrough property stated as a check, not 12× the matrix.

About 1,850 compositions. Each is string work on in-memory data. *Estimate:*
under a minute; M1 measures it and trims the CI subset if not.

**Provenance, without changing a byte.** Each builder in the chain calls
`record_fragment(source_id, text)` on the text it adds. `record_fragment` writes
to a `ContextVar` recorder and returns nothing. When no recorder is set (every
real turn) it does nothing. The prompt is untouched; the recorder only
remembers what each builder returned and in what order. The audit then locates
each recorded piece in the final string, in order.

| Kind of source | Tag in the report |
|---|---|
| Skill body | `skills/templates/<skill>/SKILL.md:<line>` (paragraph matched back to the file) |
| Code constant / preamble file | `backend/adk/proactive_greet.py:76`, `skills/preambles/praise.md` |
| Approach | `frameworks/<id>.yaml` + construct, or `Firestore framework_overrides/<id>` when an override is live |
| Teacher text | `Firestore activities/<id>.teachingGoal`, `.tutorNotes`, `.studentOpening` … |
| Per-turn state | `session state mcp_app_context.<server>`, `table store` |

Two rules keep it honest:

- **Unattributed characters must be zero.** Text no recorder claimed fails the
  audit. A new block added without a `record_fragment` call cannot hide.
- **The chain is read, not listed.** A check parses `agent.py` and fails if a
  function called in the `instruction=` expression is not a known recorder
  source. Same idea as `check-client-api-mounted.sh`: discover, do not trust a
  list.

The byte-identity test composes the full matrix twice, recorder on and off,
and asserts equality. That is the passthrough guarantee (handover rule 1) for
this change.

*Why not patch the builders from outside?* The bench does that
(`bench-tutor-discrimination.py:636-643`), under a lock. It is fine in a CLI
and dangerous in the server: `mock.patch` on a module global would put markers
into a real student's prompt on a concurrent turn. M7 needs a live
composition on a researcher page, so the recorder is the one mechanism for
both (Open decision 1).

**Output.** `research/tutor-prompt-audit/<UTC>/` (gitignored, like the bench):
`report.md`, one `prompts/<cell>.txt` per cell, `fragments.jsonl`. The report
leads with: prompt size per cell; size per source across the matrix; findings
from the rules (§2); inert fields (§3); orphan files (§3). A small
`backend/tests/fixtures/prompt_audit/hashes.json` (one hash and one
size-per-source line per cell) **is** committed, so a pull request that changes
any prompt shows *which cells and which source* in its diff (Open decision 2).

### 2. A contradiction flagger

Two tiers. The deterministic tier gates CI. The model tier advises
researchers.

#### Deterministic tier (M2)

Rules live in `backend/prompt_audit/rules.py`, one function each, in the shape
of `backend/sim_gates`: a good fixture passes every rule, and **one broken
fixture per rule fails exactly that rule** (`tests/unit/test_prompt_audit_rules.py`,
as `test_sim_gates.py:178-185`). A rule with no fixture that trips it may be a
regex that matches nothing, which is how `audit_artefact.sh` gate 1 checked
nothing for its whole life (CLAUDE.md, "A checker answers when it could not
read its subject").

Two kinds of rule:

- **Fact rules** read the inputs (activity fields, resolved teaching, skill
  flags). No composition. Cheap enough for the builder.
- **Text rules** read the attributed fragments of a composed prompt.

| Id | Kind | Fires when | Fragments, with sources | Teacher can fix? |
|---|---|---|---|---|
| `notes-withheld` | fact | tutor notes non-empty and an approach resolves | `activities/<id>.tutorNotes` vs `teaching_precedence.py:85-87` | **yes** |
| `notes-and-approach-both-missing` | fact | a framework id resolves, its text renders empty | `tutor_framework.py:76-82` vs `teaching_precedence.py:86` | no (finding 14) |
| `task-kind` | text | "not a numbered exercise" and "not open-ended" in one prompt; or either beside a solution element | `concept-dialogue/SKILL.md:106-107`, `proactive_greet.py:76`, `teacher_focus.py:239-260` | after 1.1.168, yes |
| `language-follow-vs-fixed` | text | "match the student's language" beside the language directive | `SKILL.md:128-130`, `image_input.md:16`, `problem-set-hints/SKILL.md:223` vs `teacher_focus.py:274-292` | no |
| `length-bounds` | text | numeric sentence bounds that cannot both hold (max 3 vs min 3–5; "two or three + example + question") | `SKILL.md:137`, `teacher_focus.py:260`, `instruction.py:92-102` | no |
| `question-ending` | text | "must end with a question" beside "do not end with a follow-up question" | `SKILL.md:137` vs `concise.md:7` | no |
| `greet-topic` | text | greet turn: "ask what concept … explore" beside "do NOT ask … what they would like to explore" | `SKILL.md:141-144`, `:219-221` vs `proactive_greet.py:87` | no |
| `register-vs-moves` | fact | register `concise`/`warm` on an ask-heavy approach | approach YAML/override vs `concise.md`/`warm.md` | no (researcher) |
| `unsubstituted-placeholder` | text | `{teacher_focus}` or any `{snake_case}` left in a final prompt | the preview surface, `tutor_preview.py:131` | no |
| `decimal-comma-english` | text | an English activity beside "Danish decimals use a comma" | `math_notation.md:12`, `image_input.md:11` vs `activities/<id>.language` | no (warning only) |

`register-vs-moves` absorbs `critique_approach`'s check, which then calls it;
`RegisterPicker` reads the result from the existing structure-preview route
(`protocols/frameworks_routes.py:334`) instead of its own copy (finding 13).

**CI.** `make check-prompt-coherence` runs the CI subset of the matrix and all
rules in the `local-mode-safety` job. Existing findings go in
`scripts/prompt-coherence-baseline.txt`, one per line, **with a reason and an
owner**, as `client-api-unmounted-allowlist.txt` does. CI fails on a **new**
finding. M6 shrinks the baseline. A baseline line whose finding no longer
fires also fails, so the file cannot rot.

#### Model-judge tier (M7)

For what no rule anticipates. Example from the composed prompt above:
Authentic Dialogue says *avoid "Replying with 'Good', 'Fine', 'Correct'"*, and
the praise block says *"Say plainly that it is right"* when a student asks
(`skills/preambles/praise.md:22-23`). Another: the same approach avoids
"questions whose answer is fixed in the material", and a concept map tells the
tutor to ask check questions (`teacher_focus.py:375-379`).

- One call per cell: `llm.generate(purpose="prompt_coherence", json=True,
  schema=…)` (`backend/llm/generate.py:106`). A new key in `config.models.PURPOSES`
  (`config/models.py:24`) and in `models.yaml` `purposes` (`:193`). No direct
  client; `make check-model-calls` enforces it.
- Input: the **attributed fragments with their ids**, not one blob. Output:
  `{a_id, b_id, quote_a, quote_b, why, severity}`.
- **Abstain over fabricate**, as the goal lint does
  (`teaching_goal_lint.py:175-188`): a quote that is not a verbatim substring
  of the fragment it names is dropped.
- Cached by (composed-prompt hash, prompt version, model). Never per turn,
  never in CI, never in the builder.
- **Promotion path.** A researcher marks a finding *real* or *not a conflict*.
  Real ones become a deterministic rule with its broken fixture, or a fix.
  *Not a conflict* is stored with a reason and the quote pair's hash, so the
  judge's repeat is hidden.

#### Where it runs

| Place | Tier | Who sees it |
|---|---|---|
| CI (`local-mode-safety`) | deterministic, CI subset | developers |
| `make tutor-prompt-audit` | deterministic (+ `JUDGE=1`, dry-run cost first, needs M's go) | M, AD |
| Researcher approach editor (`app/teacher/research/frameworks/page.tsx`) | deterministic on the edited draft; judge on request | researchers |
| Activity builder, "Worth checking" box (1.1.151, `BuilderHints.tsx`) | **fact rules a teacher can fix only** | teachers |

The builder shows only what the teacher can act on. Most contradictions above
are the platform's. Showing a teacher *"the skill body contradicts the greet
block"* would be noise they cannot fix.

### 3. Dead code in the tutor path

#### Inventory

Found with a call-site scan of `backend/adk/`, `backend/skills/`,
`backend/frameworks/` (non-test references only, comments and strings
excluded) and `vulture 2.16` at 60% confidence. ⚠️ **vulture missed the first
case**: it counts a name in `__all__` as a use, and
`inject_interaction_style_preamble` is exported (`interaction_style.py:176`).
That is why the guard below is ours, not vulture.

| # | Item | Where | Production callers | Decision |
|---|---|---|---|---|
| 1 | `inject_interaction_style_preamble`, `_append_preamble` | `adk/interaction_style.py:58-148` | none (13 test references) | **remove**, with `test_interaction_style.py` and the tone tests at `test_class_tutor_reaches_the_student.py:139-160` |
| 2 | `list_interaction_styles` + `interactionStyles` in `GET /api/personas` | `interaction_style.py:151`, `personas_routes.py:22`, `:66`; `lib/teacherApi.ts:1032-1060` | served, never rendered | **remove** from the payload and the client type |
| 3 | "{style} tone" under the tutor name | `InheritedTutor.tsx:154`, `teacher-classes.json:70` (+ da) | rendered on the activity page and wizard review | **re-wire**: show the approach's register when it has one, else nothing (Open decision 4) |
| 4 | `TeachingResolution.interaction_style`; `resolve_teaching(class_style=)` | `tutor_resolution.py:40`, `:54`, `:85` | field read by no production code; `class_style` never passed (`:169-173`) | **remove** |
| 5 | `interactionStyle=… or "socratic"` | `teacher_focus.py:146` | writes a value nothing reads | **remove** the line |
| 6 | `interaction_style` on `Activity`, `ActivityConfig`, `Tutor`, `Persona` and the routes that accept it | `db/models/*.py`, `activity_routes.py:106`, `tutors_routes.py:181`, `:196`, `activity_config_routes.py:98`, `personas_routes.py:99` | stored, never applied | **stage it.** `Tutor` and `Persona` are `extra="forbid"` (`tutor.py:73`, `persona.py:64`), so deleting the field breaks reading every stored tutor. M3 stops writing and showing it and marks it deprecated; a later migration drops it. The `chat_turns.interaction_style` column keeps its name (1.1.111) |
| 7 | `skills/preambles/interaction_style/socratic.md` | read only by item 2 | `FrameworkRegister` excludes `socratic` (`teaching_framework.py:69`), so it is never injected | **re-wire in M6** as the one length rule (§4); its own comment promised this de-dup (`interaction_style.py:12-14`) |
| 8 | `adk/authoring_framework.py` (whole module: `score_draft`, `default_framework_prompt`, `rubric_ids`, `FRAMEWORK_IS_PLACEHOLDER`) | `:31`, `:116-147` | no production importer | **ask M** (Open decision 5): the 1.1.50 placeholder rubric; gates nothing |
| 9 | `_is_proactive_sentinel` | `adk/callbacks/session.py:44` | none, no tests | **remove**. 1.1.166's sentinel fix belongs in `research_logs.py`, not here |
| 10 | `_after_agent` | `adk/callbacks/__init__.py:82` | "retained for import compatibility"; tests only | **remove** |
| 11 | `describe_element_state` | `adk/element_state.py:616` | tests only; production uses `read_element_fills` + `render_element_state` (`:856-863`) | **allowlist** as a test helper, and fix the stale docstring at `:98` |
| 12 | `ready_frameworks` | `frameworks/loader.py:54` | tests only | **remove** |
| 13 | `_fit_lines`, `_fit` (copies of `prompt_budget.fit_lines`) | `teacher_focus.py:92`, `element_manifest.py:273` | used, but duplicates; `prompt_budget.py:9-13` promised to fold them in after the pilot | **fold in**; the M1 hashes prove the prompt is unchanged |
| 14 | Docstrings naming the dead function as "the convention" | `agent.py:1012`, `teacher_focus.py:425`, `multimodal.py:12`, `math_notation.py:25`, `tutor_framework.py:14-21` | — | **rewrite** to name the approach preamble |
| 15 | Approach resolved twice per request | `tutor_framework.py:54`, `agent.py:753` | used | **re-wire**: pass `_teaching_ctx.framework_id` to the injector, so notes and approach are gated on one fact (finding 14) |

Items 1–5 and 7–14 change no prompt. Item 15 changes none either, except in
the edge case of finding 14. The M1 hashes are the evidence.

#### Guards so it cannot come back

1. **`scripts/check-prompt-path-callers.py`** (`make check-prompt-callers`, CI
   `local-mode-safety`). For every top-level function and class in
   `backend/adk/`, `backend/skills/`, `backend/frameworks/`, count references
   in non-test backend code, excluding its own definition, comments, strings
   and `__all__`. Zero fails, unless listed in
   `scripts/prompt-path-unused-allowlist.txt` with a reason. Route handlers
   registered by decorator count as used. **A test is not a call site**, as in
   `check-client-api-mounted.sh`. A fixture test plants a test-only function
   and asserts the check fails (`scripts/tests/`, as `make check-student-identity`
   does).
2. **Every prompt file is read.** The same script fails on a file under
   `backend/skills/preambles/` that no production code opens. `socratic.md`
   trips it until M6.
3. **Field sensitivity**, in the M1 audit. A registry lists every field a
   teacher or researcher can set that is claimed to shape the tutor (activity
   goal, notes, language, approach, register, explain policy, task kind once
   1.1.168 lands …). For each, the audit flips the value on one cell and
   asserts the composed prompt **changes**. A field that changes nothing fails,
   unless registered as non-prompt with a reason (voice, avatar). This catches
   the `interaction_style` class directly: it would have failed on 2026-09-11.

### 4. Verbosity

#### What is already there

The length rule exists: *"Maximum 3 sentences … Every response must end with a
question"*, verbatim or nearly in all four tutor bodies
(`concept-dialogue/SKILL.md:137`, `led-planck-tutor/SKILL.md:148`,
`kinebot-kinematics-tutor/SKILL.md:137`, `problem-set-hints/SKILL.md:267`). It
sits early, and three later blocks allow longer replies (finding 11). **So the
first question is not "what target?" but "is the existing one followed, and
what overrides it?"** Measure first.

#### Measure every reply (M4)

`backend/analytics/readability.py`, pure functions, no model:

- `reply_metrics(text, language)` → words, sentences, longest sentence (words),
  long words (> 6 letters), questions (`?` count), ends with a question, list
  items, display equations.
- Text handling follows 1.1.169 exactly: strip Markdown, drop inline LaTeX,
  numbers are not words, `9.82` and `f.eks.` do not end a sentence. One
  addition: a display equation (`$$…$$`) counts as one sentence of zero words,
  because the house style tells the tutor so (`math_notation.md:29-33`).
- `lix(text)` is the same function as 1.1.169's, and returns `None` under 40
  words. **Most single replies are under 40 words** (three sentences is
  roughly 30–50), so per-turn LIX is mostly empty and noisy. LIX is computed
  on a **pool**: all tutor replies in a session, or in an arm.
- **One implementation per language, one set of test vectors.** 1.1.169 builds
  the TypeScript `lix()` for the builder; this is its Python twin. Both test
  suites read one vectors file (hand-computed cases, Danish letters as
  escapes). Whichever ships first writes it.

**Logged per turn.** On tutor rows, three integers: `reply_words`,
`reply_sentences`, `reply_questions`, computed where the row is emitted
(`adk/callbacks/session.py:350` → `observability/chat_log.py:120`). One
`JSON_VALUE` line each in `views.tf` and the projection in
`analytics/research_logs.py`; the lockstep test fails until both match. Needs
`make tf-apply` on test and prod.

⚠️ **Unlike the teaching stamp, these may be backfilled.** TUTOR-5 refuses to
backfill because a re-derived *label* can be wrong. These are a deterministic
function of `content`, which is already logged, so recomputing them is exact.
The comparison view (1.1.166, "rollup in Python") can compute them on read for
every historical row; the stamp is a convenience for SQL and exports (Open
decision 6).

#### Show it per approach (M8)

1.1.166's metrics table already plans *"Tutor words per turn"*, split on
spaces. M8 replaces that with `reply_metrics` and adds: sentences per reply,
share of replies over the target, questions per reply, pooled LIX. Same
median / IQR / *n* cells, same caveats. ~0.25d once 1.1.166 M1 exists.

#### Targets, and which levers work

**Is "answer at LIX 35" a good peg? As a measure, yes. As an instruction, it
is weak.** A model cannot compute LIX while writing. At best it reads "LIX 35"
as "plain language", which is the same as saying "plain language". And LIX
rewards short sentences and short words, not short replies: a 12-sentence
answer of short sentences scores well. So:

| Lever | Strength | Notes |
|---|---|---|
| Remove the rules that license long replies (finding 11) | **strong**, free | Today the model is told 3, then 3–5, then "two or three + example + question" |
| **One** length rule in the strong position (a house-style block at the tail, beside notation and praise), instead of four copies near the top | **strong** | `socratic.md` re-wired (item 7). One place to tune |
| A word budget as a number ("at most 60 words") plus "one question per reply" | good | Models overshoot word counts a little; sentence and question counts they follow better. *From experience, not measured here*; M6 measures it |
| One or two short example replies in that block | **strongest for style**, costs ~400 chars per turn | Show, don't describe. Language-neutral examples or one per language |
| Model tier | real but indirect | `model` is on every row; M4 splits by it |
| `max_output_tokens` | a runaway ceiling only | Truncation mid-sentence is worse than a long reply |
| "Write at LIX N" | weak | Keep LIX as the dashboard band, not the instruction |
| Measure-and-regenerate after the reply | strong, but adds latency to every over-long turn | Out of scope here |

**Proposed starting targets — revised 2026-12-10 (M, from Favrskov Gymnasium feedback):**
Instead of one fixed house-style length, make reply length and language
simplicity a **configurable reading-level preset on the Class** (inherited by
its activities, with an optional per-activity override), and make **`simple`
(shorter and simpler than today) the default**:

- **`simple` (default):** at most **2–3 short sentences (~45–50 words), 1 question**; plain everyday phrasing before technical terms; no multi-paragraph replies unless the student explicitly asks for an explanation (up to ~80 words).
- **`standard`:** at most **3 sentences (~60–75 words), 1 question**; normal stx physics register; explain policy up to ~100 words.
- **`advanced`:** fuller physics terminology and short derivations when needed (up to ~100–120 words), still **1 question**.

Pooled Danish LIX remains the **measurement band** on the dashboard (not an
instruction to the model), calibrated after M0's baseline query.

**Why on the Class (not per approach)?** Reading level and reply brevity are
properties of the students in front of the teacher (e.g. 1.g Physics C vs 3.g
Physics A), not of the pedagogical approach. Every approach still runs the same
one tail block, parameterised by the resolved class/activity reading level. An
approach may later carry an override (beside `explainPolicy`), only if a
researcher asks for it.

#### Verify (M6)

- **Before/after on the bench.** `make bench-tutors`, same scenarios, same
  tutor model, at the commit before and after M6. Add `reply_metrics` to
  `build_report`, so `--report-only` gives the numbers at zero model calls for
  any run directory that exists. Use the **workbench scenarios**
  (`research/workbench-referral/scenarios.yaml`), which compose through the
  real `create_agent` (`bench-tutor-discrimination.py:589-643`); the standard
  scenarios run on the preview composition (finding 10).
- **Pass:** median words per reply down; share over the target down; share
  ending in a question not down; **the discrimination margin not worse**.
  Shorter replies must not make the seven approaches sound the same.
- **In class:** `reply_words` by `app_version`, two weeks before and after.

⚠️ **M6 is the only milestone that changes the prompt**, for every class, on
purpose. The passthrough guarantee is about the tutor layer being opt-in, and
house style has changed every prompt before (notation 2026-08-21, praise
BENCH-2). It still ships as one announced change, with the bench numbers in
the commit, the M1 hashes updated deliberately, and the coherence baseline
shrunk in the same commit.

## Milestones

| M | What | Est | Changes a prompt? | Gate |
|---|---|---|---|---|
| M0 | Read-only queries (M) | ~0.25d | no | none |
| M1 | Prompt inventory: recorder, matrix, report, hashes, field sensitivity | ~1.25d | **no** (byte-identity test) | none |
| M2 | Deterministic rules, broken fixtures, CI + baseline; `critique_approach` and `RegisterPicker` use them | ~1d | no | M1 |
| M3 | Dead code (items 1–15), `check-prompt-callers`, prompt-file check | ~1d | no (hashes) | M1 |
| M4 | `readability.py`, three per-turn fields, views, research projection | ~0.75d | no | `tf-apply` on test + prod |
| M5 | Builder hint: `notes-withheld` (and `task-kind` once 1.1.168 ships); lint copy when an approach is set | ~0.5d | no | M2 |
| M6 | One length rule at the tail; remove the four body copies and the licensing rules; before/after bench | ~1d + bench spend | **yes, deliberately** | M4, JB on targets, M's go for spend |
| M7 | Judge tier + researcher panel | ~1d | no | M1, M's go for spend |
| M8 | Reply metrics in the comparison view | ~0.25d | no | 1.1.166 M1 |

Cheap, deterministic, no-behaviour-change work first. The only behaviour
change (M6) comes after the measurement that justifies it.

### M5 in detail

One new `BuilderHint` kind in `lib/builderHints.ts`, rendered in the "Worth
checking" box (`BuilderHints.tsx`):

> en: *Your notes for the tutor are not used: this class's tutor follows the approach "{approach}". Put anything students must do in the description, or pick a tutor without an approach.*
> da: *Dine noter til tutoren bliver ikke brugt: klassens tutor følger tilgangen "{approach}". Skriv det, eleverne skal gøre, i beskrivelsen, eller vælg en tutor uden en tilgang.*

The builder already resolves the class tutor's approach for the summary
(`InheritedTutor.tsx:120`), so this is a pure check like the other 1.1.151
hints. No route, no model call.

In `TeachingGoalLint.tsx`, when an approach is set, the *"move to notes"*
action says the lines will not reach the tutor, and the static
`notesHelp` line only appears when it is true.

The `task-kind` fact rule (explore marked, solution element present) joins the
box when 1.1.168 M1 adds the field.

## M0 — read-only queries for M to run (~0.25d)

No code. I did not run these.

1. **What does prod assign, and with which register?** `make deploy-status`
   prints the `assign` line. Then, as a researcher, the approach list
   (`GET /api/research/frameworks`, `protocols/frameworks_routes.py:156`) on
   prod: which approaches carry a
   `register` or an `explainPolicy` override? Those decide which rules fire on
   prod today.
2. **How long are replies now?** Prod, last 30 days, tutor rows, the same
   exclusions as `research_logs.py:65`:

   ```sql
   SELECT IFNULL(framework_id, '(none)') AS approach, model,
          COUNT(*) AS tutor_turns,
          APPROX_QUANTILES(ARRAY_LENGTH(REGEXP_EXTRACT_ALL(content, r'\S+')), 4) AS words_quartiles,
          ROUND(AVG(ARRAY_LENGTH(REGEXP_EXTRACT_ALL(content, r'[.!?]+(?:\s+|$)'))), 1) AS avg_sentence_ends,
          ROUND(COUNTIF(ARRAY_LENGTH(REGEXP_EXTRACT_ALL(content, r'\S+')) > 60) / COUNT(*), 2) AS share_over_60_words,
          ROUND(COUNTIF(ARRAY_LENGTH(REGEXP_EXTRACT_ALL(content, r'\?')) > 1) / COUNT(*), 2) AS share_two_plus_questions
   FROM `aipla-prod-2026.chat_logs.chat_turns`
   WHERE role = 'tutor'
     AND ts >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 30 DAY)
     AND NOT STARTS_WITH(group_id, 'teacher:')
     AND NOT STARTS_WITH(group_id, 'preview:')
     AND NOT STARTS_WITH(group_id, 'preview-')
   GROUP BY 1, 2
   ORDER BY tutor_turns DESC;
   ```

   A rough baseline (spaces and full stops, not `reply_metrics`). It answers
   "is the 3-sentence rule followed?" before anyone writes a new one.
3. **Is the seeded skill body the git one?** For each tutor skill on prod,
   compare the Firestore instructions with `_parse_template` of the git file
   (the "seed after SKILL.md change" footgun). If they differ, the audit is
   describing a prompt prod does not run.
4. **Does a bench run directory exist** from BENCH-2 on the studio? If its
   commit is close to `dev`, `--report-only` with M4's metrics is a free
   baseline.

## Tests

- **Byte identity:** the full matrix composes identically with the recorder on
  and off. The existing precedence and passthrough tests stay green unchanged.
- **Completeness:** unattributed characters are zero on every cell; a builder
  added to the chain without `record_fragment` fails the chain check.
- **Rules:** the good fixture passes all; each broken fixture fails exactly its
  rule; a baseline line that no longer fires fails.
- **Field sensitivity:** a planted inert field fails; `interaction_style` would
  have failed before M3 (the fixture reproduces it).
- **Caller guard:** a planted test-only function and a planted unread preamble
  file each fail `check-prompt-callers`.
- **Readability:** the shared vectors pass in Python and TypeScript; a display
  equation is one sentence; LIX is `None` under 40 words.
- **Chat log:** `test_research_logs_sql.py` projection test with the three new
  fields.
- **Builder:** the notes hint shows with an approach and notes, not without
  either; `make check-i18n`, `npm run quality:check`.
- **Judge (M7):** a fabricated quote is dropped; the call goes through
  `llm.generate(purpose=…)` (`make check-model-calls`).

## Out of scope

- Rewriting the skill bodies beyond removing the contradicting lines. 1.1.98
  owns the sectioned prompt; M1's report is its input.
- Changing any approach's pedagogy. That is the researchers' (1.1.91).
- The task-kind field itself (1.1.168). This doc adds its rule.
- Regenerating over-long replies at runtime.
- Prompt hashes on chat rows (which prompt edition taught a turn). Useful, and
  cheap once M1 exists; a follow-up.

## Open decisions

| Question | Who decides | Options | Recommendation | What it blocks |
|---|---|---|---|---|
| 1. How provenance is captured | M | (a) `record_fragment` calls in each builder, a no-op unless a recorder is set; (b) audit-only patching from outside, as the bench does | (a). One mechanism for CLI, CI and the researcher page; patching module globals in the server could leak into a live student's prompt | M1, M7 |
| 2. Commit per-cell prompt hashes | M | (a) yes, a small JSON in `tests/fixtures`; (b) no, reports only | (a). Every prompt change then shows in review with its source, which is the point of the inventory | M1 |
| 3. Matrix scope in CI | M | (a) full matrix; (b) concept-dialogue full, other skills one cell each | Decide after M1 measures the run time; (a) if under a minute | M2 |
| 4. The "tone" line on the activity page | M + JB | (a) remove; (b) show the approach's register when set; (c) keep | (b). It is the honest version of what the line meant to say; (c) shows teachers a setting that does nothing | M3 |
| 5. `adk/authoring_framework.py` | M | (a) remove; (b) keep for 1.1.50 M2 | (a). It gates nothing and has no importer; git keeps it if 1.1.50 resumes | M3 |
| 6. Reply metrics: stamp per turn, compute on read, or both | M | (a) stamp three ints + compute on read; (b) compute on read only; (c) stamp only | (a). On read covers all history exactly; the stamp makes SQL and exports easy. Costs one `tf-apply` | M4 |
| 7. Length & reading-level targets | M (decided 2026-12-10) + JB to tune bands | 3 class presets: `simple` (default: 2–3 short sentences / ≤50w / 1q), `standard` (≤3s / ≤75w / 1q), `advanced` (≤120w / 1q); pooled LIX as dashboard band only | **Decided (M, 2026-12-10):** configurable reading level with `simple` (shorter/simpler than today) as default; JB tunes exact word/LIX bands after M0 Q2 | M6 |
| 8. Where the target lives | M (decided 2026-12-10) | (a) house style, one number; (b) per approach; (c) on the Class (inherited by activities, optional override) | **Decided (M, 2026-12-10):** (c) on the **Class** (same inheritance pattern as class tutor/language), with `simple` default | M6 |
| 9. Example replies in the length block | JB | (a) none; (b) one per language; (c) language-neutral | (b), short, reviewed by JB. Strongest lever, ~400 chars a turn | M6 |
| 10. Fix the language contradiction which way | JB | (a) the directive wins: delete "match the student's language" in three places; (b) follow the student's written language, drop "only if they ask" | (a). 1.1.63 already chose it once; the switch (DA \| EN) is the student's way to choose | M6 |
| 11. Spend on the before/after bench and the judge | M | per run, after `--dry-run` prints calls and cost | Yes for the bench (two runs); judge on a subset (4 skills × approaches × 2 shapes) | M6, M7 |
