# Follow-ups from the 5–9 Nov sessions (student view, upstream sync, small leftovers)

**Status**: **PROPOSED 2026-12-10** — **1.1.183**. Eight independent milestones; nothing built. **M3, M5 and M8's wording need M's decision first** (marked below). A mission loop should not make those calls itself
**Priority**: **P1** (M1) · **P2** (M2, M4, M5) · **P3** (M3, M6, M7, M8)
**Estimated**: **~6d** in all, plus M7, which is spread over several sessions. M1 ~0.25d · M2 ~1d · M3 ~2d after the decision · M4 ~0.5d · M5 ~0.75d · M6 ~1.5d · M8 ~0.25d
**Scope**: `frontend/src/app/chat/[...path]/page.tsx`, `frontend/src/components/{chat,workspace,teacher}/`, `scripts/check-brand-literals.sh`, `backend/adk/agent.py`, `infrastructure/env/`, `frontend/messages/{da,en}/`
**Dependencies**: none between milestones, except that M2 and M3 should follow M1
**Source**: the 2026-11-05 meeting notes ([docs/notes-2026-11-05.md](../../../notes-2026-11-05.md)) and the 5–9 Nov sessions that acted on them: the v0.1.106 release, upstream sync [platform-source#170](https://github.com/sunholo-data/platform-source/pull/170), the upload logging (`a8f31de1`), the per-activity student view (`9ab7424d`, `make smoke-student-view`) and the teacher/researcher UI sweep. This doc collects everything agreed there that has neither shipped nor got its own design doc
**Created**: 2026-12-10

## What the 5–9 Nov sessions already closed (do not redo)

| Agreed | Where it is now |
|---|---|
| Promote everything before the school trials | v0.1.106 on prod 2026-11-05, infra apply done |
| Upstream UI slice: UI kit, 11px floor, "working on it" indicator, transparent cards | `11a623a6`, v0.1.106 |
| Upload outcome logging + no-MIME Android photos | `a8f31de1`, first released in v0.1.107; read with `make upload-outcomes` |
| Per-activity student view A ("Arbejdet først") and D ("Billede og tutor") | `9ab7424d`, v0.1.107; mockups at the student-layout canvas (claude.ai artifact `MDC6TYecVbJUBMMNLaqvB9`, private) |
| Teacher/researcher UI sweep | audit committed `500a7461`; implemented in v0.1.107 (sweep 1) and v0.1.108 (sweep 2); leftovers in [1.1.182](ui-sweep-leftovers.md) |
| Dependabot alerts | `99339bbe`, 49 → 0; leftovers in [1.1.176](ops-follow-ups-2026-11.md) |
| Readability hint (LIX) | [1.1.169](instruction-readability-hint.md) |
| Tutor role (explore vs solve), the Henrik case | [1.1.168](tutor-role-explore-or-solve.md) |
| Teachers compare roles, not only approaches | [1.1.166](tutor-comparison-view.md) |
| "Stuck" raising false alarms | [1.1.161](live-status-counts-workbench-work.md), released; the wording itself is M8 below |
| Tutor proactive / interrupting | [1.1.162](tutor-interjects.md) |
| Tutor points at the screen | [1.1.156](tutor-points-at-the-screen.md) |
| Stale "unreleased" statuses in `lesson-opening-what-do-i-do.md` and `in-app-sim-authoring.md` | corrected in `47d8602a` |

## M1 — Look at the student views in a browser (P1, ~0.25d)

Nobody has seen the two views rendered. Everything in `9ab7424d` is checked by
tests (`studentView.layout.test.tsx`, the chat-page characterization tests,
`test_activity_student_view.py`) and by `make smoke-student-view`, which reads
the setting back over HTTP. Neither shows whether the layout looks right.

Use `aitana-frontend-verify` (Chrome) on dev, not Obscura. Set up the class and
activities with `scripts/smoke-student-view.sh` as a model; that script deletes
its activities at the end, so create two that stay. Check:

- **Arbejdet først** at **1470×800**, the most common student viewport on prod
  (`make screen-sizes ENV=prod`), and at 1280×720:
  - The workspace is on the left at about 65% width.
  - Dragging the divider right makes the workspace wider.
  - Hiding the chat and showing it again works from the right edge.
  - The ratio survives a reload, kept separately from the chat-first ratio.
- **Arbejdet først** at **390×844** (a phone): the work tab opens first. If the
  student picks the chat tab and reloads, the chat tab stays.
- **Billede og tutor** at 1470×800 and 390×844:
  - The big button sits above the composer.
  - Two staged photos both show large, can be enlarged by tapping, and can be
    removed with a 44px target.
  - The button greys out at the image cap.
  - On a concept-dialogue activity a photo is sent and the tutor describes it.
- **Teacher**: the "Elevvisning" cards in the editor's Setup section. After the
  UI sweep moved the editor, check the picker is still there and still saves.
  Its schematics must be readable at 1280 wide.

**Done when:** a screenshot of each of the above is attached to this doc's addendum, and anything broken is fixed (with a test) or filed here.

## M2 — One ⋯ menu for the student's extra controls (P2, ~1d)

Board A of the mockups moved the language switch, read-aloud and the notation
symbols into one ⋯ menu, so a student sees fewer controls before typing. This
was in the agreed A+D scope and was left out of `9ab7424d` as "its own change".

- Inventory every control in the student chat header and composer on today's
  `page.tsx`. About 12 were visible before the student typed on 3 Nov.
- Gather language, read-aloud and symbols into one menu, labelled with an icon
  and a word (`ui-simplify` rules). Leave send, photo and "Tilkald lærer" where
  they are.
- Every view gets the menu. Nothing is removed, only moved.
- Copy in `messages/{da,en}/chat.json`. Run `make check-i18n`, and check the
  44px touch targets at phone width.
- Run `ui-guidelines-check` on the diff.

**Not in this milestone:** the teacher-side switches from the mockup's "Teacher
picks" board, where each view has its own defaults for tutor visible, language
switch, read-aloud, symbols and raise hand. That is a per-activity config change
with its own save-payload test (the full-overwrite footgun), and it should follow
once M1 and the schools say which defaults matter.

**Done when:** the student page shows one ⋯ menu holding those three controls in every view, with tests for the menu, and M1's screenshots are retaken.

## M3 — Views B and C (P3, ~2d) — ⚠️ needs M's decision

The mockups also drew two views that were not built:

- **B · Tutor on request.** The sim fills the screen, and the tutor opens from a
  "Spørg tutoren" tab. It opens by itself only after replying to something the
  students sent. This is for exploration, where the tutor shouldn't lead.
- **C · One step at a time.** The activity's parts become steps: only the
  current one is open, with a "Næste trin" button, and the tutor knows which
  step the group is on. This answers 5 Nov's "click so it progressively advances
  the exercise" and "the instructions were confusing".

The recommendation on 9 Nov, accepted with A+D, was *after the pilot*.

**The decision for M:** is either wanted now, given what the schools did with A and D?

- The `studentView` field on prod's Firestore `activities` shows which views
  teachers actually picked. `make upload-outcomes ENV=prod` shows whether
  photos now arrive.
- C overlaps with [1.1.168](tutor-role-explore-or-solve.md) (task kind) and the
  lesson opening (1.1.153). Read both before designing it.
- Each new view means adding `StudentView` on both sides
  (`backend/db/models/activity_config.py`, `frontend/src/lib/studentView.ts`).
  `parseStudentView` already maps an unknown value to `chat`, so an older client
  degrades safely.

## M4 — The template orange left in the student chat (P2, ~0.5d)

Found on 5 Nov: the student chat still uses the inherited Sunholo orange beside
KU red. The brand check never caught it because it only looks for stray reds.
As of 2026-12-10:

- `components/chat/BrandAvatar.tsx:7`: the avatar gradient.
- `components/chat/StreamingBubble.tsx:44,48,59`: name, bubble border, cursor.
- `components/chat/BotByline.tsx:48` and `components/chat/PinnedWelcome.tsx:122`: the tutor initials disc.
- `components/chat/ThinkingPanel.tsx:22,26,63`.
- `components/chat/ToolCallChip.tsx:39` and `components/chat/HumanToolUseCard.tsx:56`: the spinners.

Fix:

- Move each to the brand tokens (`bg-brand`, `text-brand`, `primary`, or
  `muted-foreground` for spinners).
- Widen `scripts/check-brand-literals.sh` to fail on `orange-*` on student
  surfaces as well.
- `amber-*` is semantic (warnings, busy notices, "call the teacher" pending) and
  stays. Allowlist it by name and reason, as the semantic reds already are.
- Dark mode needs the lightened brand (`brand-contrast.test.ts`).

**Done when:** `rg 'orange-[0-9]' frontend/src/components/chat frontend/src/app/chat` returns nothing, and `make check-brand-literals` fails on a planted `orange-500`.

## M5 — Photos are re-sent with every chat turn (P2, ~0.75d)

Seen in the 3 Nov prod logs: a student's photo rides `UserMessage.content` as an
`ImageInputContent` and is replayed from session history on every later turn
(1.1.7; see the comment near the document injector in `backend/adk/agent.py`).
One group's request bodies grew 0.8 → 1.7 → 2.5 MB over three photos. A long
session with many photos will reach Cloud Run's **32 MB request limit**, and
then every message in that session fails, not only the one with the photo. It
also pays for the same image tokens on every turn, now on the smart tier
(1.1.142).

The photo view (`9ab7424d`) invites more photos per session, which makes this
more likely.

**M5a, measure first (~0.25d).** Use the BigQuery chat logs and Cloud Run
request sizes on prod since v0.1.107:

- the largest request body seen;
- the most photos in one session;
- the input-token share that is replayed images.

If nothing is near 32 MB, record the numbers here and stop at M5b's design.

**M5b, keep only recent image bytes (~0.5d).** In the request projection only,
never in the stored history, keep the bytes of the newest N images. Replace
older ones with a text placeholder such as `[photo sent earlier: <the tutor's
own description of it>]`.

- **⚠️ Decision for M:** the value of N. The tutor losing sight of an earlier
  drawing is a pedagogy change. Recommend N = 2.
- Test that a session with 10 photos stays under a fixed byte budget, and that
  the latest photo is still seen.

**Done when:** M5a's numbers are recorded, and either M5b ships with its test or the doc says why it isn't needed.

## M6 — Upstream pieces to bring down (P3, ~1.5d)

Reviewed against `platform-source` on 5 Nov. Each is a per-file port with
review, never a merge (see CLAUDE.md "Upstream tracking"). Do not take
upstream's `globals.css` or `tailwind.config.ts`: they carry the Sunholo theme.

1. **"Answer cut off — Retry answer"** (~0.25d). When a model error lands
   mid-answer, say it was cut off and offer a retry, instead of the misleading
   "unavailable". Upstream's `ChatMessageList` has diverged about 400 lines each
   way, so port this by hand.
2. **Upload stalled / cancel per file** (~0.5d). Upstream built it into
   `UploadDropZone`, which students don't use. Write it into the student upload
   paths (composer images, the solution box, workbench documents). The upload
   outcome beacon (`a8f31de1`) should record a stall as its own outcome.
3. **`fetchWithAuth` gives up after 60 s** (~0.5d). It was held back on 5 Nov
   because sim import legitimately takes about a minute. List the slow routes
   first (sim import, sim verify, rubric runs, insights). Give those a longer
   limit, or exempt them, before turning the default on.
4. **The `focus:` button action** (~0.25d), which switches the workbench to a
   named tab. Port it only as part of [1.1.156](tutor-points-at-the-screen.md);
   alone it has no caller, and `make check-client-api` would flag it.

Model waits and stalls in the Activity feed are left out: they belong with
workstream F's silent-failure guards and upstream item 50 in
`docs/upstream-feedback.md`.

**Done when:** items 1–3 are on dev with tests. Item 4 is listed in 1.1.156's scope.

## M7 — Port up what is still waiting (P3, several sessions)

From the 5 Nov reconcile, after #170 merged:

- **91 files changed on both sides** since the fork. Each needs a 3-way merge
  by hand; a whole-file copy would wipe out upstream's newer work (for example
  `documents/routes.py`). Re-run `make upstream-reconcile` for the current list.
