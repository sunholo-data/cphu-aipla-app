# Importing a simulation somebody already built — the missing middle rung

**Status**: **Design (OPEN)** — **1.1.104**. *Since 2026-10-13 most of the route in exists, built under [in-app-sim-authoring](../v2.1.0-extension/in-app-sim-authoring.md) rather than here: the gates as one module, an in-app import, and teacher publishing with researcher sign-off. What is still open is **integration**, not import. See [Addendum 2026-12-08](#addendum-2026-12-08--teachers-are-building-sims-in-claude).*
**Last Updated**: 2026-12-08
**Priority**: **P2** — not urgent, but it is the third request for "more simulations" and the first one that arrives **with the simulation already written**
**Estimated**: ~3–4d (M0 mechanical gate ~1d · M1 submit + review queue ~1.5d · M2 promote to catalogue ~0.5d · M3 provenance ~0.5d)
**Scope**: Backend/CI — a checker that runs the ADR-013 gates on a candidate artefact, a submission store, and a promote step that writes into the existing artefact layout; frontend — a minimal researcher/admin review surface. **No new runtime**: the approved output is the artefact directory the sandbox already serves
**Dependencies**: [`mcp-app-artefact` skill](../../../../.claude/skills/mcp-app-artefact/SKILL.md) (the artefact path + the gates, **documented and in use**); [1.1.41 teacher-sim-resources](teacher-sim-resources.md) (**SHIPPED** — the artefact/activity decoupling and `ArtefactMeta`); [sim-catalogue-admin](sim-catalogue-admin.md) (the metadata CMS this sits **below**); [2.4 teacher-artefact-authoring](../post-pilot/teacher-artefact-authoring.md) (the in-product authoring tier this sits **above**); ADR-013 (artefact safety — the gates are not new, only their automation is)
**Created**: 2026-09-09
**Source**: [notes-2026-09-09.md](../../../notes-2026-09-09.md) item 4 — *"Aswin has a simulation HTML he has made in the Claude website already — want to point at this and say make this a simulation we can import into the app (his example was a kettle simulation)"*. **Decision D6** in the [triage](meeting-2026-09-09-triage.md)

## Problem Statement

**Somebody produced a working physics simulation in a chat window and there is
no way to get it into the product.**

The three tiers of artefact control that exist on paper have a hole in the
middle:

| Tier | What it does | State |
|---|---|---|
| **Top** — [2.4 teacher-artefact-authoring](../post-pilot/teacher-artefact-authoring.md) | Write artefact code **inside** the product, with AI assist | Roadmap signal, not committed |
| **Bottom** — [sim-catalogue-admin](sim-catalogue-admin.md) | Edit metadata and `tutorBlock` for a sim **whose code is already deployed** | Planned, post-pilot |
| **Missing** | **Bring code that already exists into the catalogue** | ← this doc |

The bottom tier assumes the code got there somehow. The top tier is about
writing code from nothing. **The case that actually keeps happening is neither:
a physicist has working HTML and wants it served.**

### The evidence that the current path does not work

Today the route is: clone the repo, add
`infrastructure/mcp-sandbox/artefacts/<name>/v<version>/`, open a PR, wait for
review, wait for the deploy trigger. In this meeting M *"directed him to GitHub
and using Claude Code directly"*, and — the load-bearing detail — **also handed
over a repo zip so he could get his document materials out**. A researcher
downloading a zip of the application repository is not a workflow; it is the
absence of one.

**And the supply is about to increase.** Item 21 of the same meeting asks
teachers to contribute examples; [1.1.81 teacher-authored-workbench-apps](teacher-authored-workbench-apps.md)
records *"teachers need agency to create applications"* as the most persistent
ask in the feedback record. A model that writes a passable single-file
simulation is now ordinary. **The scarce thing stopped being the code and became
the route in.**

## Decision — D6: a reviewed pipeline, not an upload button

An artefact arrives as a file. The ADR-013 gates run **mechanically**. A human
approves. Only then is it served.

**Self-serve publish was rejected.** ADR-013's gates — the 200 KB cap, no
external fetches, sandboxed iframe, CSP — were written against exactly the
material this path invites, and an artefact runs in an iframe in front of a
classroom. Nothing about automating the *checks* argues for removing the
*approval*.

**Doing nothing was also rejected**, and it is the option with the better
disguise: the git path technically works, so the gap reads as a preference
rather than a defect until you notice who it excludes — everyone on the project
except M.

**What is genuinely new here is small.** The gates are documented and already
applied by hand. This mostly makes a checklist executable and gives the result
somewhere to sit.

## Milestones

### M0 — the gates become a command ~1d

`aiplatform sim check <path>` — and the same code in CI. Every rule from
ADR-013 and the `mcp-app-artefact` skill, each pass/fail naming the rule:

- **Size** — the 200 KB cap, measured on what is served, not on the source.
- **No external fetches** — no off-origin `src`/`href`/`fetch`/`import`. This is
  the one a chat-authored file fails most often, because a model reaches for a
  CDN by habit. **The CSP would block it silently at runtime**, so the
  simulation would simply not work in front of a class with no error anyone
  sees — which is precisely the silent-failure class workstream F exists for.
- **Sandbox compatibility** — no top-level navigation, no storage assumptions,
  no parent-window access outside the documented bridge.
- **The bridge, if it claims to use it** — a sim that pushes state must speak the
  shipped snapshot contract, or the tutor gets nothing and
  [the trust card](../../../../.claude/skills/workbench-element-builder/SKILL.md)
  never appears.

**A check that cannot run must fail, not pass.** An unparseable file is
`UNKNOWN`, never `OK`.

⚠️ **M0 is useful entirely on its own** and should ship first regardless of the
rest. It turns today's hand-review into something a contributor can run before
asking, which is most of the value for a fraction of the cost.

### M1 — submit, and a queue ~1.5d

A submission is a file plus a title, a description and a claimed physics topic.
It lands in a store with `status: submitted`, M0's report attached. A
researcher/admin surface lists them, renders the candidate **in the real
sandbox** (not a preview iframe — the sandbox is the thing whose behaviour is in
question), and approves or rejects with a reason.

**Rejection reasons are the product.** *"Rejected"* teaches nobody anything;
*"loads a script from cdnjs, which the CSP blocks — inline it"* is a
contributor who succeeds on the second try.

### M2 — promote into the catalogue ~0.5d

Approval writes the artefact into the existing layout and the existing
`ArtefactMeta`. **No second serving path**, no runtime-uploaded code: the output
of this pipeline is byte-identical to what a PR produces today. That constraint
is what keeps this a 3–4 day item rather than a new security surface.

Whether promotion is a commit-and-deploy or a bucket write is the one real
implementation choice, and the commit path is the conservative default — it
keeps every served artefact in git history, reviewable after the fact.

### M3 — provenance ~0.5d

Who submitted it, when, what M0 said, who approved it, and **what made it** —
*"authored in claude.ai, imported 2026-09"*. Two reasons this is not
bookkeeping: a sim that turns out to teach something wrong needs its siblings
found, and a research programme publishing about AI-assisted content needs to
know which of its own materials were AI-assisted.

## Open questions

1. **Who approves?** Researcher claim, `programmeAdmin`, or M. The
   [1.1.76](delegated-programme-administration.md) precedent says: not M alone —
   that doc exists because one person could admit a teacher.
2. **Correctness is not covered and must be said out loud.** M0 checks *safe to
   serve*, not *physics is right*. [1.1.81](teacher-authored-workbench-apps.md)
   states the harder requirement plainly — *"a wrong simulation shown
   confidently to a class is worse than none"* — and nothing here addresses it.
   The reviewer is the only defence, and the review surface should say so rather
   than implying a green checklist means correct.
3. **Versioning.** The layout is already `v<version>`; the question is whether a
   revision supersedes or coexists. Coexist, probably — an activity pinned to a
   sim should not change under a class mid-term.
4. **Does this subsume `sim-catalogue-admin`?** They share a store and a
   surface. Possibly one doc; keep them separate until M1 is built and the
   overlap is visible rather than predicted.

## What this doc deliberately does not do

- **Let a teacher publish a sim unreviewed.** D6.
- **Open in-product code authoring.** That is 2.4 and it is a much larger
  question, including whether a non-programmer can verify what they have made.
- **Invent a second artefact-serving path.** The output is the artefact
  directory that ships today.

## Addendum 2026-12-08 — teachers are building sims in Claude

### What was said on 19 November

From [notes-2026-11-19.md](../../../notes-2026-11-19.md):

- Teachers are building sims **in Claude, outside the platform**. They used a
  Claude skill, not our authoring prompt and not the in-app Sim workshop. **Which
  skill is not known.**
- The sims have features of their own, such as a **calculator** and
  **concept-map questions**. *"We need to work out how to make it easy to import
  and integrate."*
- **We will get the HTML**, including the questions to ask.
- A battery sim was asked for, for a Frederiksberg teacher.

So this is now a workstream inside the sims surface. It is no longer a P2 that
waits for a third request.

### What this doc planned, and what exists now

Most of D6 was built in October under
[in-app-sim-authoring](../v2.1.0-extension/in-app-sim-authoring.md), in a
different shape:

| This doc | What exists (all in v0.1.118, test + prod) |
|---|---|
| **M0** — the gates as a command | `backend/sim_gates/` (`python -m sim_gates <dir>`), tiers A–D, a broken fixture for each gate. Built 2026-10-12 (`e3d9f723`). There is no `aiplatform sim check` wrapper |
| **M1** — submit, and a queue | *Import a sim* in the Sim workshop: `importSimDraft(html, yaml)` → `POST /api/sim-drafts/import` (`frontend/src/lib/simDraftsApi.ts`). It takes a portable `.html`, a workshop download (`.html` + `.yaml`) or the two files an outside chat makes from the authoring prompt. The import becomes a private draft with its own assistant conversation, checked like any version (`0a4a4497`, v0.1.94) |
| **M2** — promote into the catalogue | A teacher publishes to **their own classes**; the **shared library** needs a researcher's sign-off (`8d28b8cf`, v0.1.92). **This departs from the "no second serving path" rule above:** teacher sims are served from Firestore through a backend page route into the same sandbox frame, not committed to the artefact directory |
| **M3** — provenance | Draft versions, the recorded approval and the library sign-off. *"Made in claude.ai"* is not recorded as such |

The departure from the "no second serving path" rule was taken knowingly on
2026-10-13 (see that doc's M6 row). This doc's question about who approves is
answered: a teacher publishes to their own classes with a recorded approval, and a
researcher signs off the shared library.

### The first outside-made sim, kept as a fixture

On 2026-11-19 a teacher imported `bohr-spektrum` on prod. It was built with Claude
outside AIPLA. `656f4be9` brought the files into the repo, and `967eb9b9` moved
them to `backend/tests/fixtures/sim_imports/bohr-spektrum/` as a regression
fixture. `test_sim_import_fixtures.py` checks that every fixture still unbundles
and passes gate tiers A–C. The fixture's README has the detail. **Where it broke,
and where it did not:**

- **ADR-013 gates: passed, with no margin.** Level 3, no reasons. But the page is
  201,214 bytes against a 204,800-byte cap (200 KiB): 98% of the cap. The next
  outside sim with a few more features will fail on size first.
- **Guest bridge: present.** The file arrived as an AIPLA portable file, with our
  bridge and its catalogue entry inside it. So whatever the teacher used produced
  AIPLA's shape, or started from one of our portable downloads. **We cannot tell
  which.** That makes *which skill?* more than curiosity.
- **Closing the sim lost what students typed.** `bohr-spektrum` has a free-text
  prediction field. In the lesson on 23 November, 3 of 5 groups lost the
  prediction when they closed and reopened the sim
  ([1.1.160](../v2.1.0-extension/sim-state-survives-close.md)). M1 of 1.1.160
  fixed this for the same tab in v0.1.113. A new tab, another device or the next
  lesson still loses it, and 1.1.160 M5 needs the teacher to republish, because
  a teacher sim keeps the bridge it was published with.
- **Embedded questions had no home of their own.** The sim's practice tab asks
  questions and deliberately does not check the answers (*"the tutor holds the
  solutions"*). The worked solutions came as a second file,
  `practice-solutions.html`. Its home is an **activity material** the tutor can
  read, not the sim. Nothing in the import path says so. A teacher has to know.
- **The in-app assistant was the slow part.** The teacher asked the assistant to
  check the import. That cost $1.60 at the full rate and made a version identical
  to v1. The co-pilot also stopped listening when the tab was hidden. Fixed on
  19 November: `d63f321f` (the stream keeps listening, and an imported sim's
  conversation starts by asking for a check before any change) and `a208e5bc`
  (`check_sim`, which re-runs the checks without making a version).
  `37310438` measured where the time goes (`make sim-import-replay`). All are
  in v0.1.111 and later.

**The battery sim** (`li-ion-batteri`) is teacher-built and ran in lessons on 23 and
25 November. It went through the in-app Sim workshop as a draft with at least 21
versions. Whether it started as an import is not recorded in the repo. Its checks failed falsely 26
times on 19–21 November. That was the checker, not the sim, and was fixed in
`3d413ea6` (v0.1.111). On 25 November one student dragging its cycle slider sent
146 pushes in two minutes and hit Agent Engine's write quota. That was fixed on
26 November (`10c36696`, v0.1.115: pushes merged, writes retried). Neither problem is specific to
imports.

**A sim answer can now reach the tutor after the sim moves on.** On 2026-12-07 a
mission answer in `sol-jord-maane` was overwritten by the sim's next push before
the tutor read it. The fix (`6b96c013`, on dev only) keeps every *labelled* push
as a moment the tutor sees
([1.1.155 addendum](sim-context-and-class-report.md#addendum-2026-12-08--card-moments-survive-the-next-push)).
That matters here: questions answered **inside** a sim reach the tutor only if the
sim labels them.

### Not yet tried

The calculator and concept-map sims from 19 November have **not** arrived. Until
they do, nobody knows whether they fail the gates, lack the bridge, or import
cleanly like `bohr-spektrum`. The first step is still the one in the notes: run
each file through the existing import, keep it as a fixture beside
`bohr-spektrum`, and write down where it breaks.

### Open decisions

- **D1. Which Claude skill did the teachers use?** M asks the teachers. Options:
  (a) ours (`mcp-app-artefact`, `anatomy`, or the published authoring prompt at
  `/project/build-a-simulation`); (b) someone else's. **Why it matters:** with (a)
  we can make the output import-ready at the source, by adding the restore stub,
  the size budget and *"label anything the tutor should see"* to what we publish.
  With (b) the import path has to do that work. **Recommendation:** ask, then
  point teachers to the authoring prompt, so the next sim starts in our shape.
- **D2. Do a sim's own questions and calculator stay inside the sim, or move onto
  workbench elements?** M decides, with JB/AR on the pedagogy. Options:
  - **(a) Keep them in the sim.** The tutor sees an answer only if the sim pushes
    it with a card label. That is easier since `6b96c013`, but each sim has to do
    it right, and the student's answers live inside a sim that can be closed.
  - **(b) Map them onto workbench elements** (the calculator and the concept map
    exist; written answers go to a writing sheet). The tutor, the trust card, the
    report and the live view already read these, and the work survives closing
    the sim. The cost is an edit to every imported sim, and the questions move out
    of the context the teacher designed them in.
  - **(c) Both:** the questions stay in the sim, and their answers are labelled
    pushes; a calculator that only helps to compute stays in the sim.

  **Recommendation: (c) now, (b) for anything the teacher wants assessed.** Assessed
  work belongs where the report and the rubric read it. A question that only
  prompts thinking can stay in the sim if its answer is labelled.
- **D3. Should the import tell the teacher where things go?** For example: *"This
  sim has a practice tab with no answer check. Add the solutions as a material on
  the activity."* That is cheap to add to the import conversation's first
  message, once D2 is decided.
- **D4. Size budget.** The first outside sim used 98% of the 200 KiB cap. Keep the
  cap (ADR-013), and say it in the authoring prompt in terms a teacher can act on
  (no embedded images; use the vendored libraries). Or measure the cap on the
  bundled file instead. **Recommendation:** keep the cap; it is a security gate,
  not a style rule.

**Estimate:** not re-sized. The original ~3–4d mostly went into
in-app-sim-authoring. What is left depends on D2: (c) is ~0.5d (prompt, skill and
import message), and (b) is ~0.5d per sim plus a mapping step in the import
conversation.

