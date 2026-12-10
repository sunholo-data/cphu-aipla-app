# UI sweep leftovers: guides that show the new screens, and the second set of icons and wording

**Status**: **PROPOSED 2026-12-10**, **1.1.182**. Nothing built. **Part A** and **Part D** can be done by a mission loop now. **Part B** stops at a mockup until M approves it (B1 is a gate, as it was for the first two sets). **Part C** is a list of M's decisions; a loop must not make them itself
**Priority**: **P2** (A: guides that show old screens confuse the teachers the sweep was for) · **P2** (B) · C has no priority of its own
**Estimated**: **~4.75d** in all. A ~1.5d · B ~3d (B0–B1 ~0.75d before the gate) · D ~0.25d
**Scope**: A: `docs/guides/screenshots/capture.mjs`, `scripts/capture-guide-screens.sh`, `frontend/content/guides/{t1,t2,t3,t4,t5,r1}-*.md` + `.da.md`, `frontend/public/guides/assets/`, `frontend/public/guides/*.pdf`, `backend/skills/templates/aipla-help/SKILL.md`, `docs/guides/da-glossary.md`. B: the teacher and researcher pages listed under B, `frontend/messages/{da,en}/teacher-*.json`, `components/teacher/ui/{AccountMenu,TeacherNav}.tsx`, `components/teacher/copilot/AskAiplaButton.tsx`, the design canvas
**Dependencies**: the two shipped sweeps. [ui-sweep-teacher-researcher-audit.md](ui-sweep-teacher-researcher-audit.md) (sweep 1, tag `v0.1.107`) and the three-step activity wizard (sweep 2: `v0.1.108`, plus the suggested concept map and the co-pilot pill in `v0.1.109`, and the language fallback in `v0.1.110`; all on prod 2026-11-12). Do A **before** B: the screenshots are wrong now, and B's approval may take weeks. B's B4 then re-captures only the screens B changes. [Roadmap Phase 3](../../../notes-2026-12-10-roadmap.md#phase-3--ui-simplification--alternate-ui-experiments-23-weeks) (a minimal daily surface, an alternate UI shell) is broader and not yet designed. Part B is the set M already agreed, so it should not wait for Phase 3. If Phase 3.1 gets designed first, fold B into it instead of building both
**Source**: the 2026-11-09..12 session with M. On 2026-11-12 M chose "mock up the wizard first, and leave the menu icons and wording for a second set of mockups"; the second set never happened. The guide screenshots were promised "once you're happy with the layout"; M approved the layout for prod the same day
**Created**: 2026-12-10

## What shipped, so a loop does not redo it

| Shipped | Where |
|---|---|
| Sweep 1, Workstreams A–D (class page tabs, one groups table, one home per duplicated view, the editor without the Code tab, the library one list at a time, materials management, shell copy, researcher tools) | `v0.1.107`. The audit doc is the record |
| The `ui-simplify` skill (vendored Impeccable distill/clarify/onboard/critique, plus 8 AIPLA rules) | `.claude/skills/ui-simplify/`, `33999073` |
| New activity as a 3-step wizard (`?step=1\|2\|3`): goal, tool tiles, check and start; sharing on the last step | `frontend/src/app/teacher/activities/new/page.tsx`, `components/teacher/activity-wizard/` |
| Materials: "+ Tilføj dokument", one "Eleverne kan åbne den" box, a ⋯ menu per row, "Brug i aktiviteten" | `MaterialsSection.tsx`, `d8dfa520` |
| Editor wording and icons, from one glossary ("Hvad skal eleverne lære?", "Noter til tutoren", "Forslag eleverne kan trykke på", "Hjælp til at bygge"), with one sticky Save | `758b0b76` |
| A suggested concept map on wizard step 1, from the goal (≥8 words, 1.5 s pause; skipped when the teacher has turned concept maps off) | `POST /api/activities/concept-map/suggest`, `ConceptMapSuggestion.tsx`, purpose `concept_map_suggest` |
| The ✨ co-pilot pill at the bottom of every page that has a work co-pilot, with a one-time nudge per co-pilot | `components/teacher/copilot/CopilotLauncher.tsx` |
| New activities take the class's language, then the teacher's default, then the screen language | `studentLanguageDefault()` in `hooks/useTeacherPrefs.ts`, `10ac99d3` |
| Guide **text** for T2–T5, the FAQ and the help assistant | `1706fde7`, `413448ae`, `7d560f6b`, `d894eb9f` |

**Decisions M made on the wizard canvas (2026-11-12), recorded here because the canvas is not in the repo:**

- The editor keeps its four sections.
- "Reference / In context" stays in the ⋯ menu and is not set automatically.
- An activity takes the class's language when there is one.
- "Share with colleagues" stays on the last step.

## Part A: guides that show the screens teachers now see (~1.5d)

Every screenshot in `frontend/public/guides/assets/` was last committed on
**2026-10-05** (`cac6ed3c`), before both sweeps. `make guide-staleness` on
2026-12-10 flags T1–T5 and S1, plus the help skill. The text of T2–T5 is
current; the pictures are not.

| M | What | Est | Done when |
|---|---|---|---|
| **A0** | **Fix the capture script for the wizard.** `docs/guides/screenshots/capture.mjs` still waits for the heading "New activity" on `/teacher/activities/new` and focuses `#builder-materials` there (`:216-290`). The wizard has no such heading, and materials are no longer on step 1. Point each shot at the new screen: t2-01 → step 1 with a goal typed and the concept-map card showing; t2-03 → step 1 goal; t2-04 → step 2 tiles; t2-05 → step 3 / created; t3-01 + t3-02 → materials in the **editor** (`/teacher/activities/<id>`, the Materials section) or on step 3's "More options", whichever the T3 text describes; t4-01..03 → open the panel from the ✨ pill (`CopilotLauncher`), not the Hjælp menu. The script hides `[data-testid="copilot-fab"]` (`:53`), which is now the pill's own test id (`CopilotLauncher.tsx:185`). That is right for T1–T3, but T4 must click the pill, so lift the hide for the T4 shots | ~0.5d | `make guide-screens` runs green against dev and writes every file the guides reference |
| **A1** | Capture on dev: `make guide-screens` (T1–T4, S1, R1; R1 needs the researcher claim on `test-researcher@example.dk` on dev). Look at every PNG before committing it. A screenshot of an error page or of an empty state the text does not describe is a fail | ~0.25d | every PNG the six guides reference is new and shows what its paragraph says |
| **A2** | Text pass where the screens changed after 2026-11-12. T1 (the class page changed on 2026-12-08: "Print sheets" on the Lesson tab, `85adae9b`); T2 (the concept-map card and the Print button in the editor, `f530e926`); T4 (the ✨ pill is the way in). Labels from `messages/{da,en}/*.json` only (`docs/guides/da-glossary.md`, "the one rule"). Every `.md` edit gets its `.da.md` twin | ~0.4d | `make check-guides` passes; `make guide-staleness` no longer flags T1–T5 for these surfaces |
| **A3** | Refresh the help assistant: the embedded how-tos in `backend/skills/templates/aipla-help/SKILL.md` follow the new T1 and T2. The dev deploy seeds it | ~0.1d | the staleness line for `aipla-help/SKILL.md` is gone |
| **A4** | Reprint and reseed. `make guides-pdf`, commit the PDFs, then `make seed-guide-corpus ENV=dev GO=1`. Test and prod get `make seed-guide-corpus ENV=<env> GO=1` **after** the release carrying A0–A3 is on that env. Prod is the release owner's call, not the loop's: report the command instead of running it | ~0.25d | PDFs committed; dev corpus seeded; the test/prod commands named in the release note |

**S1** (student join and workspace) is flagged too, for `app/chat` and
`components/workspace` changes on 2026-11-26/30 (the sim stays mounted, a
session that ended says so). Neither sweep touched S1. A1 re-captures it
anyway; change its text only if the pictures show a step the text gets wrong.

## Part B: the second set of icons and wording, on the pages the wizard round did not touch (~0.75d to the gate, ~2.25d after it)

M's 2026-11-12 brief: *"still hard to navigate, we need icons and less text to
help navigate"*, for teachers and researchers without a tech background. The
wizard round applied this to new activity, the editor and materials only. Steps
3 and 4 of that proposal were left for this set:

- **3. Icon plus a short word** in the teacher and researcher menus. Each row gets an icon and a ⋯ menu instead of text links, and an intro paragraph that repeats its heading is cut.
- **4. Words a teacher would use**, from one glossary in Danish and English.

The rules are in `.claude/skills/ui-simplify/SKILL.md` (load it): one primary
action per screen, ≤5 nav items, ≤4 visible choices, icon plus word, no
intro that restates its heading, teacher words. **Simplify without dropping a
feature.** The audit's "Features that must survive" checklist still applies.

**Pages in scope**: the teacher shell (header, nav, account menu, Hjælp menu),
`/teacher/classes`, `/teacher/classes/[id]` (all three tabs and the groups table's
row actions), `/teacher/reports/groups/[groupId]`, `/teacher/activities` (library
cards), `/teacher/materials`, `/teacher/insights/*`, `/teacher/programme`,
`/teacher/research/frameworks` (Tutors), `/teacher/settings`, `/teacher/sims`.

| M | What | Est | Done when |
|---|---|---|---|
| **B0** | **Inventory, read-only.** For each page in scope: every text-only link or button that should be an icon plus a word, every intro paragraph that repeats its heading, every term not in the glossary, and every place with more than 4 visible choices. One table per page in this doc, with `file:line` | ~0.35d | the tables are in this doc |
| **B1** | **Mock up, then stop.** One new row on the design canvas ([Teacher and researcher views](https://claude.ai/artifact/6jGYs9q8quGpfHoYTowRJ8), below the wizard row at y=7840), one board per page, today next to proposed, built from real copy and real activity and template names (never invented ones). Add the glossary as a board in both languages. **⛔ Gate: report the canvas link to M and stop. B2 starts only on M's approval, recorded in this doc with the date** | ~0.4d | the boards exist; M's decision is written here |
| **B2** | **One glossary in the repo.** The wizard round's glossary lives only on the canvas (note `w_words`). Add its terms and B1's to `docs/guides/da-glossary.md` as a DA ↔ EN table that both the UI copy and the guides follow, and link it from the `ui-simplify` skill | ~0.15d | the table is in the repo; the skill links it |
| **B3** | **Build what M approved**, page by page. Copy goes in `messages/{da,en}` through `useT()`; icons come from lucide-react; row actions use the kit's `RowMenu`. Also fix the two menus that declare `role="menu"` without the keyboard model (`AccountMenu.tsx`, `AskAiplaButton.tsx`, 0 `ArrowDown` handlers today; the audit's shell section (f)): arrow keys, Home/End, focus on open, Esc returns focus. Port the model from upstream `faa341d1` (copy and adapt, never merge), or drop `role="menu"` for a plain list of links | ~1.75d | per page: tests updated, `npm run quality:check`, `make check-i18n`, a `ui-guidelines-check` pass on the diff with no new findings, and a browser check at ~700 px and ~1280 px |
| **B4** | Guides follow B3. Re-capture and re-word only the screens B3 changed (Part A's A1–A4 for those slugs) | ~0.5d | `make guide-staleness` is clean for the pages B3 touched |

## Part D: a mismatch found while checking (~0.25d, buildable now)

**D1. Only researchers can delete a shared library document, but every teacher is offered Delete.**

- The backend already restricts it. `DELETE` on a document whose `owner_scope` is shared calls `assert_researcher` (`backend/protocols/curriculum_routes.py:719-720`), and has done since 2026-08-14. That settles the audit's Q11.
- The materials row menu still offers **Delete from library** on every row (`MaterialsSection.tsx:933`). Its comment says every document a teacher can see is one they may delete, so no check is needed (`:334-337`). That comment is now wrong.
- So a plain teacher who picks Delete on a shared document gets a confirm, then a 403 and "action failed".

Fix: offer Delete on a shared document only when the viewer has the researcher role (use the same role source the shell uses for the account menu's researcher line). Correct the comment, and add a test that a teacher without the role sees no Delete on a shared row. **Done when** that test passes and a plain teacher's shared rows show no Delete.

## Part C: decisions only M can make (no milestone)

These are the questions from the audit's "Open questions for M" that the code had not settled by 2026-12-10. Checked against the code that day: 14 of the 24 are settled, 8 are open and 2 are partly settled. Q11 was settled by the backend; see D1. A loop must not choose an answer. When M answers one, record the answer here and turn it into a milestone.

| Audit Q | Still open | Where it shows |
|---|---|---|
| 9 | Creating an activity still requires a class, although activities do not belong to one. Should "Create" allow "no class yet"? | `app/teacher/activities/new/page.tsx:373-375`; the copy `noClass` |
| 15 | Lenses moved to Research tools (settled). Are judge lenses still in active use (RUBRIC-1)? | `app/teacher/settings/page.tsx:15-25` |
| 16 | The Danish for "construct" is mixed: "træk" in the approach editor, "Konstrukt" in fidelity and calibration. "træk" also means "move" on the class page | `messages/da/teacher-research.json:343-354, 654`; `teacher-classes.json:100, 110` |
| 17 | The approach co-pilot's "Apply" only shows a note, while its comment says it opens the editor. Which is intended? | `app/teacher/research/frameworks/page.tsx:180-190` |
| 18 | May the researcher Conversations table show class and activity **names** across teachers, or must it keep ids? | `app/teacher/insights/conversations/page.tsx:303-307` |
| 19 | `noFramework` tells a teacher to "pick an approach for the class's tutor", but the route is: create a tutor with an approach, then select it on the class page. Should the copy say so? | `messages/en/teacher-lessons.json:31` |
| 20 | The AI model name on the group report is shown to everyone. Should it be for researchers only? | `app/teacher/reports/groups/[groupId]/page.tsx:393` |
| 21 | The group report's crumb says "Session history" but shows one session. Link all of the group's sessions, or rename the crumb? | `reports/groups/[groupId]/page.tsx:117, 155, 321` |
| 22 | The per-draft cost in the Sim workshop is shown to teachers. And the access-request mail is hard-coded to M's address: should it change before AD takes a share of support? | `app/teacher/sims/page.tsx:53-54, 378-384` |
| 24 | The Beta features block on Settings is always shown, with an empty state, although no beta exists. Keep it, or hide it until there is one? | `app/teacher/settings/_DefaultsCard.tsx:7, 19, 128-132` |

Most are a line of copy or a role check once decided. **Q16 and Q19 belong in B1's glossary board**, so M can answer them there.

## How a loop should run this

- D1 any time (it is independent). A0 → A4 in order, then B0 → B1, then **stop** and report B1's canvas link.
- Never push a tag or run `make promote` from this doc. A loop works on `dev`; the release owner ships.
- The checkout is shared: stage explicit paths only, and announce a push to the peer sessions first.