- **Four guards that name AIPLA** need their KU-specific strings moved into
  config before they can go up:
  - `check-brand-literals.sh`
  - `deploy-status.sh`
  - `check-iam-posture.sh`
  - `tf.sh`

  The mechanism is generic; the literals are not.

- **Two December entries in [docs/upstream-feedback.md](../../../upstream-feedback.md)**
  (added 2026-12-08):
  - **53, the Agent Engine `sessionUser` role:** ported as
    [platform-source#243](https://github.com/sunholo-data/platform-source/pull/243),
    still **open** on 2026-12-10. Nothing to build here; it waits on review
    upstream. The upstream bootstrap SAs still lack the role, which is M's to raise.
  - **54, a sim's card moment erased by its next push** (`6b96c013`, in
    v0.1.119): **not ported.** Upstream's route has been re-architected, so this
    needs authoring against `compose_instruction_providers`, not a copy.

A loop can prepare these and open PRs on `platform-source` with `make port-up`.
**Merging there is M's call** (it feeds the public template and other forks).
Update `UPSTREAM_PINNED` in `.template-fork-target` and log each port in
`docs/upstream-feedback.md`.

**Done when:** the guard PR is open upstream with its CI green, and this doc records how many of the 91 remain.

## M8 — Small leftovers (P3, ~0.5d)

