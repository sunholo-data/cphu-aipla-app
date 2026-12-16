# Many devices on one group code — the tutor reads a conversation nobody can see

**Status:** **M1–M3 RELEASED to test + prod** (`v0.1.82` / `v0.1.86`, checked 2026-12-10; built 2026-10-05) — **1.1.145**. M1, M2, M3 and the shared-conversation prompt line shipped; **M4 not started (gated on JB)**; **M5 not started (threshold is M's call)**. See [Implementation notes](#implementation-notes-2026-10-05).
**Priority:** **P1** for M0–M2 (a teacher-visible correctness gap on prod, and it corrupts what the logs mean) · **P2** for M3–M5
**Estimated:** ~2.5–3d phased (M0 evidence ~0.25d · M1 server-authoritative session per (group, activity) ~0.75d · M2 every device renders the shared transcript ~0.75d · M3 bind a session to its activity ~0.5d · M4 device *count* on the log row ~0.25d · M5 crowded-code hint for teachers ~0.25d)
**Scope:** Backend: `db/group_sessions.py`, `protocols/session_bootstrap_routes.py`, `auth/group_routes.py`, `db/chat_sessions.py`, `skills/skill_processor.py`, `observability/chat_log.py` + `infrastructure/modules/chat-logs/views.tf`. Frontend: `app/chat/[...path]/page.tsx`, `hooks/useSessionMessages.ts`, `hooks/useGroupPulse.ts`, `hooks/useStableThreadId.ts`, `components/chat/ChatMessageList.tsx`
**Dependencies:** [1.1.53 group-shared-session-sync](group-shared-session-sync.md) (**shipped**; this revisits its M1 "watcher" rule); [session-persistence](../v1.0.0-pilot/implemented/session-persistence.md) (**shipped**, the 1.F group→session pointer); ADR-001 ([snapshot](../_scoping-snapshot/architecture.qmd#adr-001-student-identity-no-auth-anonymous-group-ids)); [1.1.88 group-shared-table](group-shared-table.md) open question 1 (isolated mode) and [21 Aug triage](teacher-feedback-2026-08-21-triage.md) item 27 (individual codes), both **not** decided here. Un-gated
**Created:** 2026-10-05
**Source:** Teacher seminar 2026-10-05, [notes-2026-10-05.md](../../../notes-2026-10-05.md)

## Problem Statement

At Daniel's teacher seminar on prod, several participants typed the **same group
code**. M's notes, verbatim:

> *"Shared groupIDs share chat history are influencing answers? But we don't see it."*
> *"They were using the same group id but different activities and seeing shared chat in history?"*

Two observations: (1) the tutor's answers seemed shaped by turns the reader could not
see; (2) someone saw chat in their history that was not theirs.

### What the code does (verified)

**Identity.** A group code maps to exactly one synthetic uid, `anon-<code without
hyphens>`, for every device that joins
([`group_id_auth.py:325-339`](../../../../backend/auth/group_id_auth.py#L325-L339),
used at [:768](../../../../backend/auth/group_id_auth.py#L768)). This is deliberate
(2026-06-13): ADK sessions are keyed `(app, user_id, session_id)`, so a shared group
conversation needs a shared uid. The turn runs under that uid
([`skill_processor.py:351`](../../../../backend/skills/skill_processor.py#L351)). The
backend therefore **cannot tell two devices apart**, and every session the group ever
opened is readable and writable by every device holding the code.

**Which session a device uses.** This is decided **on the client**, by a race:

1. On mount, `useStableThreadId` mints a fresh UUID unless `?session=` is already set
   ([`useStableThreadId.ts:30-35`](../../../../frontend/src/hooks/useStableThreadId.ts#L30-L35)).
2. That UUID is bootstrapped **immediately**
   ([`page.tsx:704-719`](../../../../frontend/src/app/chat/[...path]/page.tsx#L704-L719)),
   which calls `set_active_session_for_group(group, sid, activity_id)`
   ([`session_bootstrap_routes.py:121-122`](../../../../backend/protocols/session_bootstrap_routes.py#L121-L122)).
   That write is **first-wins**: a later device's UUID is silently not registered
   ([`group_sessions.py:100-140`](../../../../backend/db/group_sessions.py#L100-L140)).
3. In parallel, the page asks `GET /api/auth/group/active-session?activityId=` and, if
   it returns an id and no `?session=` is in the URL yet, switches to it
   ([`page.tsx:269-296`](../../../../frontend/src/app/chat/[...path]/page.tsx#L269-L296);
   route at [`group_routes.py:404-424`](../../../../backend/auth/group_routes.py#L404-L424)).

If several devices open the same activity at the same moment — exactly what a seminar
does — step 3 returns `null` for all but the lucky ones. Each loser keeps its own UUID,
chats on a **private session no one else watches**, and is not the registered pointer.
On its next reload, step 3 returns the **winner's** session: the student's own
conversation is gone and someone else's is on screen.

**Per-activity scoping exists, but only for `act-…` ids.** The pointer doc is
`group_sessions/{group}:{activity}` ([`group_sessions.py:52-57`](../../../../backend/db/group_sessions.py#L52-L57)),
and all four per-group progress stores (checklist, concept, writing, table) are keyed
`{group}:{activity}` too (`_doc_id` in each of `db/{checklist,concept,writing,table}_progress.py`).
But the turn-lock and the pulse revision are keyed by `activity_id` **only when it starts
with `act-`** ([`useSkillAgent.ts:730-731`](../../../../frontend/src/hooks/useSkillAgent.ts#L730-L731),
[`page.tsx:778`](../../../../frontend/src/app/chat/[...path]/page.tsx#L778)); a legacy
lesson (synthetic activity, `activityId == skillId`) uses the **group-level** doc
`group_sessions/{group}`, shared by every legacy lesson of the group
([`skill_processor.py:217-246`](../../../../backend/skills/skill_processor.py#L217-L246)).
For those chats the join response's **group-level** `resumedSessionId`
([`group_routes.py:222`](../../../../backend/auth/group_routes.py#L222), [:255](../../../../backend/auth/group_routes.py#L255))
is also used as a fast-path resume
([`page.tsx:242-247`](../../../../frontend/src/app/chat/[...path]/page.tsx#L242-L247)).
And nothing server-side binds a session to an activity: `ChatSessionIndex` stores
`skillId`, not `activityId`
([`chat_sessions.py:37-57`](../../../../backend/db/chat_sessions.py#L37-L57)), and the turn
path accepts any `threadId` the group owns.

**What the model sees vs what the student sees.**

| | Model (ADK session) | Student's screen |
|---|---|---|
| Turns from other devices on the same session | **All of them** — they are events in the session | Only those present when history was fetched at mount |
| After this device has sent one message | All of them | **No more refetches** — `watcherRevision = messages.length === 0 ? groupRevision : 0` ([`page.tsx:784-790`](../../../../frontend/src/app/chat/[...path]/page.tsx#L784-L790)) |
| Workbench pushes / trust cards from other devices | All of them | Only via the same (now disabled) refetch |
| Turns from *other* sessions / activities | **None** found — see below | None, except by the resume swap above |

The 1.1.53 doc named this exact defect — *"Ghost context ... the tutor references a
message that isn't on B's screen"* — and said live sync "directly kills" it. M1 then
shipped live sync **for pure watchers only**, because restored history and the live
block render un-deduplicated. The moment a student speaks, the ghost-context bug is back.

**Students do not see a session list.** The sidebar with `SkillSessionPanel` /
`DocumentHistoryPanel` renders only when `showDocumentUI = !isAnonymousGroupAuthMode()`
([`page.tsx:443`](../../../../frontend/src/app/chat/[...path]/page.tsx#L443), [:1219-1230](../../../../frontend/src/app/chat/[...path]/page.tsx#L1219-L1230)).
So "history" in M's note must be the **transcript in the chat pane** — the resumed or
shared session — not a list. (A teacher on Firebase auth does get the list, filtered by
`ownerUid == caller` and skill, [`skills/routes.py:325-348`](../../../../backend/skills/routes.py#L325-L348).)

**Cross-session channels that are closed (verified).** ADK memory tools default off and
no code writes to the memory bank ([`agent.py:470-487`](../../../../backend/adk/agent.py#L470-L487));
no shipped template opts in (`grep "memory: true" backend/skills/templates` is empty).
No turn writes `user:`-scoped ADK state. Compaction summarises events within one
session only. Progress stores are per `(group, activity)`.

## Root cause

**Verified in code**

- **V1 — ghost context within one activity.** Every device on a code shares one ADK
  session per activity by design, but a device that has sent anything stops receiving
  groupmates' turns. The tutor answers against the full shared transcript; the student
  sees a partial one. This alone explains *"influencing answers, but we don't see it"*.
- **V2 — divergent sessions under a simultaneous join.** Session choice is a client race
  with a first-wins server pointer. Simultaneous openers each get a private session;
  on reload they are moved onto the winner's. This explains *"seeing shared chat in
  history"* for a student who never saw it before.
- **V3 — legacy lessons are not activity-scoped for lock, pulse or join-time resume.**
  Two legacy lessons on one code share a turn-lock ("a groupmate is answering" on a
  different lesson) and a revision counter.
- **V4 — the log cannot separate people on one code.** `chat_turns` has no device
  dimension, by ADR-001 design. A code used by eight people is recorded as one group.

**Hypotheses needing log confirmation (M0)**

- **H1** — participants were on the *same* `act-…` activity (V1/V2), and "different
  activities" was a misreading. Confirm: activities per group on 10-05.
- **H2** — some devices diverged (V2). Confirm: `>1` session per `(group, activity)` on 10-05.
- **H3** — the code was a legacy lesson or a pre-ALS-1 code whose group-level pointer
  `group_sessions/{group}` still held a `session_id`; the join-time fast path then
  resumed **another lesson's** session (V3). This is the only verified route by which
  one activity's chat can appear in another's pane. Confirm: `activity_id` not
  `act-…` on that group's rows, or a session logged under two skills/activities.
- **H4** — someone shared a URL carrying `?session=` (projector, chat message). Any
  device with the code would then join that exact session regardless of activity.
  Confirm: one `session_id` with rows under two `activity_id`s.

Side observation, out of scope: `app:resumed_session` / `app:docs_loaded`
([`skill_processor.py:366-368`](../../../../backend/skills/skill_processor.py#L366-L368),
[`callbacks/document.py:24-28`](../../../../backend/adk/callbacks/document.py#L24-L28)) use
ADK's **app-scoped** prefix, which in ADK semantics is shared across all users. Whether
`VertexAiSessionService` honours that scope is unverified; check separately, not here.


## M0 results — prod, read 2026-10-05 evening

One seminar class (*Fysik C – Energi*, owner AR), nine codes, seven activities, 11:23–12:02.

- **H1 holds.** Every `(group, activity)` pair had exactly one session; no session spans two
  activities (H4: zero rows). "Different activities" in the note was groups moving between the
  class's seven activities, each with its own conversation.
- **H2 happened once** (`brave-grove-12`, two sessions on *Mekanisk energi*, 13:38 and 13:39).
- **V1 is the seminar.** `kind-kettle-86` on *Den hoppende bold*: **61 student turns in one
  session** from several people typing seconds apart (11:33:42, :49, :54, :59), talking *about*
  each other — *"Lone er håbløs"*, *"Venter lige på hun svarer dig, så jeg kan se det"*, *"Hvor
  kan jeg se det som de andre har lavet?"*, *"Hvorfor laver de andre i gruppen ikke noget?"*.
  They could see one another were there (the pulse and the composer lock work) but not what was
  said — exactly the `watcherRevision` gap above.
- **The tutor denied it.** Asked *"har du koblet svar fra andre i gruppen ind i din samtale med
  mig?"*, it answered *"Nej, jeg kan kun se det, du og din arbejdsflade bidrager med her"* —
  false: it was answering from all of them. **Add to M-tests:** the tutor's prompt must say the
  conversation is shared by the group when `devices_present > 1`, so it can answer that
  question truthfully.
- **The turn-lock rejected messages.** 7 `409`s on `/stream` during the seminar, **6 on that
  one session** (09:29–09:48 UTC). The soft queue holds a message composed *while the lock is
  visible*; a send that races the pulse is refused. A student whose message bounces and who
  cannot see the reply that beat it has no way to understand what happened.
- **It was the intended design, not misuse.** The teacher's own uploaded instructions (*Prompt
  for Energi*, see 1.1.151 F1) describe *"en parret elevsamtale"* — pairs sharing one code. So
  the shared-code path is the main path for this teacher, not an edge.

**Answer to M's question, 2026-10-05:** not a sync outage — a **latent design gap**. 1.1.53 M1
shipped live sync for *pure watchers only* (`ea08d147`), because restored history and the live
stream render un-deduplicated; the moment a student sends one message, their device stops
refetching. The pulse kept working, which is why presence was visible and content was not.
M2 of this doc (every device keeps syncing, other devices' turns labelled) is the fix.

## Decisions

**D1 — keep one conversation per (group, activity).** Options:

| Option | For | Against |
|---|---|---|
| a. Per-device sub-identity (each device its own session) | Removes shared context entirely; a seminar of 8 on one code behaves | Reverses 1.1.53 and session-persistence ("same code resumes the same session", three students on one phone moving devices); a persisted device id is exactly what ADR-001 excludes ("not device identifiers"); splits one group's work across sessions in the data |
| b. Teacher-chosen isolated mode | Matches 1.1.88 open question 1 | A new product mode; belongs with item 27's ADR-001 revision |
| **c. Keep sharing, make it correct and visible** | Matches the product decision and ADR-001; fixes V1–V3 at their cause | Does not stop a misused code mixing people in the log — needs D3 |

**Recommendation: c.** a and b are a deliberate ADR-001 revision for M and JB, not a bug fix.

**D2 — the server decides the session, not the client.** `POST /api/auth/group/session`
(body `{activityId, skillId}`) returns the active session for `(group, activity)` or
creates it, in a Firestore transaction (create-if-absent). The chat page awaits it
before building the agent; no client-minted UUID for anonymous-group users. This
removes V2 by construction rather than narrowing the race.

**D3 — research data: record a count, not an identity.** Stamp each `chat_turns` row
with `devices_present` (the pulse presence count for that `(group, activity)` at turn
time, `touch_presence` in `group_sessions.py`). An integer is not a device identifier;
it lets a researcher exclude or flag multi-device sessions (`devices_present > 3` on a
code meant for one group). The ephemeral per-tab token itself stays out of the log.
**Needs JB's sign-off** as a change to what is collected.

## Milestones

**M0 — evidence (~0.25d, M runs it; prod reads are not done by the build agent).**

```sql
-- Q1: groups active on 10-05, with how many activities and sessions each.
SELECT group_id,
       COUNT(DISTINCT COALESCE(activity_id, skill_id)) AS activities,
       COUNT(DISTINCT session_id)                      AS sessions,
       COUNTIF(role = 'student')                       AS student_turns,
       MIN(ts) AS first_ts, MAX(ts) AS last_ts
FROM `aipla-prod-2026.chat_logs.chat_turns`
WHERE DATE(ts, 'Europe/Copenhagen') = '2026-10-05'
GROUP BY group_id ORDER BY sessions DESC;

-- Q2 (H2): divergence — more than one session for one (group, activity).
SELECT group_id, COALESCE(activity_id, skill_id) AS activity, skill_id,
       ARRAY_AGG(DISTINCT session_id) AS sessions,
       COUNT(DISTINCT session_id) AS n_sessions
FROM `aipla-prod-2026.chat_logs.chat_turns`
WHERE DATE(ts, 'Europe/Copenhagen') = '2026-10-05'
GROUP BY 1, 2, 3 HAVING n_sessions > 1;

-- Q3 (H3/H4): one session logged under more than one activity or skill.
SELECT session_id, group_id,
       ARRAY_AGG(DISTINCT COALESCE(activity_id, '(null)')) AS activities,
       ARRAY_AGG(DISTINCT skill_id) AS skills
FROM `aipla-prod-2026.chat_logs.chat_turns`
WHERE DATE(ts, 'Europe/Copenhagen') = '2026-10-05'
GROUP BY 1, 2
HAVING COUNT(DISTINCT COALESCE(activity_id, '(null)')) > 1 OR COUNT(DISTINCT skill_id) > 1;

-- Q4 (V1): the shared transcript, in order, for M to read for tutor turns that
-- answer something the asking device had not seen (bursts of student turns
-- seconds apart in one session are the multi-device signature).
SELECT ts, session_id, turn_index, role, SUBSTR(content, 1, 300) AS content,
       activity_id, tutor_id, revision, app_version,
       TIMESTAMP_DIFF(ts, LAG(ts) OVER (PARTITION BY session_id ORDER BY ts), SECOND) AS gap_s
FROM `aipla-prod-2026.chat_logs.chat_turns`
WHERE DATE(ts, 'Europe/Copenhagen') = '2026-10-05'
  AND group_id IN (/* the codes Q1 shows with the most turns */)
ORDER BY session_id, ts;
```

Cloud Logging (project `aipla-prod-2026`, 2026-10-05; the backend is a sidecar in
`aipla-v01-frontend` and logs to `textPayload` at INFO):

```
resource.type="cloud_run_revision" AND resource.labels.service_name="aipla-v01-frontend"
AND (textPayload:"group_auth: joined group=" OR textPayload:"session_bootstrap: created uid=anon-")
```

`joined ... session_n=N` gives joins per code per day; `session_bootstrap: created` per
`uid=anon-…` gives sessions *created* (including orphans that never got a turn, which
Q2 cannot see). 409s on `/api/skills/` stream calls (`turn_in_progress`) per code show
how contended a code was. Record findings in this doc before starting M1.

**M1 — server-authoritative session (~0.75d).** D2. `db/group_sessions.py` gains
`get_or_create_active_session(group, activity)` in a transaction; the new route uses it;
`page.tsx` awaits it for anonymous-group users and passes the id to
`useStableThreadId` as `initialSessionId`. The bootstrap's pointer write and the
join-time `resumedSessionId` fast path are removed for group users. "+ New
conversation" does not exist for students; a teacher reset (archive) is the only way
to a new session.

**M2 — every device renders the shared transcript (~0.75d).** Drop the
`messages.length === 0` gate. On a revision advance with no own turn in flight,
refetch `/messages` and render it as the transcript, folding this device's live block
into it by message id (fix the un-deduplicated render in `ChatMessageList`). Invariant:
within one pulse interval plus a fetch, every device on a session shows what
`GET /messages` returns — the same events the model reads. Label turns that arrived by
refetch rather than this device's own stream ("sent from another device in your
group"); this needs no identity, only "not mine".

**M3 — bind a session to its activity (~0.5d).** Store `activityId` on
`ChatSessionIndex` at creation; the turn path refuses (409/422) a `threadId` whose
index names a different activity. Key the lock, pulse and pointer for legacy lessons by
`skillId` instead of group-level, so no two lessons share a doc. Closes V3 and H4.

**M4 — `devices_present` on the log row (~0.25d, gated on JB).** D3: emitter field,
`views.tf` column, a researcher-page filter. NULL before the ship date means "not
recorded".

**M5 — crowded-code hint (~0.25d).** When presence exceeds a threshold (proposal: 4)
on one `(group, activity)`, the teacher class page shows "8 devices are on
`bold-kazoo-87`; mint more codes?" and the student footer already showing
`groupHere` says the tutor reads everyone's messages. No hard cap: a cap refuses a
student mid-lesson.

## Acceptance criteria

- [x] M0 queries run and their answers written into this doc, with H1–H4 each marked confirmed or refuted.
- [x] Two devices joining one code and opening one activity **within the same second** end up on the same `session_id` (M1) — `test_concurrent_calls_for_one_group_activity_return_one_id` (16 threads, one id, one creator).
- [x] After device A sends, device B's next tutor answer is never about a message B's screen does not show, within one pulse interval (M2) — `shared-transcript.test.tsx`; backend half in `test_shared_code_end_to_end.py`.
- [x] A turn posted with a `threadId` belonging to another activity of the same group is refused (M3) — 422 `session_activity_mismatch`.
- [x] Two legacy lessons on one code do not lock each other (M3).
- [ ] `devices_present` is populated on new prod rows, or M4 is recorded as declined by JB. **Open — JB.**
- [x] (added from M0) The tutor is told when the conversation is shared, so it answers *"can you see the others?"* truthfully.
- [x] (added from M0) A send refused by the turn-lock (409) is explained to the student and not lost.

## Implementation notes (2026-10-05)

Shipped on a worktree branch, one commit per milestone; not yet merged to `dev` or
deployed. Nothing was read from or written to any deployed environment.

**M1 — server-authoritative session (D2).**
- `db/firestore.py` gains `transact_document(collection, doc_id, fn)` — the data
  layer's only transaction, a single-document compare-and-set (real Firestore
  `@transactional`; LOCAL_MODE holds the in-memory store lock). Kept that narrow
  on purpose: it maps onto `SELECT … FOR UPDATE` for the on-prem adapter.
- `db/group_sessions.get_or_create_active_session(group, scope)` → `(id, created)`;
  merges into the existing doc so lock/revision/presence fields survive; an
  archived or expired pointer yields a new session.
- `POST /api/auth/group/session` (`auth/group_routes.py`, `get_current_user` via
  the dispatcher) returns `{sessionId, created}` and, on a create, makes the
  session index (stamped with its scope) and the ADK session — the job
  `/bootstrap` did. `/bootstrap` no longer writes the group pointer.
- Frontend: `useGroupSession` + `lib/groupSessionApi.resolveGroupSession`; the
  chat page waits for it (with retries, then a "try again" — no private-UUID
  fallback, which *was* V2). `useStableThreadId({ serverSessionId })` never mints
  for a group student; the URL follows the server's id (a stale `?session=` is
  replaced). The join-time `resumedSessionId` fast path and the
  `GET /active-session` adoption are gone from the chat page. The greet fires only
  on the open that created the session; `created: false` drives restore + banner.
- Left in place, deliberately: `GET /api/auth/group/active-session` and the join
  response's `resumedSessionId` field (no frontend caller now; removing an API
  field is a separate change). `set_active_session_for_group` stays for tests and
  tooling.

**M2 — every device renders the shared transcript.**
- The `messages.length === 0` gate is gone: every group device refetches
  `/messages` on a revision bump. The revision is *held* while this device's own
  turn streams and released when it ends (a refetch mid-turn would read a
  half-persisted turn).
- `components/chat/sharedTranscript.ts` folds this device's live messages into
  their persisted copies (same role + whitespace-insensitive text, small
  lookahead, never against history that predates this mount), so groupmates'
  turns interleave in true order and nothing renders twice; live bubbles keep
  their tool-call cards. `ChatMessageList` gets a `sharedTranscript` mode; restored
  trust cards that duplicate a live card are hidden by label.
- History ids are now positional (`hist-<n>`), so a refetch per groupmate turn
  does not remount every bubble.
- A user turn that arrived by refetch and is not this device's is labelled
  *"Sent from another device in your group"* (`ChatMessageList.fromGroupDevice`,
  da + en). Only user turns are labelled; no identity is involved.

**M3 — bind a session to its activity.** `ChatSessionIndex.activity_id`, set at
creation (route and the turn path's synchronous index write). A group turn whose
`threadId` index names a different scope is refused with **422**
`session_activity_mismatch` (not 409: the client reads 409 as "wait and resend").
Sessions created before M3 have no scope and are not checked. Legacy lessons are
keyed by `group_sessions.scope_key(activity_id, skill_id)` → `{group}:{skillId}` for
lock, revision, pulse and pointer — never the group-level doc.

**Shared-conversation prompt (from M0).** `adk/shared_conversation.py`: when the
live presence count (`count_present_devices`, read-only) on the turn's
`(group, scope)` is > 1, the instruction says the conversation is shared by that
many screens, that the tutor sees every student's messages and must say so if
asked, and must not attribute messages to individuals. Empty for one device and
for non-group callers (byte-identical prompt). The count is **prompt-only — it is
not written to `chat_turns`.**

**409 (turn-lock) refusal.** `useSkillAgent` recognises `HTTP 409`, takes the
refused bubble back out, sets no error, and returns the text as `turnRefused`. The
chat page queues it, shows *"Someone in your group reached the tutor just before
you…"*, and sends it once the revision advances (or after a 20 s backstop, for a
crashed holder whose lock expires server-side). Staged images on a refused send
are not re-queued (text only, like the existing soft queue).

**Not done here, by design:**
- **M4 / D3 — `devices_present` on `chat_turns`**: gated on JB's sign-off (a
  change to what research collects). Nothing writes a device count to the log.
- **M5 — crowded-code hint**: the threshold is M's decision (open question 2), and
  whether to tell students the tutor reads everyone (open question 4) is M's too.
- **D1 options a/b** (per-device identity, teacher-chosen isolated mode): ADR-001
  revision for M and JB.

**Tests.** `backend/tests/api_tests/test_group_session_get_or_create.py`,
`backend/tests/api_tests/test_shared_code_end_to_end.py` (two real `join_group`
tokens through the real dispatcher, no `dependency_overrides`; model stubbed),
`backend/tests/unit/test_group_sessions.py` (scope keys, legacy locks, presence
count); `frontend/src/app/chat/[...path]/__tests__/shared-transcript.test.tsx`,
`frontend/src/components/chat/__tests__/sharedTranscript.test.ts`,
`useStableThreadId.test.ts`, `useSkillAgent.test.tsx` (409), and the chat-page
characterization suite updated for the server-decided session.

## Tests

- `backend/tests/api_tests/test_group_session_get_or_create.py` — concurrent calls (threads) for one `(group, activity)` return one id; different activities return different ids; an archived pointer yields a new one.
- `backend/tests/api_tests/test_shared_code_end_to_end.py` — **the join test**: two REAL `join_group` calls on one code mint two tokens, both go through the REAL `auth` dispatcher, both resolve the session via the new route, A posts a turn (stub the model), and B's `GET /messages` returns A's turn; then B posts against activity 2's session id and is refused. No `dependency_overrides` of the auth symbol — per the footgun table, tests that override the symbol the route imports pass in lockstep with the bug.
- `backend/tests/unit/test_group_sessions.py` — extend: legacy-lesson keys are per-skill, never `group_sessions/{group}`.
- `frontend/src/app/chat/[...path]/__tests__/shared-transcript.test.tsx` — a device that has sent still refetches on a revision bump, and no message renders twice.
- `frontend/src/hooks/__tests__/useStableThreadId.test.ts` — extend: anonymous-group users never mint a UUID.
- Run storage-touching frontend tests on CI's Node too: `make test-frontend-ci-node`.

## Handover to a cloud agent

**Read first:** this doc's Problem Statement; [1.1.53](group-shared-session-sync.md)
(turn-lock, pulse, presence); CLAUDE.md "Anonymous-Group Auth" and the footguns rows
*Route imports the Firebase-ONLY `get_current_user`* and *A resolver ships with one
consumer*.

**Files:** `backend/db/group_sessions.py`, `backend/auth/group_routes.py` (new route —
import `get_current_user` from `auth`, never `auth.firebase_auth`),
`backend/protocols/session_bootstrap_routes.py`, `backend/db/chat_sessions.py`,
`backend/skills/skill_processor.py`, `backend/fast_api_app.py` (refusal mapping),
`frontend/src/app/chat/[...path]/page.tsx`, `frontend/src/hooks/{useSessionMessages,useStableThreadId,useSkillAgent,useGroupPulse}.ts`,
`frontend/src/components/chat/ChatMessageList.tsx`, `frontend/messages/{da,en}/` for any new copy.
M4 only: `backend/observability/chat_log.py`, `infrastructure/modules/chat-logs/views.tf`.

**Commands before every push:** `cd backend && make lint && make test-fast`;
`cd frontend && npm run quality:check`; `make check-auth-dispatcher`,
`make check-i18n`, `make check-client-api` (the new client function must have a call
site), `make check-routes-tracked`. After pushing, check the dev build:
`gcloud builds list --project=aipla-dev-2026 --region=europe-north1`.

**Do not:** read prod BigQuery, Firestore or logs (M0 is M's); give students a session
list or "+ New conversation"; persist or log a device token; change `_synthesize_uid`
(every existing session is keyed by it, and the legacy-owner shim in
`adk/session.py` depends on it); ship M4 without JB's recorded agreement; open a PR
(commit to `dev`, conventional commits).

**Who decides:** M — D1, D2, M5's threshold; JB — D3/M4 (what is collected); M and JB
together — anything resembling per-device or per-student identity (item 27).

## Open questions for M

1. Does M0 show the seminar participants on **one** activity (H1) or genuinely on
   different ones (H3/H4)? M1–M2 are needed either way; M3's priority depends on it.
2. Is the seminar shape (many adults, one code) a real classroom risk, or should M5 be
   a seminar runbook line ("one code per participant") instead of product?
3. D3: is a per-turn device **count** acceptable under ADR-001 without JB, or does it
   go to JB with the consent-prompt question?
4. Should the 1.1.53 rule "the group is one logical user on N screens" be stated to
   students explicitly (M2's label), or is that a teacher-only concept?
5. Does item 27 (individual codes composable into groups) now move up, given a code is
   evidently being treated as personal by teachers themselves?

## Cross-activity investigation (2026-10-08)

**Question (M):** *"are shared chat histories being done between activities? sounds like a
bug if so."* Every path by which one activity's conversation, history or anything the
tutor reads could reach another activity's session on the same group code was checked on
the code that ran at the seminar (`v0.1.79`–`v0.1.81`, 2026-10-05, before this doc's M1–M3)
and on current `dev` (1.1.145 is in `v0.1.84`+; prod runs `v0.1.85`). Prod was read only
(BigQuery `chat_logs`, Cloud Logging); nothing was written anywhere.

**Answer: the chat itself was never shared between activities — and one other thing was.**
No session on prod has ever carried turns from two `act-…` activities; the conversation, its
history and the tutor's context were per activity on 10-05 and still are. What did cross,
once, was a **workbench table reading**, through the browser tab, not through the chat.

| # | Path | Verdict | Evidence |
|---|---|---|---|
| 1 | **Session / transcript** (which ADK session a device's turn runs in) | **Does not leak — and never did on prod.** On 10-05 the client resolved a per-activity pointer (`group_sessions/{group}:{activity}`, `GET /active-session?activityId=`); the group-level join-time `resumedSessionId` fast path was suppressed for `act-…` chats (`v0.1.81 page.tsx:242-247`, `isActivityChat`). It *could* cross for **legacy lessons** (group-level pointer) and via a shared `?session=` URL — closed by M1 (server-decided session) and M3 (422 `session_activity_mismatch`) | All-time BigQuery: every session spanning two `activity_id`s is a 2026-09-11 `v0.1.43` session whose greet row is stamped with the **skill id** and whose other rows carry one `act-…` id (a stamping artefact, same activity). Zero sessions span two `act-…` activities, ever. |
| 2 | **`app:`-scoped ADK state** (`app:docs_loaded`, `app:doc_load_error`, `app:doc_image_labels`, `app:activity_docs_loaded`, `app:activity_images_loaded`, `app:resumed_session`) | **No tutor-visible content leaked; bookkeeping was app-global. Re-scoped now.** In ADK an `app:` key is shared by every user and session (verified on `InMemorySessionService`; on deployed Vertex the 2026-06-23 turn-counter "odometer" across four owners is the same behaviour). But every injector loads the material from a **session-scoped artifact** (`doc:{id}.json`, `activity-doc:{id}.json`, `activity-image:{id}`), which another session does not have — the orphan probe drops a foreign id before anything is inlined. What did reach other sessions: the id lists themselves (doc ids, a student upload's **original filename**, load errors) on every AG-UI `STATE_SNAPSHOT` to every client, and `analytics/rubric_evidence.py`, which loaded a rubric judge's activity images from whatever the global list held, from the durable slot, with no session check. Latent: all 45 prod rubric runs have `evidence_count = 0`. `app:resumed_session` was write-only. | `adk/callbacks/document.py`, `activity_documents.py`, `activity_images.py`, `analytics/rubric_evidence.py:30,64`; ag_ui_adk `adk_agent.py:2307-2326` (final STATE_SNAPSHOT = full session state, not filtered by our SSE redaction). |
| 3 | **`user:`-scoped state** (all of a group's devices and activities are one ADK user) | **Does not leak.** No production code writes a `user:` key; `user:id` is only *read* (`adk/tools.py:60`, `analytics/auth.py:75`). | grep; tripwire added. |
| 4 | **ADK memory** | **Not read by any student agent; was being WRITTEN.** Memory tools are off by default (`adk/agent.py`) and no template opts in. But ag_ui_adk's idle-session sweep defaults `save_session_to_memory_on_cleanup=True`, and on deployed envs `get_memory_service()` is the Vertex Memory Bank, keyed by `user_id` = the **group** across all its activities — so `agent.py`'s "never populated, no write path" was wrong. Nothing reached a tutor, but it was an unagreed copy of student transcripts and one opt-in away from activity A's chat in activity B's prompt. **Turned off now.** | `ag_ui_adk/session_manager.py:747-749`; `adk/agui.py` kwargs. |
| 5 | **Workbench state** (`mcp_app_context.*`, server progress stores) | **Server side does not leak**: iframe-context is an unprefixed key on the session named in the URL; checklist/concept/writing/table stores are `{group}:{activity}`. **Browser side LEAKED — see below.** | `protocols/iframe_context_routes.py:296-366`; `db/*_progress.py` `_doc_id`. |
| 6 | **Frontend storage** | **The table's offline buffer leaked across activities (live until this fix).** `WorkbenchTable` seeded its grid from `sessionStorage["aipla.table:<skillId>"]` and pushed it to the tutor on session arrival and on the next commit. Every activity in a class runs on the **same base skill**, and builder-minted ids repeat (`table-k1`, `col-k4`), so a tab moving from one activity to the next carried readings across. The checklist buffer is skill-keyed too but only used when there is no activity (bare-skill lesson = one lesson), so it does not cross. No chat transcript, thread id or resume state is cached in browser storage. `sol-jord-maane` keeps mission progress in its own iframe `sessionStorage` (per tab); it is in no `act-…` activity on prod, so not exercised. | `WorkbenchTable.tsx:64-66,135-150,290-303` (pre-fix); `ProgressChecklist.tsx:80,99-109`. |
| 7 | **Curriculum RAG / document artifacts** | **Does not leak.** Retrieval is filtered to the activity's cited `MaterialRef`s; student uploads are listed by activity (`skillId=<activity>`, 1.1.121); artifacts are session-scoped. | `adk/curriculum_retrieval.py:143-200`; `test_upload_reaches_the_workbench_list.py::test_another_activity_does_not_see_it`. |
| 8 | **`?session=` / join `resumedSessionId` / `GET /active-session`** | **Leaked before 1.1.145 only in principle (legacy lessons, shared URLs); closed now.** The client no longer calls them; a stale `?session=` is replaced by the server's id, and a turn on another activity's session is refused 422. The server routes remain (no caller). | §Implementation notes M1/M3. |

**The one real crossing — prod, 2026-10-05, `late-lynx-27`.** At 09:30–09:31 the group filled
*Den hoppende bold* (`act-c94eb3dc1fcdf26a`), table `table-k1` "Slip A (150 cm)": `col-k3`
*Forsøg 1* = 64, `col-k4` *Forsøg 2* = **72** (cm). At 09:42:21, the **first** table event in
*Faseovergange* (`act-f3bd4f92a9d089ee`) — whose `table-k1` "Målte værdier" also has a
`col-k4`, there labelled *Vandets starttemperatur* (°C) — was one commit (`col-k3` *Isens
masse* = 0,1) reporting **2 filled cells**: `col-k4` = **72**, with no commit of its own. That
snapshot went to the Faseovergange tutor's session as the group's water start temperature;
the student then entered *Fælles sluttemperatur* = 71,8 beside it. A scan of all 244 prod
table events for a cell first appearing in one activity with the same key and value an
earlier snapshot of the group's *other* activity held finds **exactly this one**. No tutor
turn followed in that session, so it did not shape an answer — but it was in the tutor's
context, and it was a ball's bounce height posing as a temperature.

**So what were the seminar participants seeing?** Not another activity's chat. M0 above
stands: the "shared history" and "influencing answers" were several people on **one**
activity's shared session (V1/V2), which M1–M2 fixed.

**Fixed here (worktree branch, not deployed):**
- `tableStorageKey(skillId, activityId)` → `aipla.table:<skill>:<activity>` for activity
  mounts (bare-skill mounts keep the old key); `WorkbenchChart` reads the same key, and the
  change event carries it. Test: `WorkbenchTable.test.tsx` *"one tab, two activities on the
  same skill"* — the real component, the prod ids, a per-activity fake store; it fails on the
  old key.
- The six `app:` keys → session-scoped (`docs_loaded`, `doc_load_error`, `doc_image_labels`,
  `doc_resumed_session`, `activity_docs_loaded`, `activity_images_loaded`). Old sessions
  re-copy their materials once (the orphan-recovery path). Test:
  `tests/unit/test_state_key_scope.py` — real ADK scoping across two activities of one group
  and a second group, plus a tripwire on any production `app:`/`user:` state write.
- `save_session_to_memory_on_cleanup=False` in `adk/agui.py`, asserted beside the other
  session-safety knobs in `test_compaction_reaches_chat_runner.py`.

**Not checked / left open:** whether the Vertex Memory Bank on prod already holds
memories from the sweep (needs the Agent Engine id; reading it is M's call — if it does,
they should be deleted, as no consent covers them). `structured_extraction.py` still
*reads* `app:extraction_schema`; nothing writes it.

**Presence and the shared transcript (asked alongside).** A student sees *"N fra din gruppe
er her"* / *"N in your group are here"* above the composer when more than one device has
polled the pulse for the same `(group, activity)` within 15 s
(`page.tsx:1522-1528`, `useGroupPulse.ts` every 2.5 s, `db/group_sessions.py`
`PRESENCE_WINDOW_SECONDS = 15`); while a groupmate's turn streams it says *"a groupmate is
asking"* instead and locks the composer. Since 1.1.145 M2 (in `v0.1.84`+, so on prod) every
device refetches the transcript on each revision bump — not only a device that has never
sent (`page.tsx:824-842`, `useSessionMessages(sessionId, syncRevision)`) — and a user turn
from another device carries *"Sendt fra en anden enhed i din gruppe"*
(`ChatMessageList.tsx:386`). Presence is a count; no device or person is identified.
