# The class page stops shifting under the pointer on every live poll

**Status**: **PROPOSED 2026-12-10** — **1.1.175**. Nothing built. The cause is a hypothesis that fits the code and the prod logs, but nobody has reproduced it yet
**Priority**: **P3**. It's cosmetic, but it happens during a live lesson, the one time the teacher is watching that page
**Estimated**: **~0.5d** (M0 reproduce ~0.15d · M1 fix + test ~0.25d · M2 browser check ~0.1d)
**Scope**: Frontend only: `frontend/src/app/teacher/classes/[id]/_GroupsTable.tsx`, `page.tsx` (the Lesson tab), `_LiveClassView.tsx` (`RaisedHands`, `LiveSummary`). No backend, no copy change
**Dependencies**: none. Touches the same table as [1.1.161](live-status-counts-workbench-work.md) and [1.1.163](live-group-synopsis.md); rebase on whatever they last changed
**Source**: M's report on 2026-11-20 against prod: *"when I mouse over things on production, my mouse pointer flashes between arrow and select … seem to be lots of things loading perhaps?"*
**Created**: 2026-12-10

## What the logs showed (2026-11-20)

- No deploy, no client errors, no 5xx.
- Two live lessons were running. One teacher's class page made 550 `/live`
  polls in 95 minutes, which is the 10 s poll (`useLiveClass`,
  `_LiveClassView.tsx:47`, `pollMs = 10_000`) working as designed.

So the network activity was expected. What changes is the layout.

## The likely cause

On every poll:

- **The groups table sizes its columns to fit their content.**
  `_GroupsTable.tsx:201` is `w-full min-w-[44rem]` with no `table-fixed` and no
  column widths. The status chip ("Quiet 3 min" → "Active") and last-active text
  ("40 s ago" → "1 min ago") change length, so the browser re-sizes every
  column and the **Copy link / Report / ⋯** buttons in the right-hand column
  move a few pixels.
- **Raised hands and the class summary appear and disappear above the table**
  (`page.tsx:477-478`, `RaisedHands` and `LiveSummary`). Each one pushes the whole
  table up or down as students raise hands and the teacher acknowledges them.

When the layout moves under a still pointer, Chrome re-checks what is under it.
If a button slides in and out from under the pointer, the cursor flips between
the hand and the arrow. It stops when the lesson goes quiet, which matches
"it's gone now".

## Milestones

| M | What | Est | Done when |
|---|---|---|---|
| **M0** | Reproduce on dev as the test teacher: a class with 3+ groups joined from their join links (separate browser profiles or incognito windows) and chatting, the Lesson tab open, the pointer held over a row's Report link across several polls. Record whether the cursor flips, and which of the two causes moves the button (DevTools → Rendering → Layout Shift Regions) | ~0.15d | the cause confirmed or ruled out, written here. **If ruled out, stop and report**: don't ship M1 on an unconfirmed cause |
| **M1** | `table-fixed` with explicit widths for the code, status, last-active, messages and actions columns (names flexes); `tabular-nums` on the time and count cells. Give `RaisedHands` + `LiveSummary` a reserved region whose height does not change when they empty, or render them in a slot that overlays rather than pushes | ~0.25d | a test asserts the table carries `table-fixed` and the actions column a fixed width; existing `_GroupsTable` tests pass |
| **M2** | Browser check at ~700 px and ~1280 px wide: no horizontal jump of the actions column across 3 polls with changing status; the table does not move vertically when a hand is raised and acknowledged | ~0.1d | screenshots before and after in this doc |

**Watch:** the table is `min-w-[44rem]` inside `overflow-x-auto` for small screens.
Fixed widths must still fit at 700 px (`make screen-sizes ENV=prod` shows what
teachers actually use).