- *(The stale smart-tier sentence in `models.yaml` is [1.1.181](october-batch-loose-ends.md) M2; not repeated here.)*
- **The `tool_calls` view** (1.1.152 M1b). `create_tool_calls_view = false` is
  one value for all envs (`infrastructure/env/modules.tf:41`). As of 2026-12-10
  `aipla_tool_call` exists on **dev and prod but not test**, so flipping the
  shared flag would fail test's apply.
  - Make it a per-env variable in `envs/<env>.tfvars`: true for dev and prod.
  - `make tf-plan ENV=prod`.
  - The prod apply is M's (`make tf-apply ENV=prod GO=1`).
- **Billardbord's author.** `frontend/content/project/teacher-faq{,.da}.md`
  names a teacher-built sim. Check the credited author against the sim's record
  in Firestore before the FAQ's next review.
- **"Stuck" wording — ⚠️ M picks the words.** 1.1.161 fixed *when* the label
  fires, but it still reads `stuck` / `sidder fast`
  (`frontend/messages/{da,en}/teacher-classes.json:514`). On 5 Nov the teachers'
  objection was that the word claims a cause the signal cannot know. Suggested:
  *"stille i N min"* / *"quiet for N min"*. Change the copy only once M has
  chosen.

## Not for a loop

- **A real "stuck" signal**: the same question asked several ways, or the tutor
  deflecting in a loop (26 Oct). This needs a design of its own once
  [1.1.163](live-group-synopsis.md) has run in a few lessons, because the
  synopsis may already answer "what is this group stuck on".
- **Review the Bohr activity with Jesper**: instructions, the tutor's role, and
  worksheet vs sim. This needs Jesper. His practice sims are in the repo root
  (`656f4be9`); moving them into the sim library goes through `mcp-app-artefact`.
- *(Shared-library delete offered to every teacher is [1.1.182](ui-sweep-leftovers.md) D1; not repeated here.)*
- **Parked research ideas from 5 Nov**, which were never agreed as work:
  - pop-up surveys on a student action (experience sampling);
  - sims that are wrong on purpose for students to critique (this clashes with
    the tutors' "never wrong on purpose" rule, so it needs JB/AR);
  - sims built by students;
  - activities in a chain;
  - lining audio up with chat actions (partly served by 1.1.163 reading the
    transcript).

  Each needs a design doc before any loop touches it.
- **Questions only people can answer**: Google's terms for the head of
  department, and the classroom-dynamics questions for the teacher interview
  guide.
- **Obsolete**: the v0.1.106 Teams release notes draft (superseded by later
  releases; use `make release-notes`), and the Microsoft sign-in stopgap
  (superseded by the OIDC work, `daba17ed` onward).
