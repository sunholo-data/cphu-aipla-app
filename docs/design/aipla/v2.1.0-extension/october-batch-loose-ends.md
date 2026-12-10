# Loose ends from the 26 October batch: a student crash that came back, a pipeline check that passes too early

**Status**: **PROPOSED 2026-12-10** — **1.1.181**
**Created**: 2026-12-10
**Last Updated**: 2026-12-10
**Priority**: **P1 for M0** (a student's chat page crashed on prod on 23 Nov and did not recover by itself; it is the second time with the same signature). **P3 for M1–M2** (tooling and a stale description)
**Estimated**: **~1.25d** (M0 find and fix the render crash ~1d · M1 `verify-chat-logs` waits for the tutor row ~0.25d · M2 the smart-tier description ~5 min)
**Scope**: Frontend — whatever `chat/[...path]/page` imports that resolves to `undefined` (found in M0), one regression test. CLI — `cli/aiplatform/commands/logs.py` (the poll loop, :187–205), `cli/tests/test_cli_logs.py`. Backend — one description string in `backend/config/models.yaml`. No model call, no schema change
**Dependencies**: [1.1.138 no-crash-across-a-deploy](../v1.1.0-feedback/no-crash-across-a-deploy.md) (**shipped**; it named these crashes as outside its scope and said *"if they recur they are a real bug"*. They recurred) · [1.1.142 retry-then-escalate](../v1.1.0-feedback/retry-then-escalate.md) (**shipped**, M2 and M3 are what make the M2 description wrong)
**Source**: the 26 Oct working session (class-visit and 09-29 meeting follow-ups, the batch that shipped in `v0.1.106`). At the end of it, these three items were promised but sat only in a chat transcript. Everything else from that session is either shipped or tracked in its own doc. See *Audit* below

## Audit — what the 26 Oct session agreed, checked 2026-12-10

All of this is on `origin/dev` and on prod since `v0.1.106`. Prod is now on `v0.1.120`.

| Agreed | State |
|---|---|
| Every teaching approach controls the sim | **Done.** `simControl: restrict` in all ten `backend/frameworks/*.yaml` |
| "Explain on the second ask" depends on the teaching approach | **Done** as per-approach `explainPolicy` (esru `hand_back` · cer, cer-components `first_ask` · the rest `second_ask`). **The values still need JB/AR**, see [1.1.129](../v1.1.0-feedback/explain-on-the-second-ask.md) |
| New tutors for the new avatars | **Done.** Kasper, Lars, Nadia, Omar (`backend/tutors/`). **They have no approach on prod** (see *Not for the mission loop*) |
| Class lesson overview | **M0–M3 done.** M4 is a calibration with JB, in [1.1.139](../v1.1.0-feedback/class-lesson-overview.md) |
| Activity vs tutor precedence | **M1–M3 done.** M0 and M4 need M's go-ahead to run, in [1.1.141](../v1.1.0-feedback/activity-persona-precedence.md) |
| Retry follow-ups | **M3/M4 done, including the `model_route` chat-log column.** The `chat_turns` view on test and prod carries it (checked with `bq show`, 2026-12-10). The status in [1.1.142](../v1.1.0-feedback/retry-then-escalate.md) is corrected in the same commit as this doc |
| No student names on the server (CI guard) | **Done.** `make check-student-identity` |
| Compare groups | **M1 done**, in [1.1.99](../v1.1.0-feedback/live-class-work-wall.md). M0 and M2–M4 are open there |
| `make verify-chat-logs` should wait for the tutor row | **Not done, in no doc → M1 here** |
| Two `is not a function` crashes, left open | **One recurred, in no doc → M0 here** |
| The smart tier's description says nothing student-facing uses it | **Not done, in no doc → M2 here** |

## M0 — The `is not a function` render crash on the student chat page (~1d) · P1

**What prod logged** (`aipla_client_error`, `kind=render`, every one `auto_reloaded=false`):

| When | Who | Path | Message | Build |
|---|---|---|---|---|
| 14 Oct | teacher | `/teacher/classes` | `(0 , o.y) is not a function` | — |
| 23 Oct | student | `/chat/…` | `(0 , en.yL) is not a function` | — |
| 12 Nov | teacher | `/teacher/activities/act-…` | `m.nO is not a function` | — |
| **23 Nov** | **student** | **`/chat/ee367959-…`** | **`(0 , en.yL) is not a function`** | `v0.1.110`, `b20261112193901-isw2`, revision `00090-rpn`, Chrome 157 / Windows |

The 23 Nov stack puts the call in `td` inside
`chunks/app/chat/[...path]/page-67e6d8bc09e91c6f.js`, under a React commit
(`4bd1b696-…`) driven from a `MessagePort` (React's scheduler). The same minified
binding, `en.yL`, appears on `/chat` in two builds a month apart. A stale chunk
would give different names, and 1.1.138's matcher would have reloaded it. So
this is most likely **a named import that resolves to `undefined` in a
deterministic build**: a circular import, an export renamed in one module but
not its re-export, or a client component importing from a module whose export
is server-only. The page shows the error boundary and the student must reload.

**Find it:**
1. `git checkout v0.1.110`, then build the frontend with
   `productionBrowserSourceMaps: true` (locally only; do not ship maps). Check
   that the chunk hash matches `page-67e6d8bc09e91c6f.js`. If it does not, the
   build is not reproducible and step 2 has to use the nearest build that is.
2. Map `td` and `en.yL` back to the source with the `.map` file (`source-map`
   CLI or `npx source-map-explorer`). Repeat for `m.nO` on the `v0.1.10x` build
   that was live on 12 Nov, which is probably a sibling.
3. Fix the import. Add a test that renders the real component with the real
   module graph. That means no `vi.mock` of the module that held the
   missing export, since mocking it would hide this bug.

**Keep it findable next time (in scope, small):** add a rule to
`scripts/log_health.py` so a `render` error with `is not a function` and
`auto_reloaded=false` is a **PROBLEM**, not noise. Do not add the signature to
1.1.138's stale-deploy matcher: reloading would hide a real bug.

**Not in scope:** shipping public source maps. If hidden maps would help, they
are a separate decision, because maps expose source to anyone who fetches them.

**Acceptance:** the binding is named in this doc, the fix is merged with a test
that fails before it, and `make log-health ENV=prod HOURS=720` shows no new
`is not a function` render errors after the release that carries the fix.

## M1 — `make verify-chat-logs` waits for the tutor's row (~0.25d) · P3

`cli/aiplatform/commands/logs.py:187–205` reports **PASS** as soon as the BQ-only
report for the session returns anything. The student's row lands first, so the
check can pass while the tutor's row is still in ingestion or has been lost.
This caused a false alarm on 26 Oct: dev tutor rows looked "missing" and then
arrived minutes later.

- Keep polling until `conversation` holds at least one `role == "tutor"` turn,
  inside the same timeout.
- On timeout, say which half is missing: *"student row landed, no tutor row
  after Ns"* is a different fault from *"no row at all"*.
- Tests in `cli/tests/test_cli_logs.py`: student-only, then both rows → PASS
  on the second poll; student-only until the timeout → FAIL naming the tutor
  row.

## M2 — The smart tier's description in `models.yaml` (~5 min) · P3

The `gemini-3-8-flash` entry says *"NOTHING STUDENT-FACING USES THIS TIER: the
only caller is the compaction summarizer"*. That stopped being true with
1.1.142. M2 sends a failed tutor turn to this tier, and M3 sends image turns and
activities with `modelTier: smart` to it. Rewrite the sentence to say what uses
the tier. Keep the latency figures, because they are why it is a fallback and
not the default.

## Not for the mission loop — decisions only people can make

Recorded here so the loop does not pick them up, and so they are not lost. Each
one is also in the doc named.

| Who | What | Where |
|---|---|---|
| A researcher, on prod | Give Kasper, Lars, Nadia and Omar an approach at `/teacher/research/frameworks`. Suggested pairings: Nadia → cer-components, Lars → authentic-dialogue-three, Kasper → accountable-talk-moves, Omar → poe. Prod still has the same **11** assignment rows as on 26 Oct (`make sync-tutor-assignments FROM=prod TO=test`, dry run, 2026-12-10). Afterwards run `make sync-tutor-assignments FROM=prod TO=test GO=1`, then the same with `TO=dev` | [1.1.140](../v1.1.0-feedback/meeting-2026-09-29-followups.md) |
| JB / AR | Confirm or change the proposed `explainPolicy` per approach | [1.1.129](../v1.1.0-feedback/explain-on-the-second-ask.md) |
| JB | Which Mikkel turns were "too sycophantic" (none found in 6 of 7 sessions) | [1.1.140](../v1.1.0-feedback/meeting-2026-09-29-followups.md) |
| JB | Is "follow the approach over the activity's tone" right for Accountable Talk? | [1.1.141](../v1.1.0-feedback/activity-persona-precedence.md) Q1 |
| JB | Calibrate the lesson overview on one real class day | [1.1.139](../v1.1.0-feedback/class-lesson-overview.md) M4 |
| M | Go-ahead for `make goal-lint-sessions --go` (real model calls), then the M4 re-measure | [1.1.141](../v1.1.0-feedback/activity-persona-precedence.md) M0/M4 |
| M | Confirm the avatar outcome: picker only, with more built-in avatars | [1.1.140](../v1.1.0-feedback/meeting-2026-09-29-followups.md) M8 |
