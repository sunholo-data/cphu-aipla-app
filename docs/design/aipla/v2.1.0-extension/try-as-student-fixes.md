# "Try as student" fixes from 19 November: a preview tab can run on another preview's conversation

**Status**: **PROPOSED 2026-12-08** — **1.1.167**
**Created**: 2026-12-08
**Last Updated**: 2026-12-08
**Priority**: **P1 for M1–M2** (a bug: a teacher's preview tab silently talks to an earlier preview's conversation, so the tutor never answers and sim pushes are refused). **P2 for M3–M7** (UX requests; the sim-scroll one is close to a defect)
**Estimated**: **~5.5d** (M0 read-only checks ~0.25d · M1 the preview tab joins as itself ~1d · M2 a group may write only its own conversation ~0.75d · M3 the sim fills the pane, one scroll ~0.5d · M4 multi-line composer ~0.5d · M5 a preview bar with a view switch ~0.75d · M6 full screen with the tutor below ~1.25d · M7 wizard fixes once seen ~0.5d). The bug alone (M0–M2) is **~2d**, about one working week at 2.5 days/week
**Scope**: Frontend — `app/(site)/group/page.tsx` (preview auto-join), `hooks/useGroupSession.ts` (keyed by identity), `app/chat/[...path]/page.tsx` (composer, preview bar, mismatch state), `components/workspace/{GenericArtefactFrame,StudentWorkspace,SimFrameHeader,WorkspaceShell}.tsx`, `frontend/messages/{da,en}/{chat-page,workspace}.json`. Backend — `skills/skill_processor.py` (ownership check beside `_assert_session_in_scope`), `protocols/iframe_context_routes.py` (same check before Agent Engine), `fast_api_app.py` (403 mapping). One new smoke script. No new collection, no model change
**Dependencies**: [1.1.133 try-as-student](../v1.1.0-feedback/try-as-student.md) (**shipped** 2026-09-24, the preview group this fixes) · 1.1.145 server-decided group session (**shipped**, `POST /api/auth/group/session`) · `44c14e5b` (**shipped** 2026-11-30, first in tag `v0.1.118`: an ended preview tab stops borrowing the teacher's login; a foreign-session push is a 403) · `9ab7424d` teacher-chosen student view (**shipped**, first in tag `v0.1.107`, cut 2026-11-11) · 1.1.140 sim focus mode (**shipped**) · [1.1.160 sim-state-survives-close](sim-state-survives-close.md) (M1 shipped: the sim stays mounted) · `8af504af` three-step activity wizard (**shipped**, first in tag `v0.1.108`, cut 2026-11-12)
**Source**: [notes-2026-11-19.md](../../../notes-2026-11-19.md) "UI and UX" and actions 11–12. [notes-2026-11-23-session-feedback.md](../../../notes-2026-11-23-session-feedback.md) "Usage 27–30 November" (the 27 Nov expired tab, fixed; the 19 Nov cross-preview pushes, cause open until this doc)

## What was asked

From the 19 November meeting, about "Try as a student":

| # | Item | Kind |
|---|---|---|
| a | Messages not being sent | **Bug.** Traced below; most likely the cross-preview session |
| b | iframe scrolling | **Defect, not yet reproduced.** Two nested scroll areas at ~700px (below) |
| c | Layout options (preferred) | **Partly shipped.** The teacher can pick a view since `9ab7424d`. What is missing is trying the views *from* the preview |
| d | Full screen, with the AI tutor showing below | **UX request.** Today full screen shows the sim alone |
| e | Easier multi-line input | **UX request.** The composer is a one-line `<input>` |

And action 12, about the new-activity wizard: *"double lines?"* and the prompt
*"describe what you would like this lesson to be about"*. That needs a
screenshot; see [The wizard remark](#the-wizard-remark-action-12).

## The bug: how a preview tab picks its conversation

### What the logs showed

On 19 Nov a preview tab for group `preview-cheery-tiger-84` pushed sim state into
the conversation of an earlier preview, `preview-ivory-lynx-79`, ten times, and
sent no chat turn. The 23 Nov notes concluded *"the server picks a session per
group, so the old id came from the browser"*. The code says something slightly
different, and the difference matters for the fix.

### The trace

1. **No browser storage holds a thread id for a group student.** The chat page
   waits for the server's answer before it builds the agent:
   `useGroupSession(isGroup, skillId, activityId)` (`app/chat/[...path]/page.tsx:296-301`).
   The server's id wins over the URL and over any minted id
   (`hooks/useStableThreadId.ts:39-41`, `:45-50`, `:67`). The URL follows the
   server, never the reverse (`page.tsx:303-312`). The sim gets that same id
   (`page.tsx:902`, `:1783` → `GenericArtefactFrame.tsx:180`). There is no
   `localStorage` key carrying a session id on the student path (checked: every
   `localStorage`/`sessionStorage` call in `frontend/src`).
2. **The server picks the session by the caller's group.**
   `POST /api/auth/group/session` returns the active session for
   `(user.group_id, scope)` or creates it (`backend/auth/group_routes.py:458-519`).
   A new preview group is a fresh code every click (`backend/db/classes.py:414-440`)
   with its own uid `anon-<code without hyphens>` (`backend/auth/group_id_auth.py:343-357`).
   So the server can only return ivory-lynx's conversation **if the request
   carried ivory-lynx's token.**
3. **The token is read from `sessionStorage` at the moment of each call.**
   `resolveGroupSession` uses `fetchWithAuth` (`lib/groupSessionApi.ts:24-36`),
   and `getIdToken` reads `aitana:anon_group_session` fresh every time
   (`lib/firebase.ts:106-123`, key at `lib/anonymousGroupAuth.ts:16`).
4. **A "Try as student" tab starts with a copy of the opener tab's
   `sessionStorage`.** The button opens `window.open("", "_blank")` with no
   `noopener` (`components/teacher/TryAsStudentButton.tsx:43`); setting
   `tab.opener = null` later (`:52`) does not undo the copy. Browsers copy the
   opener's session storage into a window opened this way (browser behaviour,
   not repo code; the repro below confirms it). The comment at `:12-13` covers
   one direction only: the new tab's token does not leak back to the teacher's
   tab. The other direction, an old token leaking *forward*, was not considered.
5. **The join page redirects before its own join has finished, if the tab
   already holds a session.** On `/group?code=preview-…` the page calls `join()`
   on mount (`app/(site)/group/page.tsx:87-101`) and redirects to the activity
   as soon as `status === "joined"` (`:103-107`). The provider sets `joined`
   from whatever is already in storage on its own mount
   (`contexts/AnonymousGroupAuthProvider.tsx:168-178`). React runs a child's
   effects before its parent's, so the page's `join()` sets `joining` first, then
   the provider's hydrate sets `joined` with the **old** session, and the page
   redirects while the new join is still in flight (inferred from React's effect
   order; the M1 test witnesses it).
6. **The chat page then races the join.** It is signed in as the old group
   (`page.tsx:222`, `:228`), and asks for the group session. If that request
   leaves before the join response has written the new token
   (`AnonymousGroupAuthProvider.tsx:227-231`), it carries the old token, and the
   server correctly returns the old group's conversation.
7. **Nothing ever asks again.** `useGroupSession` is keyed by
   `skillId::activityId` only (`hooks/useGroupSession.ts:31`, deps at `:62`). When
   the join lands a moment later the identity changes, the agent's token is
   re-minted, but the session id stays the old group's for the life of the tab.

### What the student then sees

- **Sim pushes.** Gate 3 of `iframe-context` checks *read* access
  (`protocols/iframe_context_routes.py:296-308`). Two preview groups of one class
  can plausibly read each other's sessions through the class tags (inferred).
  The write then reaches Agent Engine, which refuses it: a 500 on 19 Nov, a 403
  since `44c14e5b` (`iframe_context_routes.py:356-377`). That matches the ten
  pushes.
- **Chat turns.** The stream route only checks ownership when the body carries
  `sessionId` (`fast_api_app.py:753-761`); the AG-UI client sends `threadId`
  (`fast_api_app.py:544-545`). The group check, `_assert_session_in_scope`,
  compares the activity only, not the group (`skills/skill_processor.py:94-110`,
  called at `:273`). So the turn reaches ag_ui_adk, which, as
  `backend/adk/session.py:476-481` documents for the same error, swallows the
  ownership failure, collides on `create_session`, and *"chat returns no
  text"*. That is **"messages not being sent"** (inferred; M0 query 1 settles it).
- **Side effect.** Element scratch state is keyed by skill and activity, not by
  group (`components/workspace/WorkbenchTable.tsx:104`,
  `ProgressChecklist.tsx:80`), so a copied `sessionStorage` can also show the
  earlier preview's table values (inferred).

### When does the opener tab hold a group token?

Only when that tab was itself a student tab. Two plausible ways (both inferred):

- The teacher used a preview tab, then went to the teacher pages **in that same
  tab** (typed the address, or via `/`), and pressed "Try as student" again.
  The Firebase login is shared by the browser, so the teacher pages work there.
- The teacher tested a real join link in the tab they later used to edit.

A teacher who always presses the button from one clean teacher tab is not
affected. That fits an intermittent bug seen in a meeting, where tabs get reused.

### Repro (dev, ~10 min)

1. Sign in as the test teacher on dev. Open an activity that has a sim. Press
   **Try as student** → tab B (preview P1). Send one message; it works.
2. In tab B, type `/teacher/activities/<id>` in the address bar. The editor opens,
   signed in as the teacher. In the console:
   `JSON.parse(sessionStorage["aitana:anon_group_session"]).group_code` → P1.
3. Press **Try as student** in tab B → tab C (P2). In tab C's console, before
   anything else: the same expression. On the copy, it is still P1 for a moment.
4. In tab C, open DevTools → Network, find `POST …/auth/group/session`, and decode
   its `Authorization` JWT (`sub`). If it is `anon-<P1>` the bug fired. Repeat 3–5
   times; it is a race, so it will not fire every time.
5. If it fired: move the sim, send a message. Expect a 403 on `iframe-context`
   and a turn with no reply.

M1 adds a scripted version that fires every time, by seeding P1's session into
the new tab and holding the join response for 1.5 s.

## The other items: what exists today

- **Layout options.** Three teacher-picked views: `chat`, `workbench`, `photo`
  (`lib/studentView.ts:21-23`), saved per activity, checked end to end by
  `make smoke-student-view`. The preview shows only the **saved** view, so trying
  another view means editing, saving and opening a new preview. That round trip
  is the real gap.
- **Resizable split.** A draggable divider between chat and workspace, ratio
  0.3–1.0 per skill in `sessionStorage` (`hooks/useResizableWorkspaceRatio.ts:6-7`,
  `:42-56`). Ratio 1.0 hides the chat behind a "Show chat" tab
  (`components/workspace/WorkspaceShell.tsx:77`, `:165-170`). Focus mode (1.1.140)
  reaches that value from the sim's header (`components/workspace/workspaceLayout.tsx:8-17`).
  The split is side by side only; nothing stacks the chat below the work.
- **Full screen.** The sim header's button puts **only the sim** into browser
  full screen (`StudentWorkspace.tsx:276`, `SimFrameHeader.tsx:55-61`). The chat
  is not in it. Note the name clash: `WorkspaceShell` calls ratio 1.0
  "fullscreen" (`:77`), which is a different thing.
- **Sim scrolling.** The iframe has a fixed `min-h-[700px]`
  (`GenericArtefactFrame.tsx:324`) inside a pane that scrolls itself
  (`WorkspaceShell.tsx:188`, `overflow-y-auto`). On a screen under ~800px tall the
  pane scrolls *and* the sim scrolls inside, and the mouse wheel over the iframe
  moves the sim, not the pane. The host does not handle the MCP-Apps
  `ui/notifications/size-changed` message (no handler in `frontend/src`;
  `StaticArtefactFrame.tsx` logs unknown methods), so the frame cannot size to its
  sim. Which scroll the meeting meant is not recorded: M0 check 4.
- **Composer.** A single-line `<input>` in a `<form>`
  (`app/chat/[...path]/page.tsx:1673-1728`). Enter submits; there is no way to
  type a second line. `insertAtCaret`/`restoreCaret` already accept a textarea
  (`lib/insertAtCaret.ts:29`), so the symbol strip survives a switch.
- **The old doc.** [1.1.133](../v1.1.0-feedback/try-as-student.md) is accurate for
  what it built. Its "Open" list does not mention tab reuse.

## M0: read-only checks for M to run

Prod, 19 Nov 2026. Nothing here writes.

**Query 1 — what the cheery-tiger tab asked the server, in order.** Settles the
cause.

```bash
gcloud logging read '
resource.type="cloud_run_revision"
resource.labels.service_name="aipla-v01-frontend"
timestamp>="2026-11-19T00:00:00Z" timestamp<"2026-11-20T00:00:00Z"
("cheery-tiger-84" OR "cheerytiger84" OR "ivory-lynx-79" OR "ivorylynx79")
' --project=aipla-prod-2026 --order=asc --limit=1000 \
  --format='value(timestamp,textPayload,jsonPayload.message)'
```

Read it for these lines:

- `activity preview-student … group=preview-ivory-lynx-79` and `… cheery-tiger-84`
  (the two mints, `protocols/activity_routes.py:805`).
- `group_session: group=… scope=… session=… created=…`
  (`auth/group_routes.py:510`).
- `iframe_context: … uid=anon-previewcheerytiger84 session_id=…`.
- `stream_skill: … session=…` near the same time (a sent message).

**Confirmed** if, after the cheery mint, there is a `group_session` line for
**ivory-lynx** (old token) and **none** for cheery-tiger. **Refuted** if a
cheery-tiger `group_session` line returned a new session and the pushes still
named ivory's id; then the id came from somewhere this trace did not find.

**Query 2 — did the session request beat the join?**

```bash
gcloud logging read '
resource.labels.service_name="aipla-v01-frontend"
timestamp>="2026-11-19T00:00:00Z" timestamp<"2026-11-20T00:00:00Z"
(httpRequest.requestUrl:"/auth/group/join" OR httpRequest.requestUrl:"/auth/group/session")
' --project=aipla-prod-2026 --order=asc --limit=200 \
  --format='value(timestamp,httpRequest.requestUrl,httpRequest.status,httpRequest.latency)'
```

Around the cheery mint time: a `/session` request received before
`join received + join latency` is the race.

**Query 3 — how often, and only previews?** Sessions written by more than one
group since 1.1.145 shipped.

```sql
SELECT session_id,
       ARRAY_AGG(DISTINCT group_id IGNORE NULLS) AS groups,
       COUNT(*) AS events, MIN(ts) AS first_ts, MAX(ts) AS last_ts
FROM `aipla-prod-2026.chat_logs.workbench_events`
WHERE ts >= TIMESTAMP('2026-10-01')
GROUP BY session_id
HAVING COUNT(DISTINCT group_id) > 1
ORDER BY first_ts;
```

If a refused push writes no row, this undercounts. Then count the log lines
instead: `"does not belong to user"` (before 30 Nov) and `"session owned by
another identity"` (after), split by `uid=anon-preview…` vs other. Any real
student group in the result raises M2 to P0.

**Check 4 — screenshots (15 min).** On prod at a 1280×720 window, Danish: open a
preview of an activity with a sim, open the sim, and screenshot the scroll. Then
open `/teacher/activities/new`, open the build helper, and screenshot all three
steps. These settle item b and action 12 unless the person who raised them can
send their own.

## Milestones (bugs first)

### M1 — The preview tab joins as itself (~1d, P1)

Front end only.

1. **`/group`, preview branch.** Before `join()`, wipe this tab's
   `sessionStorage` (open decision 1) and the provider's state
   (`clearStoredToken`). A preview tab is a new student by definition; anything
   in its storage was copied from the tab that opened it.
2. **Redirect only on your own join.** Redirect when `status === "joined"` **and**
   `groupCode` equals the code from the link, normalised. A hydrated session for
   any other code never redirects.
3. **`useGroupSession` keyed by identity.** Add the group uid to the key, so if
   the identity in a tab ever changes, the session is asked for again and the
   chat follows.
4. **Script.** `make smoke-try-as-student ENV=dev` (`scripts/smoke-try-as-student.sh`,
   headless Chromium like `smoke-sim-reopen`): mint P1 and P2 as the test
   teacher, open P2's join link in a page whose `sessionStorage` is seeded with
   P1's session and whose join response is held 1.5 s, and assert the resolved
   session's owner is P2. No model call. Add it to the Makefile and the CLAUDE.md
   table in the same change.

**Tests.**

- `app/(site)/group/__tests__/page.test.tsx`: *"a preview join in a tab that
  already holds another group's session waits for its own join"*. Seed P1 in
  `sessionStorage`, set the URL to P2, hold the join `fetch`. Assert no
  `router.replace` while held; release; assert the redirect and that storage
  holds P2. **Fails today** (the existing preview tests start from
  `sessionStorage.clear()`, `page.test.tsx:62`, so they never see this).
- `hooks/__tests__/useGroupSession.test.ts`: a uid change re-resolves.

### M2 — A group may write only its own conversation (~0.75d, P1)

Back end, defence in depth. Reading is wider than writing: a teacher may read a
group's conversation, and so, through the class tags, may another group of the
same class (inferred). Writing should need ownership, decided before Agent
Engine is touched.

- In `process_skill_request`, beside `_assert_session_in_scope`
  (`skill_processor.py:273`): if the session index has a `group_code` and it is
  not the caller's `group_id`, raise `SessionNotYoursError` → **403**
  `{"error": "session_not_yours"}` in `fast_api_app.py`, next to the 422 mapping.
- In `iframe-context`, the same check after gate 3, so the refusal no longer
  depends on matching Agent Engine's error string (`iframe_context_routes.py:367`).
- List `greet`, `bootstrap` and `restore` (`proactive_routes.py:135`,
  `session_bootstrap_routes.py:61`, `session_restore_routes.py:124`) and add the
  check where a foreign group can reach a write (open decision 2).
- Client: on `session_not_yours`, re-resolve the group session once. If it still
  fails, show the mismatch state (below).

**Test** (`tests/api_tests/test_preview_tabs_do_not_cross.py`, real tokens through
the real dispatcher, in the shape of `test_dual_auth_rejection.py:107-122` and its
class-bound activity case): mint two preview groups for one class with
`mint_preview_group` + `join_group`. A resolves its session. B's token then:

- `POST /api/sessions/{A}/iframe-context` → **403 `session_not_yours`**. Today,
  with the in-memory session service, `get_session` for B returns `None` and the
  route lazily creates a session under B's uid with A's id, so this likely
  returns **200** (inferred from the lazy-create branch after
  `iframe_context_routes.py:377`). The test witnesses the gap.
- `POST /api/skill/{skill}/stream` with `threadId` = A's session → **403** before
  the agent factory is called.
- A's own token on A's session still works (the control).

### M3 — The sim fills the pane, with one scroll (~0.5d, P2)

When the sim is open, the frame takes the pane's height exactly: header plus
iframe equal the pane, the pane itself does not scroll, and the sim scrolls only
inside. Below a 420px pane the pane scrolls again, so a short phone screen still
reaches the controls. Replace `min-h-[700px]` with a fill-the-pane rule and give
the `OpenSim` wrapper `h-full`. Sizing the frame to the sim's content
(`size-changed`) is a later option (open decision 7). Test: a render test on the
classes, plus check 4's screenshot repeated after.

### M4 — A composer that takes several lines (~0.5d, P2)

- `<textarea>`, one line tall when empty, grows to six lines, then scrolls inside.
- Desktop: **Enter sends, Shift+Enter adds a line.** Touch (`pointer: coarse`):
  Enter adds a line and the Send button sends (open decision 3). Never send while
  an IME is composing (`isComposing`).
- Keep `text-base` below `sm` (the iOS zoom rule at `page.tsx:1708-1714`) and the
  paste, symbol-strip and dictation hooks.
- A one-line hint under the box on desktop, first use only: *"Shift+Enter for a
  new line"* / *"Shift+Enter giver ny linje"*, in `messages/{da,en}/chat-page.json`.
- Tests: Enter sends, Shift+Enter does not, composition does not, the draft grows.

### M5 — A preview bar with a view switch (~0.75d, P2)

Only on a `preview-` code (the chat page already tells, `page.tsx:198`). One line,
32px, above the chat:

> **Du prøver aktiviteten som elev** · Visning: [Samtale først | Arbejdet først | Billede og tutor] · Luk

- The switch changes the layout in this tab only. It is not saved, and says so
  in its tooltip: *"Choose the view students get in the activity editor."*
- Three choices, so it stays within the ≤4 rule; icon plus word.
- **No teacher call from this tab.** The bar uses no `fetchWithTeacherAuth`. The
  tab has the group token only, by design (1.1.133); the teacher's Firebase login
  in the same browser is exactly what `44c14e5b` stopped this page from borrowing.
- Copy in `messages/{da,en}/chat-page.json`.

### M6 — Full screen with the tutor below (~1.25d, P2, decision first)

Open decision 4 first: who asked, and for what. The proposed form, if it is for
a projector or a laptop:

- On the student page, the sim's full-screen button puts the **whole student
  view** into full screen, arranged top and bottom: the sim across the width
  (about 65% of the height), the tutor's conversation and composer below, with a
  draggable horizontal divider.
- At a 720px-tall screen that is ~470px of sim and ~250px of chat: the composer
  and the last two or three messages. On a 1080p projector, ~700px and ~380px.
- Esc leaves full screen and restores the side-by-side split.
- The builder preview keeps today's sim-only full screen (it has no tutor).
- Loading: the sim keeps its frame (no reload; 1.1.160 keeps it mounted). Error:
  if `requestFullscreen` is refused (iframe policy, iPhone Safari), fall back to
  focus mode with a short notice.

### M7 — Wizard fixes, once seen (~0.5d, P2)

Blocked on check 4 or a screenshot. See the next section.

## Experience design for the new states (~700px)

| State | What the person sees |
|---|---|
| Preview tab, normal | The preview bar (M5), then the ordinary student page |
| Preview tab, joining | The join page's existing "joining" state until **this** code has joined (M1); never the activity first |
| Preview ended | Unchanged: `GroupSessionEnded` (`page.tsx:195-213`) |
| Conversation belongs to another group, re-resolve failed (M2) | Full-pane message. Preview: *"Denne prøvefane er forældet. Luk den, og tryk på Prøv som elev igen."* Student: *"Denne samtale hører til en anden gruppe."* plus the join link. EN twins in `chat-page.json` |
| Composer, empty | One line, placeholder unchanged |
| Composer, long draft | Grows to six lines, then scrolls inside; Send stays visible |
| Sim open, short screen | Sim fills the pane; one scrollbar, inside the sim (M3) |

All student-page calls stay on `fetchWithAuth` (the group token). The preview
bar makes no network call.

## The wizard remark (action 12)

Nothing in `frontend/messages/` says *"describe what you would like this lesson to
be about"* (searched for *be about*, *handle om*, *lesson … about*). The places it
could be:

| Candidate | Where | Fits "describe what…"? | Fits "double lines"? |
|---|---|---|---|
| The build helper, opened from step 1's *"Get help from AI with the goal and tools"* (`activity-wizard/GoalStep.tsx:136-145`) | Empty text *"Tell me what you want to teach…"*, input label *"Describe what you want to teach"* / *"Beskriv hvad du vil undervise i"* (`messages/en/teacher-activities.json:546-548`) | **Best fit** (inferred). It was also the thing that failed in the same meeting (action 13, fixed in `52f7f83a`) | No |
| Step 1's goal question | `GoalStep.tsx:110-111`: *"What should the students learn?"* over a six-row box (`:128`) | Partly | Maybe: with the build helper open, its card title *"Suggestion: What should students learn?"* (`teacher-activities.json:530`) repeats the same question, so it appears twice |
| Horizontal rules | The wizard header's `border-b` (`WizardFrame.tsx:104`) under the teacher shell's own top edge; the examples section's `border-t` (`GoalStep.tsx:172`); the sticky footer's `border-t` (`WizardFrame.tsx:170`) | No | **Yes, literally two lines** where two borders meet (inferred, needs eyes) |

Note the word *lesson*: the app says *activity* (*aktivitet*). If the teacher
thinks in lessons, the remark may also be a wish that the wizard opens with a
free description and fills in goal and tools from it, which is what the build
helper does from a button. **What settles it:** the person's screenshot, or
check 4 shown to them.

## Acceptance criteria

- A preview opened from a tab that already holds another group's session joins
  as the new group every time (M1 script, 10 runs, 10 passes).
- No student-group write lands on, or reaches Agent Engine for, a conversation
  owned by another group (M2 test, real tokens).
- At 1280×720 an open sim shows one scrollbar (M3).
- Shift+Enter adds a line; Enter sends on desktop (M4).
- A teacher can see all three views from one preview without saving (M5).

## What this doc deliberately does not do

- It does not change how a real class code joins. Students press Join; nothing
  there auto-joins.
- It does not add teacher identity to the student page (1.1.133's decision stands).
- It does not delete expired preview groups.

## Open decisions

| # | Question | Who decides | Options | Recommendation | Blocks |
|---|---|---|---|---|---|
| 1 | On a preview auto-join, what does the tab forget? | M | A. all of this tab's `sessionStorage` · B. only the group keys (`aitana:anon_group_session`, `aitana:anon_group_ended`) | **A.** A preview is a new student; everything there was copied from the opener, including scratch tables keyed by activity | M1 |
| 2 | Which student write routes get the "your own group only" check? | M (AD to review) | A. stream + iframe-context · B. also greet, bootstrap, restore, progress saves | **A now, B where a grep in M2 shows a foreign group can reach a write** | M2 scope |
| 3 | What does Enter do on a touch screen? | M, after asking a teacher | A. sends everywhere · B. desktop: Enter sends; touch: Enter is a new line, Send sends | **B** (phone keyboards have no easy Shift) | M4 |
| 4 | What is "full screen with the tutor below" for: a projector, or students' laptops? And which form? | M with the person who asked on 19 Nov | A. whole view full screen, stacked · B. a fourth teacher-picked view, "stacked" · C. nothing; focus mode + "Show chat" | **A**, if it is for showing; ask first | M6 |
| 5 | Should a preview tab let the teacher switch views without saving? | M | A. yes, preview bar · B. no, edit and re-open | **A** | M5 |
| 6 | Which wizard screen were the "double lines" and the "describe…" prompt on? | M asks the person, or shows check 4 | build helper · step 1 goal · rules where borders meet | Ask with a screenshot before changing anything | M7 |
| 7 | Sim height: fill the pane, or size to the sim's content? | M | A. fill the pane, scroll inside the sim · B. honour `ui/notifications/size-changed`, scroll the pane | **A now.** B needs every sim to send its size, and no AIPLA sim does in AIPLA today (inferred from the bridge test at `infrastructure/mcp-sandbox/__tests__/aipla-mcp-bridge.test.ts:279`) | M3 |
