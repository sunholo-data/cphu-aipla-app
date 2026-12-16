# The teacher's live status counts work in the workbench, not only chat

**Status**: **M1–M4 RELEASED** — built 2026-11-26, first tagged in v0.1.114, in v0.1.118 (test + prod). See [Addendum 2026-12-08](#addendum-2026-12-08--released). **2026-12-10 follow-up (Tørring Gym):** `recording_routes.py` does not yet call `touch_work(user.group_id, "recording")`, so active audio recording/discussion still does not register in the live status chip — **1.1.161**
**Last Updated**: 2026-12-10
**Priority**: **P1**. Today the label is wrong in the direction that costs the most: it can send the teacher to the group that is working hardest. It is also the trigger [1.1.162](tutor-interjects.md) would build on, so it has to be right first
**Estimated**: **~1.5d** (M0 evidence ~0.25d · M1 one "last work" stamp ~0.5d · M2 signals read it ~0.25d · M3 teacher copy ~0.25d · M4 tests ~0.25d)
**Scope**: Backend: `db/group_sessions.py` (one stamp beside lock, pulse and presence), the four `protocols/*_progress_routes.py` writers plus `iframe_context_routes.py` (stamp on write), `analytics/live_class.py` (read it), `protocols/classes_routes.py:828` (unchanged call). Frontend: `app/teacher/classes/[id]/_GroupsTable.tsx` (status chip), `frontend/messages/{da,en}/` (copy). No new collection
**Dependencies**: [1.1.31 teacher-analytics-framework](../v1.1.0-feedback/teacher-analytics-framework.md) (**shipped**, the live signals) · [1.1.53 group-shared-session-sync](../v1.1.0-feedback/group-shared-session-sync.md) (**shipped**, the `group_sessions` doc and presence)
**Source**: [notes-2026-11-23-session-feedback.md](../../../notes-2026-11-23-session-feedback.md), point 2: *"does the student active/nonactive work when they are in the workbench or is it just chat?"*

## Problem

`analytics/live_class.py` derives every group's live label from the chat-session
index alone (`last_message_at`, `turn_count`):

| Label | Rule today |
|---|---|
| *active* | last **chat turn** under 5 min ago |
| *stuck* | at least 2 turns, then 6–30 min with no new **turn** |
| dropped from the live view | 90 min with no **turn** |

A group filling a measurement table, writing a conclusion or running a sim
without talking to the tutor shows as *quiet* after 5 minutes, and as *stuck*
after 6. The teacher is pointed at the group that needs them least, and the
groups that are actually stuck are buried among false alarms.

## Findings

### F1. The evidence of work is already written, in five places

| Signal | Where it lands today | Timestamp |
|---|---|---|
| Table edit | `db/table_progress.py` | `updatedAt` |
| Writing | `db/writing_progress.py` | `updatedAt` |
| Checklist mark | `db/checklist_progress.py` | `updatedAt` |
| Concept-map node | `db/concept_progress.py` | `updatedAt` |
| Sim event | `POST /sessions/{id}/iframe-context` → ADK session state, plus the sim ledger (1.1.155) | push time |

Reading all five per group on every teacher poll would be 5×N Firestore reads in
an `async def`, which is the *Blocking I/O* footgun. It is cheaper to stamp
once on write.

### F2. "Page open" is already known, separately

`touch_presence` (`db/group_sessions.py:400`) heartbeats every ~2.5 s while a
student tab is visible, with a 15 s window. It only feeds the "a classmate is
asking…" banner today. It answers a different question from work: a page open
and untouched for ten minutes is its own state, and teachers would want to see
it.

## Decision

**One stamp, written where the work is written, read where the label is
computed.**

- `group_sessions/{group, activity}` (already the one doc for lock, pulse,
  pointer and presence) gains `lastWorkAt` and `lastWorkKind`
  (`chat | table | writing | checklist | concept_map | sim`).
- Each writer in F1 stamps it as a merge write. It is throttled to one write
  per group per ~20 s in-process, so a fast typist doesn't double the write rate.
- `compute_group_signals` takes `last = max(last chat turn, lastWorkAt)` and
  carries `lastWorkKind` through, so the chip can say *where*.
- Presence adds one state: page open, no work for over 5 min.

Group level only, no per-student data (ADR-001). The kind is a surface name,
never content.

### The labels after the change

| Label | Rule |
|---|---|
| *Working — in the table* (or sim, writing…) | last work under 5 min ago, and it was not chat |
| *Talking to the tutor* | last work under 5 min ago, and it was chat |
| *Page open, nothing for N min* | presence fresh, last work over 5 min ago |
| *Quiet* | no presence and no work for over 5 min |
| *Stuck?* | was working (≥2 units of work), then 6–30 min with **no work of any kind**, presence fresh |

*Stuck* now needs the page to be open. A group that closed the laptop is
*quiet*, not stuck.

## What was built (2026-11-26)

**One deviation from the decision above.** The stamp lives on a new per-GROUP
doc, `group_work/{code}`, not on the per-(group, activity) `group_sessions`
doc:
- The live view shows one row per group, so the reader needs one doc per row
  and never has to work out which activity is current.
- Every writer knows the group from the student's token, but not every writer
  knows the activity.
- The group-level id in `group_sessions` is already the legacy session pointer,
  and writing work stamps into it would have mixed two meanings in one doc.
- The collection is backend-only (the Admin SDK); no Firestore rule change is
  needed, since clients are denied by default.

What was built:

- **M1** `backend/db/group_work.py`: `touch_work(code, kind)` and
  `touch_seen(code)`, both throttled to one write per group per field per 20 s
  in-process, and neither ever raises.
  - **Writers:** table save, writing save, checklist tick, and the iframe-context
    push (sim / table / writing / document, via `kind_for_server`; `progress` is
    the tutor's and is skipped).
  - **Page open:** the pulse poll (~2.5 s while a student tab is visible) calls
    `touch_seen`.
  - **Concept map:** the only write route is the teacher's, so there is no
    student stamp for it yet.
- **M2** `compute_group_signals`:
  - `last = max(last chat turn, lastWorkAt)` also decides the 90-min live window;
  - `last_work_kind` says where;
  - `page_open` is a tab seen in the last 60 s;
  - *stuck* needs `page_open is not False`, and work alone (no chat) counts as
    having worked;
  - if the stamps cannot be read, `page_open` is None and the chat-only rule
    applies.

  The `/live` route now runs it off the event loop (it is polled every 10 s).
- **M3** status chip: *Active · in the table / in the simulation / writing / …*,
  *Page open · nothing for N min*, and the *stuck* tooltip now says *nothing in
  the chat or the workbench*. DA and EN.
- **M4** tests:
  - `test_live_class.py` (the table-only group that read *stuck* before);
  - `test_group_work.py`;
  - a real-token save through the real dispatcher stamps the work
    (`test_dual_auth_rejection.py`);
  - `/live` and `/recent` off the loop (`test_blocking_queries_off_the_loop.py`).

## Milestones

### M0 — evidence (**done 2026-11-24**)

Prod, class `f2b1419f2e54`, 23 November, the 5 student groups (the teacher's
preview groups and an all-day test group excluded). For every minute with at
least one workbench event, how long since that group's last student turn:

| | Minutes |
|---|---|
| Minutes with workbench activity | **129** |
| …in which the chat-only rule showed *quiet* (≥5 min since a turn) | **21** |
| …in which it showed *stuck* (≥2 turns, 6–30 min since a turn) | **16** |

About **one working minute in six was mislabelled**, and every one of them was
a group working in a sim (all workbench events that day were `bohr-spektrum` or
`li-ion-batteri` pushes). The numbers are approximate: minute buckets, and
student turns rather than the index's `last_message_at`, which also moves on
tutor turns, a few seconds later.

```sql
WITH chat AS (SELECT group_id, ts FROM chat_logs.chat_turns
              WHERE DATE(ts) = '2026-11-23' AND class_id = 'f2b1419f2e54' AND role = 'student'),
wb AS (SELECT DISTINCT group_id, TIMESTAMP_TRUNC(ts, MINUTE) AS m FROM chat_logs.workbench_events
       WHERE DATE(ts) = '2026-11-23' AND class_id = 'f2b1419f2e54'),
j AS (SELECT wb.group_id, wb.m,
        (SELECT MAX(c.ts) FROM chat c WHERE c.group_id = wb.group_id
           AND c.ts <= TIMESTAMP_ADD(wb.m, INTERVAL 59 SECOND)) AS last_chat,
        (SELECT COUNT(*) FROM chat c WHERE c.group_id = wb.group_id AND c.ts <= wb.m) AS prior_turns
      FROM wb)
SELECT group_id, COUNT(*) AS minutes_working,
  COUNTIF(last_chat IS NULL OR TIMESTAMP_DIFF(m, last_chat, SECOND) >= 300) AS shown_quiet,
  COUNTIF(prior_turns >= 2 AND TIMESTAMP_DIFF(m, last_chat, SECOND) BETWEEN 360 AND 1800) AS shown_stuck
FROM j GROUP BY 1
```

### M1 — the stamp (~0.5d)

`touch_work(group_id, activity_id, kind)` in `db/group_sessions.py`, called by
the four progress writers, the iframe-context route and the chat-turn commit.
Throttled, never raises (a failed stamp must not fail the student's write).

### M2 — signals read it (~0.25d)

`compute_group_signals` reads the group's `group_sessions` docs in one batch,
off the event loop. `LiveGroupSignal` gains `last_work_kind` and `page_open`.
The thresholds stay where they are.

### M3 — the teacher sees where (~0.25d)

The status chip in `_GroupsTable.tsx` says where, in `da` and `en` copy through
`useT`. Status text goes in the copy object, never inline (`make check-i18n`).

### M4 — tests

- A group that only edits the table for 8 minutes reads *Working — in the
  table*, not *stuck*. **This is the test that fails today.**
- A group with presence and no work for 10 minutes reads *Page open*.
- A group with no presence and no work is never *stuck*.
- The stamp is throttled, and a stamp failure leaves the progress write intact.
- `test_blocking_queries_off_the_loop.py` covers the new read.

## What this does not do

- No new per-student signal, and no keystroke-level tracking. "Work" is what
  the existing stores already persist.
- It does not change what the **tutor** sees. Workbench state already reaches
  the tutor's context (`adk/element_state.py`), including empty elements.
- It does not make *stuck* trigger anything. That is
  [1.1.162](tutor-interjects.md)'s question.

## Addendum 2026-12-08 — released

Checked in git: `fe3c1fce` (M1–M4) was first tagged in **v0.1.114** (2026-11-26) and
is in **v0.1.118**, which is live on test and prod (2026-11-30).

**Not checked:** a real lesson on prod since the release, read the way M0 read the
23 November one. The M0 query (minutes mislabelled *quiet* or *stuck* while the group
worked in the workbench) is the re-measure. One gap stays as built: the concept map
has no student write route, so it gives no work stamp.
