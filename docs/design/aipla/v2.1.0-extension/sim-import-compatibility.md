# An imported sim comes in as compatible as it can be, and the teacher is told what was not

**Status**: **PROPOSED 2026-12-08 — direction decided, investigation open** — **1.1.172**
**Last Updated**: 2026-12-08
**Priority**: **P1** inside workstream D (the sims surface). Teachers are building sims in Claude outside AIPLA now. The first one ([bohr-spektrum](../../../../backend/tests/fixtures/sim_imports/bohr-spektrum/README.md)) passed every gate and still lost student text, sent clipped answers to the tutor, and arrived with worked solutions that had nowhere to go. More are coming, and each will hit the same gaps
**Estimated**: **~6d over ~2.5 weeks of M's time at 2.5 d/week** (M0 collect and classify ~0.75d · M1 the static analyser and the report ~1.25d · M2 the browser probe ~1d · M3 the model step ~0.5d · M4 proposed edits ~1.25d · M5 hand-off to the activity co-pilot ~0.75d · M6 back into the authoring prompt ~0.5d). **The smallest useful slice is M0 + M1 + M6, ~2.5d**: it tells the teacher what is wrong and stops the next sim arriving with the same problems, with no generated code
**Scope**: Backend: a new `sim_authoring/compat.py` (the analyser) beside `sim_authoring/verify.py`; `adk/sim_author.py` (`import_draft` runs it and stores the report); `db/sim_drafts.py` (the report and an `origin` on the version); `config/models.py` + `config/models.yaml` (a `sim_compat` purpose, M3 only); `adk/authoring_tools.py` (`describe_sim` returns the suggested elements, M5). Frontend: `app/teacher/sims/page.tsx` (the report after import), `frontend/messages/{da,en}/teacher-sims.json`. Sandbox: none. Docs: `.claude/skills/mcp-app-artefact/resources/authoring-prompt.md` (then `make sim-prompt`), `pre-ship-checklist.md`, `porting-external-apps.md`. **No new element kind, no new serving path, no change to the gates' pass/fail.**
**Dependencies**: [1.1.104 simulation-import-pipeline](../v1.1.0-feedback/simulation-import-pipeline.md) (**the import exists**; its 2026-12-08 addendum is the evidence this starts from, and its D1/D2 are open decisions this doc depends on) · [in-app-sim-authoring](in-app-sim-authoring.md) (**released**: the workshop, the import route, drafts and versions, publish) · [1.1.115 sim-verify-mcp](sim-verify-mcp.md) (the gate tiers A–D this sits beside) · [1.1.160 sim-state-survives-close](sim-state-survives-close.md) (**M1 released**; M2–M5 proposed. M4 below needs its M3, the bridge's `initialState()` returning AIPLA's saved state) · [1.1.155 sim-context-and-class-report](../v1.1.0-feedback/sim-context-and-class-report.md) (**released**; its 2026-12-07 card-moments fix `6b96c013` is in v0.1.119, on test and prod) · [1.1.38 activity-elements-palette](../v1.1.0-feedback/activity-elements-palette.md) and the [`workbench-element-builder`](../../../../.claude/skills/workbench-element-builder/SKILL.md) skill (the elements a sim's features could move to) · [1.1.78 question-set-element](../v1.1.0-feedback/question-set-element.md) (**designed, not built**: the only planned home for a quiz) · ADR-013 (the sandbox, no external fetches, the 200 KiB cap; in the [scoping snapshot](../_scoping-snapshot/architecture.qmd))
**Source**: M, 2026-12-08: *"ideally when we import sims we should make them as compatible as possible, not just import straight in. That includes recommendations to move into workbench elements what we can — but many sims seem to include a lot of features outside of the workbench as well. An active area for investigation."* Before that, [notes-2026-11-19.md](../../../notes-2026-11-19.md): teachers build sims *"in Claude, outside the platform"* with *"features such as a calculator and concept-map questions"*, and *"we will get the HTML"*.

## What happens to an imported sim today

A teacher uploads a file in the Sim workshop. The page calls
`importSimDraft(html, yaml)` (`frontend/src/lib/simDraftsApi.ts:111-127`), which
posts to `POST /api/sim-drafts/import` (`backend/protocols/sim_draft_routes.py:193-215`).
That route does three things:

1. **Unbundles the file** (`backend/sim_authoring/portable.py:149-185`). It takes
   out an embedded catalogue entry, puts inlined vendored libraries back as
   `/vendor/` tags, and turns an outdated or edited bridge back into the
   placeholder (`portable.py:175-184`). **So the bridge is already upgraded on
   import.** Publish stamps the current one (`backend/sim_authoring/publish.py:100`).
2. **Checks it** with `import_draft` (`backend/adk/sim_author.py:191-207`): the
   static gates and the browser check (`_verify_and_store`, `sim_author.py:144-184`).
   The result is a level from 0 to 3. Level 3 means *"it talks to the tutor"*:
   a labelled event, a verb that wakes it, every kind namespaced
   (`backend/sim_authoring/verify.py:10-13`).
3. **Stores version 1** of a new private draft (`backend/db/sim_drafts.py:43-90`).

Then the page opens the sim assistant with a fixed request: *"Check it before I
use it with students … Do not change anything yet"*
(`frontend/src/app/teacher/sims/page.tsx:187-197`,
`frontend/messages/en/teacher-sims.json:49`). That conversation is the only
place anything beyond pass/fail is said. For `bohr-spektrum` it cost $1.60 at
the full rate, and each model call ran 30 s to 5 min
([fixture README](../../../../backend/tests/fixtures/sim_imports/bohr-spektrum/README.md)).

**Level 3 says the sim talks to the tutor. It does not say what it tells the
tutor, what survives a close, or whether its questions belong somewhere else.**
That gap is this doc.

## Findings, from the code and the one outside-made fixture

All of these were checked by reading the code or by running it locally on
2026-12-08. Nothing here queried a deployed environment.

### F1. `bohr-spektrum` passes every gate, and breaks the one-simulation rule in four ways

Run locally: `sim_gates.run(page, tiers=("A","B","C"))` on the unbundled
fixture. All 22 gates pass. `A.size` reports 196.5 KB.

The authoring prompt's one-simulation rule says not to include task lists, a
formula box, quizzes, self-marking or hints
(`.claude/skills/mcp-app-artefact/resources/authoring-prompt.md:189-201`). The
fixture has all of them:

| Rule says no | `bohr-spektrum` has | Where |
|---|---|---|
| step-by-step procedures | a checklist per tab, one step open at a time | `portable.html:561`, `:725`, `:854`, `:972` |
| hints | a hint list per step | `portable.html:578`, `:742`, `:871` |
| a formula reference box | a data card with five formulas and constants | `portable.html:1052` |
| self-marking | numeric answers judged on screen (`judgeNm`, `judgeRel`, `judgeLam`) | `portable.html:2498`, `:2891`, `:2946`, `:3236` |

**No gate checks the one-simulation rule** (searched `backend/sim_gates/` and
`backend/sim_authoring/`). The rule lives only in the prompt and the skill.
That is right for a gate, because a teacher may design these in on purpose.
But it means nothing tells the teacher either.

These features are not mistakes. The checklist gates the sim's own reveals
(the wavelengths appear only after the group's value is right), which is the
lesson design. That is M's point: *"many sims seem to include a lot of features
outside of the workbench."* The pass has to sort them, not strip them.

### F2. The tutor gets answers clipped, and the card moments keep only the clip

The fixture sends each typed answer in the card `label`, clipped to 140
characters (`clip`, `portable.html:2270`; used at `:2406`, `:2431`, `:2873`, `:2908`, `:3229-3231`, `:3351`).
It sends no `detail`. A card moment keeps the label and the push's `detail`,
nothing else (`backend/adk/sim_moments.py:52-67`, the `detail` read at `:66`).
So after the sim's next push, the tutor's record of an answer longer than 140
characters is the first 137 characters. *(Inference from the code; not seen in
a log.)* The full text is still in the latest `state` while the sim keeps it
there. The four practice answers are cut to 300 characters even in `state`
(`portable.html:2213-2216`).

### F3. The full state can outgrow the push cap late in a lesson

A push over 4096 bytes is refused with 413 and the tutor sees nothing
(`backend/protocols/iframe_context_routes.py:90`, `:239-242`). The fixture puts
every sent answer into every push (`simState`, `portable.html:2169-2221`). Its
ten text areas allow 400 or 600 characters each (`portable.html:581` to
`:1021`), so the text alone can exceed 4096 bytes before any other key.
*(Inference: the ceiling is reachable; whether any group reached it is an M0
query.)*

### F4. No imported or built-in sim restores typed text from the host

`initialState()` appears in the fixture only inside the bridge
(`portable.html:1252-1254`, `:1421`). The same holds for all eleven built-in
sims (each has exactly the bridge's two occurrences). One built-in,
`sol-jord-maane`, keeps written answers in `sessionStorage`
(`infrastructure/mcp-sandbox/artefacts/sol-jord-maane/v1/index.html:2505-2506`).
1.1.160 M1 keeps a closed sim alive in the same tab. A new tab, another device
or the next lesson still starts empty until 1.1.160 M3 lands **and** the sim
reads `initialState()`.

### F5. The size budget: our bridge is 7% of the cap

Measured on the unbundled fixture (201,214 bytes against a 204,800-byte cap):

| Part | Bytes | Note |
|---|---|---|
| The stamped AIPLA bridge | ~15,000 | ours, identical in every sim |
| The `strings` object (Danish + English) | ~39,800 | includes the practice tab, hints and data card text |
| CSS | ~23,300 | |
| JavaScript comments | ~15,500 | approximate; the author's design notes |
| Everything else | ~107,600 | the four tabs' markup, SVG, MathML, logic |

Moving the hints, the data card and the practice tab out would shrink the
`strings` object. By how much is not measured.

### F6. The import does not record that it was an import

`import_draft` stores a version through the same `add_version` as a workshop
build (`sim_author.py:202-204`, `db/sim_drafts.py:43-90`). No field says
*imported*, or where from. So "how many sims came from outside?" cannot be
answered from the store today. 1.1.104 M3 already noted that *"made in
claude.ai"* is not recorded.

### F7. A suggested element has nowhere to go at import time

An import makes a **sim draft**. Workbench elements belong to an **activity**
(`backend/db/models/activity_config.py:523-548`). At import there is no
activity. The activity co-pilot can propose elements with `add_element`
(`backend/adk/authoring_tools.py:207-296`, propose-only, the teacher applies),
and it looks at a sim with `describe_sim` (`authoring_tools.py:492`) when a sim
is attached. **That is the join point**: a recommendation made at import
reaches the activity when the teacher attaches the sim, not before.

## Decision

**Every import runs a compatibility pass. It is advisory. It produces a report
the teacher reads in the workshop, a short list of changes it can propose as a
new draft version, and a list of suggested workbench elements that wait for the
activity.**

- **Deterministic first.** Static detectors over the page, then a browser probe
  that types into the sim and reads what comes out. A model runs only to sort
  what the detectors cannot, through `llm.generate(purpose="sim_compat")`.
- **It never blocks.** The gates still decide what can be published. A
  compatibility finding never fails an import or a publish (see D2).
- **It never silently changes a teacher's physics.** Anything that changes
  what a student sees or what the sim computes is a recommendation. Generated
  code (a restore stub, a fuller push) is offered as a **new draft version**
  the teacher accepts, checked like any version, with v1 kept.
- **It hands the assistant a head start.** The sim assistant's first turn reads
  the report instead of rediscovering it, which is where the $1.60 went.

Rejected:

| Option | Why not |
|---|---|
| Import straight in (today) | Level 3 hides F2–F4. The teacher learns about them from a classroom |
| Strip everything the one-simulation rule bans | It deletes the teacher's lesson design (F1). Some of it is the point of the sim |
| Make the findings gates | A teacher who designed in a checklist would be refused. The gates are for safety, not style |
| Rewrite imported sims with the model | Slow and costly (the fixture README's measurements), and it changes physics nobody asked to change |

## The feature taxonomy

Built from the sims we have: the eleven built-ins under
`infrastructure/mcp-sandbox/artefacts/`, the one outside-made fixture
`bohr-spektrum`, and the two features reported on 19 November whose files have
not arrived. **The sample has one outside-made sim.** Counts are what M0 is for.

**Verdicts:**
- **Move out**: a workbench element (or a material, or the tutor) does it
  better. The teacher is told where.
- **Stay, bridged**: keep it in the sim, but the tutor must see it (a labelled
  push carrying the full content) and it must survive a close (typed text in
  `state`, rebuilt from `initialState()`).
- **Stay by design**: it is part of the instrument or the scene. Nothing to do
  but check it reports.
- **Depends**: the rule decides per instance, and the rule is given.

| # | Feature | Seen in our sample | Workbench element today | Verdict | No element? |
|---|---|---|---|---|---|
| 1 | **Calculator** | none of the 12. Reported in the 19 Nov sims | `calculator`: **one teacher formula over named inputs** (`activity_config.py:223-236`), not a keypad. `add_element` can propose it (`authoring_tools.py:86-88`) | **Depends.** A calculator for one fixed formula → move to `calculator`. A free keypad calculator → recommend removing it (students have one) | A free calculator has none. **Candidate only if M0 finds it common** |
| 2 | **Data table** | a `<table>` in six built-ins (led-planck, otto-engine, phase-change, sort-hul, wave-interference, wave-speed); kettle keeps captured readings | `table` (`activity_config.py:156-170`, up to 5 per activity) | **Depends.** Rows the instrument captures → stay, bridged (send the last ~20 rows in `state`, as the authoring prompt asks). Rows the student types by hand → move to `table` | — |
| 3 | **Embedded quiz, multiple choice** | sol-jord-maane (diagnostic quiz in the iframe); kinebot (quiz moved out of the iframe when it was ported, per the skill's library table) | **none.** `questionSet` is designed (1.1.78) and not built (`activity_config.py:496-499`) | **Stay, bridged** until a question element exists: answers in `state`, a `complete` verb with `tier`/`maxTier`. If the quiz reconfigures the scene, **stay by design** (sol-jord-maane's header, `index.html:34-36`) | **Candidate: `questionSet`, already designed** |
| 4 | **Concept-map questions** | none of the 12. Reported in the 19 Nov sims | `conceptMap` (`activity_config.py:419-433`), behind a build flag in the builder (`WorkspaceElements.tsx:57`); the co-pilot proposes it with `propose_concept_map` (`adk/tools.py:165`), not `add_element` | **Unknown until a file arrives.** If it asks about prerequisite concepts → likely move to `conceptMap`. If it labels the sim's own drawing → stay, bridged | M0 decides |
| 5 | **Free text tied to a sim moment** (predict before the reveal, explain what you saw) | bohr-spektrum: 10 text areas (`portable.html:581-1021`) | `writing` exists, but **at most 3 per activity** (`activity_config.py:536`) | **Stay, bridged.** The question only makes sense next to the sim's state, and 10 will not fit in 3. Needs: full text in the push (`detail`), in `state`, restored at init (F2, F4) | — |
| 6 | **Free-standing written answer** (a conclusion, a practice task) | bohr-spektrum's practice tab, 4 tasks (`portable.html:3266-3271`) | `writing` for prose; `solution` for drawn or photographed working (`activity_config.py:289-302`) | **Move out**, when the teacher wants it assessed: the report and the rubric read the elements. 1.1.104 D2's recommendation | — |
| 7 | **Numeric answer the sim checks** | bohr-spektrum (orbit radii, wavelengths) | **none.** The table never checks values (`activity_config.py:161-162`) | **Stay by design.** The check gates the sim's own reveal. Bridged: the label carries the attempt and how many were right (the fixture does) | Stays by design |
| 8 | **Step-by-step missions, guided steps** | sol-jord-maane (missions), bohr-spektrum (a guided tour per tab), led-planck (a step list with hints, `index.html:479-483`) | `checklist` (one per activity, up to 50 items, `activity_config.py:524`) | **Depends.** Steps that change the sim or unlock the next view → stay by design, bridged with `step`/`complete` verbs and `tier`/`maxTier` (prompt rule 13). A plain list of lesson steps → move to `checklist` | — |
| 9 | **Worked solutions** | bohr-spektrum: a second file, `practice-solutions.html` (17 KB), plus a short form in its tutorBlock | **none as an element.** The home is an activity **material** of kind `context` with `studentVisible: false` (`activity_config.py:92`, `:112`), which the tutor reads every turn, or the tutorBlock (server-side only) | **Move out. Never on the page** (the skill's "the answer never reaches the page") | A material, not an element |
| 10 | **Charts** | phase-change (heating curve), led-planck (I–U fit), otto-engine (p-V), sekant-intro (graph windows) | `chart`, which plots a table's columns (`activity_config.py:176`) | **Depends.** A chart the sim draws live → stay by design (the skill's phase-change call). A chart of data the student typed → `table` + `chart` | — |
| 11 | **Timers** | kettle-efficiency (stopwatch), otto-engine (one 8 s cycle) | none | **Stay by design** when it is the instrument's clock. A lesson countdown → recommend removing it | Stays by design; not a candidate |
| 12 | **Hints** | bohr-spektrum (per step), led-planck (per step) | none. The tutor gives hints; a `note` can hold fixed advice | **Depends.** Fixed hints → move to the tutorBlock (the tutor's job, per the authoring prompt). A hint shown after a specific wrong attempt → stay, bridged, and the tutorBlock says the screen already gave it (the fixture's tutorBlock does) | Not a candidate |
| 13 | **Scoring, progress** | bohr-spektrum (how many right), sol-jord-maane (score, `tier`, `index.html:2409-2416`), led-planck (progress bar) | none. A sim with an `assessment:` block gets the hidden `record_assessment` tool (the skill's Known gaps) | **Stay, bridged.** The result goes in the label and `state`; never the answer | Stays by design |
| 14 | **Formula or constants reference** | bohr-spektrum's data card (`portable.html:1052`) | `note`: *"instructions, a formula reference, a definition"* (`activity_config.py:241-252`) | **Move out.** It also frees bytes (F5) | — |
| 15 | **Language switch** | bohr-spektrum, sort-hul | not an element | **Stay.** It must follow the host's locale when one arrives | — |
| 16 | **Chat, "ask the AI", an API-key field** | none in the sample (removed at port) | AIPLA owns all three | **Delete** | — |

**Features with no workbench equivalent**, in one place:

- **Candidate new elements:** a question set (row 3), which is already designed
  as 1.1.78. A free calculator (row 1), only if M0 shows it often.
- **Stay in the sim by design:** numeric answer checking (7), the instrument's
  timers (11), scoring and progress (13), steps that change the scene (8), live
  charts (10).
- **Not an element at all:** worked solutions (9, a material), hints (12, the
  tutor).

## The compatibility pass

### Where it runs

Inside `import_draft` (`sim_author.py:191-207`), after the gates and the
browser check, on the unbundled page and its catalogue entry. It also runs on
`check_sim`, so a teacher can re-run it after an edit. It runs once per import,
not per assistant turn.

A new module, `backend/sim_authoring/compat.py`, beside `verify.py`. **Not a
fifth gate tier.** A gate tier is pass or fail, and `report.ok` must stay a
safety verdict (`backend/sim_gates/report.py`). A compatibility finding is a
recommendation, and mixing the two would make "level 3" mean less.

### Step 1: static detectors (no model, no browser)

Each detector names the elements it found by id and line, so the report can
point at them.

| Detector | Looks for | Feeds |
|---|---|---|
| inputs | `<textarea>`, `<input type=text|number>`, `contenteditable`, with their `maxlength` | rows 5, 6, 7; F3's size estimate |
| bridge | markers present, canonical, outdated, missing (reusing `portable.py`'s logic) | the bridge line of the report |
| emits | each `emit(` call, its verb, whether it carries `label`, `detail`, `state`; any label clipping (`slice`, a `clip` helper) | F2 |
| restore | `initialState()` called outside the bridge; `sessionStorage`; `localStorage` | F4 |
| quiz | radio groups, `role="radiogroup"`, answer-option buttons, `quiz`/`question` keys in `strings` | row 3 |
| steps | ordered step lists, progress bars, `step`/`mission` keys | row 8 |
| hints | `hint` classes and keys | row 12 |
| reference | `<math>` blocks outside the bench, `formula`/`constants` keys | row 14 |
| solutions | `solution`/`løsning`/`facit` keys; a second `.html` file in the upload | row 9 |
| calculator | a keypad (digits and operators as buttons), `calculator`/`lommeregner` | row 1 |
| timers | a displayed clock driven by `setInterval` | row 11 |
| size | the budget in F5: bridge, `strings`, CSS, comments, inline images (`data:` URIs), SVG | the size line |

These are heuristics. M1 measures them against the twelve sims we have, whose
features are listed in the taxonomy above, and the report says *"looks like"*,
never *"is"*.

### Step 2: the browser probe (no model)

The browser check already runs the sim and records every push
(`verify.py`, `scripts/verify_sim.mjs --drive`). The probe adds one pass:

1. Type a unique marker string into each text field the detectors found.
2. Press the nearest button in the same section.
3. Read the pushes. For each field, record whether the marker reached `label`,
   `detail`, `state`, or nowhere, and whether it was clipped.
4. Reload the page with the last `state` supplied as the host's restored state
   (the shape 1.1.160 M3 will send). Record whether each field shows its marker.

This gives the three answers the teacher needs per field: **does the tutor see
it, in full, and does it come back after a close.** It also gives the mapping
(field → `state` key) that a generated restore stub needs (M4). For
`bohr-spektrum` the expected result, from reading the code, is: every answer
reaches the label clipped at 140 and `state` in full (practice: 300), none
restores. *(Inference until M2 runs it.)*

### Step 3: the model, only where needed

Through `llm.generate(purpose="sim_compat")`, a new key in `PURPOSES`
(`backend/config/models.py:24-34`) and `models.yaml` (`:193-204`), default the
same flash-lite model as `structured_extract`. It is given the detector output,
the `strings` object and the tutorBlock, not the whole page (for the fixture,
roughly 55 KB of text). It does two things:

- **Sort the ambiguous.** Is this text area a prediction tied to the sim (row 5)
  or a free-standing answer (row 6)? Is this step list part of the scene or
  lesson scaffolding (row 8)? It answers per item, with a reason.
- **Draft element specs** for what should move out, in `add_element`'s argument
  shape: the writing prompt, the checklist items, the note body, the calculator
  formula. The teacher still applies them (M5).

It never edits the HTML. If the call fails or is switched off, the report says
*"not sorted"* for those items and the rest stands.

### The report

Stored on the draft version (beside `level` and `reasons`,
`db/sim_drafts.py:80-90`), with `origin: "import"` and the file name (F6).
Shown in the workshop under the import note, in the teacher's language.
Five short sections, each a list:

1. **What the tutor will see**: each labelled action, with *"in full"* or
   *"cut at 140 characters"*.
2. **What the tutor will not see**: fields whose text never reaches a push.
3. **What is lost when the sim is closed**: fields that do not come back
   (new tab, other device, next lesson).
4. **Checks**: the gate result as today, plus the size budget when over 90%
   of the cap.
5. **Suggested changes**, each marked **can do for you** (M4) or
   **you decide**: move the data card to a note, put the worked solutions on
   the activity as a hidden material, and so on.

The same report is the first message the sim assistant reads, replacing the
open-ended *"check it"* request with *"here is what was found; ask the teacher
which of these to fix"*.

## What the pass changes by itself, proposes, or only recommends

| Change | Tier | Why |
|---|---|---|
| Upgrade an outdated bridge | **Automatic** (already done: `portable.py:175-184`, `publish.py:100`) | Our code, identical everywhere, no student-visible change |
| Record `origin: "import"` and the file name | **Automatic** | Provenance only |
| Add the bridge markers to a page with none | **Proposed version** | Harmless alone, but useless without emits; the teacher should know the sim had no bridge |
| A restore stub: at init, if `initialState()` returns state, put each field's text back from its `state` key | **Proposed version** | Generated from the probe's mapping. It changes no number and no reveal, but it does change what a student sees on reopen, and the sim's own counters may not match (the fixture tracks *sent* answers separately from the field text). Needs 1.1.160 M3 to do anything in AIPLA |
| Send the full answer in `detail` beside a clipped label | **Proposed version** | Fixes F2 for the card moments. A one-line change at each emit the detectors found |
| Trim the payload to fit 4096 bytes (oldest answers first) | **Proposed version** | Fixes F3; the authoring prompt already asks for this order |
| Strip JavaScript comments from the served copy | **You decide** | Saves ~15 KB on the fixture, but the comments are the author's design notes |
| Move worked solutions to a hidden `context` material | **You decide**, then done in the activity builder | Needs an activity and a curriculum document; the teacher chooses which activity |
| Move a data card, a lesson step list, fixed hints, a hand-filled table out | **You decide**, then proposed by the activity co-pilot (M5) | It changes what students see in the sim |
| Anything touching a formula, a constant, a check, a reveal, or a hidden quantity | **Never** proposed as code | The teacher's physics. The report may *point* at it ("this check reveals the wavelength once the value is right"), never edit it |

**Every proposed version** is stored as the draft's next version and checked
by the gates and the browser like any other. The teacher sees what changed in
plain words and can go back to the previous version. Nothing is applied
without the teacher pressing accept.

**ADR-013 holds throughout.** Generated code is inline, fetches nothing, and
counts against the 200 KiB cap. A proposed version that would cross the cap is
not offered; the report says why.

## Milestones

### M0 — collect the sims, classify them, count (~0.75d of M's time, spread over weeks)

- **Ask the teachers** for the files from 19 November (the calculator and
  concept-map sims) and any others, and **which Claude skill** they used
  (1.1.104 D1, still open).
- **Each file becomes a fixture** beside `bohr-spektrum`, with a README in the
  same form. Today `test_sim_import_fixtures.py` only finds `*/portable.html`
  (`backend/tests/unit/test_sim_import_fixtures.py:18`); a two-file import
  (`index.html` + `.yaml`) needs the glob widened. Worked solutions or other
  side files go beside it, as `practice-solutions.html` does.
- **Classify** each against the taxonomy by hand and keep the tally in this
  doc: which features, how often, and which verdict.
- **Read-only queries for M on prod** (not run by this doc):
  - Firestore `sim_drafts` / `sim_draft_versions` (`db/sim_drafts.py:28-29`): how many drafts, how many
    have version 1 at level 3 with no assistant edit before it (the closest
    proxy for an import, since F6 means there is no flag), page sizes as a
    share of the cap.
  - Firestore `teacher_sims`: which teacher sims are published, and which
    activities use them.
  - BigQuery `chat_logs.workbench_events` for each teacher sim's `server`:
    the share of pushes with a label, the largest payload, and 1.1.160 F5's
    lost-text query generalised to every text key.
  - Cloud Logging, `service_name="aipla-v01-frontend"`: any 413 from
    `iframe-context` for a teacher sim (F3).
  - The `li-ion-batteri` draft: did it start as an import (version 1's HTML
    against a portable file's marker)?
- **Decide** which features earn a workbench element (D4).

Done when: at least three outside-made sims are fixtures, each classified, and
D4 is decided.

### M1 — the static analyser and the report (~1.25d)

- `sim_authoring/compat.py` with the detectors in Step 1, and a
  `CompatReport` with the five sections.
- `import_draft` runs it and stores it with the version; `origin: "import"`.
- The workshop shows it under the import note; the assistant's first message
  reads it (`page.tsx:187-197`).
- **Baseline test:** run over the eleven built-ins and every fixture. The
  expected features per sim are written down in the test, from the taxonomy
  table, so a detector that misses one fails.

### M2 — the browser probe (~1d)

- The marker-typing pass in Step 2, in the same browser run as the level check
  (the local `verify_sim.mjs` path and the sim-verify service).
- Per field: reaches label / detail / state / nowhere, clipped or not, restores
  or not.
- If the browser check cannot run, those lines say *"not checked"*. Never a
  pass by default.

### M3 — the model step (~0.5d)

- The `sim_compat` purpose, one call per import, bounded input.
- Sorting for rows 5/6, 8 and 12; element specs in `add_element`'s shape.
- Recorded cost per import, beside the sim assistant's.

### M4 — proposed versions (~1.25d)

- The restore stub, the `detail` addition and the payload trim from the table
  above, each generated from M2's mapping and offered as one proposed version.
- **Needs 1.1.160 M3** for the restore stub to do anything in AIPLA; until
  then offer only the `detail` and trim changes.
- Gates and browser re-run on the proposed version; the report re-run on it
  shows the lines that changed.

### M5 — the activity co-pilot picks up the suggestions (~0.75d)

- The suggested elements travel with the published teacher sim.
- `describe_sim` (`authoring_tools.py:492`) returns them, and the co-pilot
  proposes them with `add_element` (or `propose_concept_map`) when the teacher
  attaches the sim. The teacher applies each, as today.
- Worked solutions: the co-pilot reminds the teacher to add them as a hidden
  material, and names the file.

### M6 — new sims arrive compatible (~0.5d)

In the authoring prompt (then `make sim-prompt`, which regenerates
`/project/build-a-simulation` and `/sim-authoring-prompt.txt`), the
pre-ship checklist and `porting-external-apps.md`:

- *Put the full text of anything the student types in `state`, and in the
  push's `detail` when you label it. Do not clip it in `detail`.*
- *At start, if `AIPLA_BRIDGE.initialState()` returns something, rebuild from
  it.* (Shared with 1.1.160 M5; write it once.)
- *Keep every push under 4096 bytes; drop the oldest answers first.*
- *Worked solutions go in a separate file. They become a hidden material on the
  activity.*
- A short *"where each feature goes"* table, from the taxonomy, in place of the
  bare *"do not include"* list. It tells an author what to do instead.
- The size budget in plain terms: no embedded images, and the bridge takes
  about 15 KB of the 200.

Write M6 once M0 has at least the 19 November files, so the table reflects
what teachers actually build.

## Acceptance criteria

- Importing `bohr-spektrum` produces a report that names: the 10 text areas as
  reaching the tutor clipped at 140 characters, none restoring; the practice
  answers cut at 300 in `state`; the data card, hints and step lists as
  one-simulation-rule items with a verdict each; the worked-solutions file as
  belonging on a hidden material; the size at 98% of the cap.
- The import's level and the gate results are unchanged by the pass.
- No proposed version changes a number, a formula, a check or a reveal. A test
  diffs the proposed page against the original and allows only the generated
  blocks.
- A proposed version passes the same gates as the original, or is not offered.
- With the model switched off, the report still has every deterministic line.
- A sim with no findings gets a one-line report, not an empty one.

## Tests

- `test_sim_compat.py`: the baseline over built-ins and fixtures; one small
  broken page per detector that the detector must flag (the per-gate fixture
  rule from `test_sim_gates.py`).
- The probe: a fixture page with one field that reaches `state`, one that
  reaches only a clipped label, one that reaches nothing. Each is reported
  correctly.
- Proposed versions: the diff test above; the restore stub restores the
  fixture's fields in the browser harness.
- `import_draft` stores the report and `origin`, and a failed analyser leaves
  the import working (the report says *"could not run"*).

## What this doc deliberately does not do

- **Build a new workbench element.** Which features earn one is D4, after M0.
- **Change the gates.** The one-simulation rule stays a prompt rule.
- **Review physics.** As in 1.1.104: the pass checks compatibility, not
  correctness. The report says so.
- **Re-stamp published teacher sims** when the bridge changes. That is 1.1.160's
  open question.
- **Touch built-in sims.** They run through the baseline test, nothing more.

## Open decisions

- **D1. Which Claude skill did the teachers use?** *Who:* M asks the teachers.
  *Options:* (a) ours (`mcp-app-artefact`, `anatomy`, or the published
  authoring prompt); (b) someone else's. *Recommendation:* ask, and send them to
  `/project/build-a-simulation` either way. *Blocks:* how much M6 can fix at
  the source. With (b), the pass does more of the work for longer. (This is
  1.1.104 D1, still open.)
- **D2. Is a compatibility finding ever blocking?** *Who:* M, with AR for
  anything shown to a class. *Options:* (a) advisory only; (b) block publishing
  on a few findings, for example worked solutions visible on the page;
  (c) advisory for the teacher's own classes, and shown to the researcher at
  shared-library sign-off. *Recommendation:* (c). The teacher's own classes are
  their call, and the library sign-off is where a second reader already looks.
  *Blocks:* M1's wording, and whether the sign-off screen shows the report.
- **D3. What may the pass change without asking?** *Who:* M. *Options:*
  (a) nothing, everything proposed; (b) the bridge upgrade and provenance only
  (today plus `origin`); (c) also apply the restore stub and `detail` silently.
  *Recommendation:* (b). Generated code that changes what a student sees on
  reopen is offered as a version the teacher accepts, never applied silently.
  *Blocks:* M4.
- **D4. Which features earn a new workbench element?** *Who:* M, with JB and AR
  on the pedagogy, after M0's counts. *Options:* (a) build `questionSet`
  (1.1.78, already designed); (b) a free calculator; (c) none, and keep
  bridging. *Recommendation:* decide on counts. Build `questionSet` if quizzes
  appear in at least a third of the outside sims, since it also serves the exit
  ticket and the graded quiz. Do not build a free calculator unless M0 shows it
  in most of them. *Blocks:* the rows marked "candidate" in the taxonomy, and
  M5's mapping.
- **D5. Free text: stay in the sim or move to `writing`?** *Who:* M, with JB
  and AR. *Options:* 1.1.104 D2's (a) keep in the sim, (b) map to elements,
  (c) both. *Recommendation:* (c), as the taxonomy has it: text tied to a sim
  moment stays and is bridged (row 5); free-standing work the teacher wants
  assessed moves to `writing` or `solution` (row 6). *Blocks:* the model's
  sorting rule (M3) and the element suggestions (M5). This is the same decision
  as 1.1.104 D2; decide it once.
- **D6. Is the model step worth it?** *Who:* M. *Options:* (a) no model, report
  "not sorted" where the detectors are unsure; (b) one flash-lite call per
  import under `sim_compat`; (c) leave the sorting to the sim assistant's
  first turn. *Recommendation:* ship M1–M2 without a model, and add (b) only if
  M0's fixtures show the detectors leave many items unsorted. *Blocks:* M3.
- **D7. Should the 200 KiB cap count AIPLA's own bridge?** *Who:* M (ADR-013).
  *Options:* (a) keep counting it (today); (b) subtract it when it matches the
  canonical bridge byte for byte. *Recommendation:* (b). The bridge is ~15 KB
  of our own reviewed code in every sim, and an outside sim already sits at
  98%. The cap still applies to everything the teacher wrote. *Blocks:* nothing
  in this doc; it changes how much room the size advice can promise in M6.
- **D8. Where do the suggested elements live?** *Who:* M. *Options:* (a) on the
  draft version and the published teacher sim only; (b) also a catalogue field
  (for example `companions:`) that built-in sims could use too. *Recommendation:*
  (a) now. A catalogue field means a schema change and a teacher-field allowlist
  change (`publish.py:34`); do it only if M5 shows the co-pilot uses the
  suggestions. *Blocks:* M5's storage.
