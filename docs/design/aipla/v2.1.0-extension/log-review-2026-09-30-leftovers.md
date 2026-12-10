# Leftovers from the 29–30 September prod log review

**Status**: **PROPOSED 2026-12-10** — **1.1.179**
**Created**: 2026-12-10
**Last Updated**: 2026-12-10
**Priority**: **P1 for M1** (a teacher-visible dead panel, still happening on prod on 4 Dec) · **P2 for M2–M4**
**Estimated**: **~2.25d** (M1 sim workshop co-pilot recovers from a refused thread ~0.5d · M2 live class view stops polling in a hidden tab ~0.25d · M3 chat-log row records the student's chosen language ~0.5d · M4 built-in sims follow a mid-session language switch ~1d)
**Scope**: Frontend — `app/teacher/sims/page.tsx`, `components/teacher/copilot/TeacherCopilot.tsx`, `app/teacher/classes/[id]/{_LiveClassView,_GroupRecent}.tsx`, `infrastructure/mcp-sandbox/artefacts/{_template,<built-in sims>}/v1/index.html`. Backend — `adk/callbacks/session.py` (chat-log emit), the `aipla_chat_turn` reader views. No new collection, no model change
**Dependencies**: `52f7f83a` (**shipped** 2026-11-19: co-pilots key the remembered thread per account and start fresh on a 403, but only where the page passes `onThreadForbidden`) · `d1cd2913` / `bcb377d7` (**shipped** v0.1.76, 2026-10-01: student DA | EN choice, sent per turn as `forwardedProps.ui_language`) · `GenericArtefactFrame` already sends `ui/notifications/host-context-changed` with the new `locale` · [1.1.108 content-localisation](../v1.1.0-feedback/content-localisation.md) §"A student's explicit choice (2026-09-30)"
**Source**: the 29–30 Sep prod log review and the 1 Oct "what remains" list (session of 2026-09-30 → 2026-10-26), re-checked against `dev` and prod logs on 2026-12-10

## Why this doc exists

The 30 Sep log review produced a list of follow-ups. Most of it shipped or moved
into its own doc. This doc holds the four pieces that had no home, so the
mission loop can pick them up, and records the rest of the list as closed, with
the evidence for each.

## Milestones

### M1 — The sim workshop co-pilot recovers from a refused thread (~0.5d) · P1

**Evidence.** Prod, 2026-11-10 → 12-10: 57 × `403` on
`GET /api/proxy/api/sessions/<id>/messages`, every one from a teacher page. On
4 Dec, `/teacher/sims` asked for the same four sessions about 25 times in ten
minutes (14:41–14:50 UTC, revision `00096`), after `52f7f83a` had shipped.

**Cause (from the code; confirm in M1 step 1).** `TeacherCopilot` reports a 403
through `onThreadForbidden`, but `app/teacher/sims/page.tsx` does not pass it.
The page resumes a draft by `setResume({ threadId: d.sessionId })`, so a draft
whose session belongs to another account (an account switch in the same
browser, or a researcher opening a colleague's draft) loads a thread the server
refuses. The panel stays dead and every re-render asks again.

**Do.**
1. Reproduce on dev: two teacher accounts, one browser; A starts a sim draft,
   sign in as B, open `/teacher/sims`, resume A's draft. Expect a 403 loop.
2. Pass `onThreadForbidden` from the sims page: drop the resume and start a
   fresh thread, and say so in one line (copy via `useT`, both languages).
3. Stop re-fetching a thread already known to be forbidden (one 403 per thread
   per mount, not per render).

**Done when.** A frontend test drives a 403 from `useSessionMessages` on the
sims page and asserts a fresh thread, one fetch, and the notice. A week of prod
logs after release shows no repeated `/messages` 403 for one session id.

### M2 — The live class view stops polling while its tab is hidden (~0.25d) · P2

**Evidence.** On 30 Sep one open live dashboard requested one group's report
about 660 times in two hours. `useLiveClass` polls every 10 s
(`_LiveClassView.tsx:47`) and `_GroupRecent` on its own interval, both even when
the tab is in the background. The classes list page already pauses while hidden
(`classes/page.tsx:204`).

**Do.** Same pattern as the list page for both timers: skip the tick while
`document.visibilityState === "hidden"`, and refresh once on `visibilitychange`
back to visible. Keep 10 s while visible; a live lesson needs it.

**Done when.** Tests with a fake `document.visibilityState` show no fetch while
hidden and one immediate fetch on return. (Watch the Node 22 `localStorage`
footgun in CLAUDE.md only if the test touches storage.)

### M3 — Each chat-log row records the student's chosen language (~0.5d) · P2

**Evidence.** The 30 Sep proposal had three parts: the student's switch, the
switch reaching UI/sim/voice, and *log which language was chosen on every turn*.
The first two shipped in v0.1.76. The third did not: `aipla_chat_turn` has no
language column (checked 2026-12-10), so a researcher cannot see who switched
or whether the tutor answered in the chosen language.

**Do.** Stamp the effective student language (`ui_language` when the student
chose, else `activity.language`, else `da`) and whether it was the student's
own choice, as two fields on the student and tutor rows. Language is not
identity, so `check-student-identity` is unaffected; state that in the commit.

**Done when.** A unit test on the emit asserts both fields for chosen and
not-chosen turns; `make verify-chat-logs` on dev shows them in BigQuery.

### M4 — Built-in sims follow a mid-session language switch (~1d) · P2

**Evidence.** The host half is built: `GenericArtefactFrame` sends
`ui/notifications/host-context-changed` with the new `locale`. No sim listens:
nothing under `infrastructure/mcp-sandbox/artefacts/` handles it (checked
2026-12-10), so a running sim keeps its first language until it is reloaded.

**Do.** Add the listener to `_template/v1/index.html` and to each built-in sim
that carries strings for both languages: re-render labels from its strings
object, keep state. Sims with one language ignore it. Update the
`mcp-app-artefact` skill's event vocabulary.

**Done when.** `make smoke-sim ENV=dev ID=<id>` passes for every touched sim, and
a browser check switches DA → EN with a value typed into the sim and sees new
labels with the value kept.

## Decisions, not loop work

These need a person and should not be picked up by the mission loop:

- **Teacher lock on an activity's language** (e.g. Danish-practice classes): AR/JB.
  Recorded in content-localisation §"A student's explicit choice"; default
  today is that the student may always choose.
- **1.1.140 M8 avatar uploads:** picker-only was kept and four avatars added
  (`6de62a72`); M to confirm.
- **1.1.141 M0:** `make goal-lint-sessions ARGS=--go` makes model calls on real
  sessions; needs M's go-ahead. M4 waits on it.

## Closed, with evidence (2026-12-10)

| 1 Oct item | Outcome | Evidence |
|---|---|---|
| Tutor misjudges arithmetic | **Shipped** as [1.1.152 verifiable-maths-tool](../v1.1.0-feedback/verifiable-maths-tool.md) | `calculate` tool + equation-first replies, test + prod since v0.1.106 |
| Framework terms reach students ("the warrant") | **Not recurred**; no change needed | The rule "never name the framework or its terminology" dates from 9 Sep, before the leak. Prod 2026-10-02 → 12-10: 0 of 2,017 tutor turns to real groups name a Toulmin/approach term (EN or DA); the same query finds the 30 Sep happy-leaf-26 turn |
| Students had to re-ask for English | **Held** | Prod 2026-10-02 → 12-10: 0 typed language requests from real groups (12 on 29 Sep alone). Few English-speaking students since, so this is weak evidence; M3 makes it measurable |
| Teacher chats not logged | **Shipped** v0.1.76 | Prod since 2 Oct: 815 `teacher:` and 708 `preview` rows, 0 with empty text |
| Merged citation tags | **Shipped** v0.1.76 (`fe2d2cb1`) | — |
| Co-pilot echoes `[ui_language=en]` | **Shipped** (`9f9c5e97`) | — |
| Privacy page silent on teacher chats | **Shipped** (`2a1d0619`) | `/privacy` names teacher AI-assistant messages |
| Odd Danish | **Shipped** (`4748cc9e`, SCP review) | — |
| `/project/.env` NoFallbackError as ERROR | **Classified** as NOISE in `scripts/log_health.py` | still logged by Next.js; `make log-health` no longer reports it |
| 1.1.142 M3/M4 escalation + cost telemetry | **Shipped** 2026-10-26 | 38 `model_route=escalation` tutor turns on prod since 2 Oct |
| 1.1.141 M1–M3 precedence | **Shipped** v0.1.106 | doc header; M0/M4 see Decisions |
| 1.1.143 local-model test plan | **Still open** in [its own doc](../v1.1.0-feedback/local-model-test-plan.md) | — |
| Teacher 403s on session messages | **Partly fixed** by `52f7f83a`; rest is **M1** above | — |
| Live dashboard polling | **M2** above | — |
| Sim picks up a language switch only on reload | **M4** above | — |
