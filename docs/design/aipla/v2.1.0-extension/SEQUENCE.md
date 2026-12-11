# v2.1.0-extension Build Sequence & Index

**Last verified against code/releases:** 2026-12-10 (`dev` = `83d117ec`, `test` = `v0.1.121`, `prod` = `v0.1.120` + `clipboard-write` frontend hotfix)
**Parent index:** [../SEQUENCE.md](../SEQUENCE.md) · **Extension plan:** [plan-2026-09-to-2027-04.md](plan-2026-09-to-2027-04.md) · **Phased roadmap:** [../../../notes-2026-12-10-roadmap.md](../../../notes-2026-12-10-roadmap.md)

This file is the authoritative index for all **47 design docs** under `docs/design/aipla/v2.1.0-extension/` (including `identity/`) and the active open backlog from classroom feedback through **2026-12-11**. Earlier pilot/feedback docs remain indexed in [../v1.1.0-feedback/SEQUENCE.md](../v1.1.0-feedback/SEQUENCE.md).

---

## 1. Active / In-Progress Work

| ID | Doc | Status (verified 2026-12-10) | Notes |
|---|---|---|---|
| 1.1.159 | [identity/protocol-first-identity.md](identity/protocol-first-identity.md) | **IN PROGRESS** — D1 decided; ID-5/ID-6 on `dev` + `test` (`v0.1.121`), not yet `prod` | Umbrella identity architecture. Institutional federation (Entra/WAYF/Unilogin) & prod cutover open. |
| ID-0 | [identity/identity-provider-decision.md](identity/identity-provider-decision.md) | **DECIDED** (`sunholo-auth` / Better Auth) — live on `dev` + `test` (`v0.1.121`) | Survey & movability rules P1–P6. |
| ID-5/6 | [identity/auth-server-integration.md](identity/auth-server-integration.md) | **IMPLEMENTED** `dev` (`83d117ec`) & **RELEASED** `test` (`v0.1.121`); not yet `prod` | BFF OIDC coexistence, role parity, Scaleway TEM mail hooks, teacher migration script, OIDC-only cutover flag. |
| — | [../../../notes-2026-12-10-roadmap.md](../../../notes-2026-12-10-roadmap.md) | **Phases 1 & 2 DONE** on `dev`; **Phase 3 rolling** (`aipla-ux`); **Phase 4 designed** (`1.1.185`) | Phase 1 (`15a1c5bb` + `ff11a4711c72` re-transcribed); Phase 2 (PRs #9–#11); Phase 3 rolling UX experiments; Phase 4 in `1.1.185`. |

---

## 2. Open / Proposed Extension Docs (Not Yet Built or Partial)

### P1 — High Priority

| ID | Doc | Status | Est | Notes |
|---|---|---|---|---|
| 1.1.158 | [hosting-off-google-options.md](hosting-off-google-options.md) | **OPEN (decision doc)** | ~12–20d | Legal questions + self-contained off-Google deployment options. |
| 1.1.173 | [ucloud-model-routing.md](ucloud-model-routing.md) | **M0 SHIPPED (`v0.1.106`); M4 BUILDABLE NOW; M1–M3, M5, M7 BLOCKED on the UCloud API key; M6 research-gated** | ~5d | Model half of 1.1.158: `llm.generate` router + UCloud route exist. M4 = `guard_spend` on every one-shot call (no caller today). Then verify on SDU, mount the secret, move purposes by risk. |
| 1.1.181 | [october-batch-loose-ends.md](october-batch-loose-ends.md) | **PROPOSED 2026-12-10** | ~1.25d | M0 (P1): `(0 , en.yL) is not a function` student /chat crash recurred on prod 23 Nov; M1 verify-chat-logs waits for the tutor row; M2 stale smart-tier description in models.yaml. |
| 1.1.179 | [log-review-2026-09-30-leftovers.md](log-review-2026-09-30-leftovers.md) | **PROPOSED 2026-12-10** | ~2.25d | M1 (P1) sim-workshop co-pilot 403 loop; M2–M4 P2 (live-view polling, language on chat-log rows, sims follow a live DA/EN switch). |
| 1.1.160 | [sim-state-survives-close.md](sim-state-survives-close.md) | **M1 SHIPPED `prod` (`v0.1.113`); M2–M5 PROPOSED** | ~2d | Keep sim state across close/reopen via `initialState()`. |
| 1.1.162 | [tutor-interjects.md](tutor-interjects.md) | **DESIGNED 2026-12-08, nothing built** | ~5.5d | Per-approach `interjection:` block (sim/workbench/idle/stuck/group-talk triggers). Prereq: `1.1.154` M1. |
| 1.1.154 M1 | [../v1.1.0-feedback/tutor-pacing-and-reactivity.md](../v1.1.0-feedback/tutor-pacing-and-reactivity.md) | **M1 NOT BUILT** — hard prerequisite of 1.1.162 (decided 2026-12-08) | ~0.5d | Never interrupt a draft: a proactive turn waits while the student is typing. Its M4 is superseded by 1.1.162; M3/M5/M6 are independent and lower priority. |
| 1.1.83 | [../v1.1.0-feedback/group-recording-coordination.md](../v1.1.0-feedback/group-recording-coordination.md) | **PLANNED, not built — Q1/Q2 DECIDED 2026-12-08, buildable now** | ~1.5–2d | One recording device per group is the rule (a group-level lock); duplicate recordings are **never deleted**, readers pick one run. Seen on prod 23 and 25 Nov; urgent because the live tutor (group-talk) and the synopsis (1.1.163 M2) read this transcript. Plan in its *Addendum 2026-12-08*. |
| 1.1.163 | [live-group-synopsis.md](live-group-synopsis.md) | **M0/M1/M3/M4 RELEASED (`v0.1.114`/`v0.1.115`); M2 OPEN** | ~1–2d left | Class summary live; M2 per-group written synopsis (incl. audio transcript, focus on learning content) open. |
| 1.1.166 | [tutor-comparison-view.md](tutor-comparison-view.md) | **PROPOSED 2026-12-08** | ~3d | Researcher *Compare tutors* tab (up to 4 arms, balance panel, hashed export). |
| 1.1.167 | [try-as-student-fixes.md](try-as-student-fixes.md) | **PROPOSED 2026-12-08** | ~2d (M1–M2) | Fix cross-preview `sessionStorage` inheritance + layout/scrolling/fullscreen UX (M3–M7). |
| — | [group-talk-to-tutor.md](group-talk-to-tutor.md) leftovers | **M2b, M2c buildable; M0a needs JB's yes; M3 not for the loop** | ~0.6d (+0.5d M0a) | First real lesson ran 2026-12-03 (`ff11a4711c72`, 26 turns heard the group). **M2b: read those turns against the transcripts the tutor saw, BEFORE roadmap §1.1 re-transcribes that class** (it overwrites the evidence); check no looped/hallucinated segment was passed off as what the group said. M2c: Danish plural address. See the doc's *Left for the mission loop*. |
| 1.1.171 | [tutor-prompt-coherence.md](tutor-prompt-coherence.md) | **PROPOSED 2026-12-08 (updated 2026-12-10)** | ~4.25–7d | Prompt inventory, contradiction rules, dead-code removal, reply-length metrics, and **class-level configurable reading level (`simple` default)** in M6. |
| 1.1.172 | [sim-import-compatibility.md](sim-import-compatibility.md) | **PROPOSED 2026-12-08** | ~2.5–6d | Advisory compatibility pass + 16-row feature taxonomy for external/Claude-built sims. |
| 1.1.177 | [sim-author-latency-and-cached-pricing.md](sim-author-latency-and-cached-pricing.md) | **PROPOSED 2026-12-10** | ~2d | **M1 (P1): the spend gate prices cached input at the full rate on every skill.** Then an alternative-model replay for the sim author (M2), capacity decision (M3, M's), local sim-check setup (M4), pruning measured (M5). From the 2026-11-19 measurements. |
| — | [in-app-sim-authoring.md](in-app-sim-authoring.md) | **M6 RELEASED (`v0.1.92`/`v0.1.94`, test + prod); M2/M7 OPEN** | — | Workshop + publishing + portable export live. Open: M2 physics probe, M7 quota, `409 id_taken` publish collision UX, 1-click *Try with tutor* (`notes-2026-12-10-roadmap.md §1.2`). |

### P2 — Secondary / Discussion / Research-Gated

| ID | Doc | Status | Est | Notes |
|---|---|---|---|---|
| 1.1.180 | [october-log-review-leftovers.md](october-log-review-leftovers.md) | **PROPOSED 2026-12-10** | ~3d | From the 2026-10-29 prod log review. Buildable: M1 (P2) tutor always rephrases its own question, no repeated deflection; M2a deflection-loop count (M2b live-view reason only if it recurs); M4 (P2) tutor keeps the student's sim measurement; M5 Try-as-student note in guide t1; M6 Danish spelling baseline. M3 diagnostic self-rating as data **needs JB/AR**. |
| 1.1.115 | [sim-verify-mcp.md](sim-verify-mcp.md) | **PROPOSED 2026-09-14** | ~1.5d | Public `verify_sim` MCP tool on `/api/mcp` (internal sim-verify service already shipped via `in-app-sim-authoring`). |
| 1.1.144 | [concept-assessment.md](concept-assessment.md) | **OPEN (design)** | — | Concept assessment scale & `assess_concept` tool. |
| 1.1.156 | [tutor-points-at-the-screen.md](tutor-points-at-the-screen.md) | **DESIGNED 2026-10-22, not started** | ~3d | `point_at(target, note)` highlight overlay for workbench elements and sims. |
| 1.1.168 | [tutor-role-explore-or-solve.md](tutor-role-explore-or-solve.md) | **PROPOSED 2026-12-08** | ~1.5d | Optional `taskKind: explore \| solve` activity field. |
| 1.1.169 | [instruction-readability-hint.md](instruction-readability-hint.md) | **PROPOSED 2026-12-08** | ~0.8d | Deterministic LIX ≥ 45 & >25-word sentence hints in activity builder (frontend only). |
| 1.1.174 | [sim-check-3d-sims.md](sim-check-3d-sims.md) | **PROPOSED 2026-12-10** | ~1.5–3d | 3D (three.js) sims never pass the server sim check (software WebGL + long click-through vs the 120 s limit). M0 measure on dev + pick: lighter sweep for WebGL pages (recommended) or a background check; GPU option needs M's cost call. The recovered sweep patch is in the appendix. Agreed 2026-11-23 as after-the-demo work. |
| 1.1.175 | [class-page-layout-shift.md](class-page-layout-shift.md) | **PROPOSED 2026-12-10** — cause unconfirmed | ~0.5d | Cursor flicks hand↔arrow on the class page during a lesson: groups table auto-sizes columns on each 10 s live poll; raised hands / summary push the table. M0 reproduce first; stop if ruled out. M's 2026-11-20 report. |
| 1.1.176 | [ops-follow-ups-2026-11.md](ops-follow-ups-2026-11.md) | **PROPOSED 2026-12-10** — M2 and M4 need M's decision first | ~2d | litellm 1.96 upgrade (M1); security gate in Cloud Build (M2, M's call); `/project` NoFallbackError ERROR lines (M3); Gemini OTel tracing (M4, M's call). |
| 1.1.185 | [identity/student-accounts-orgs-and-datastamping.md](identity/student-accounts-orgs-and-datastamping.md) | **PROPOSED 2026-12-11** — M0 and M1 buildable now; M2–M3 follow `sunholo-auth` student role; M4 gated on D1–D3 | ~9–12d | Phase 4 data model: individual student OIDC logins, repurposing `groupId` into internal `StudyGroup` / `Organisation` entities, and model-enforced `DataStamp` + `AiProvenance` across core repos & BigQuery. |
| 1.1.184 | [checkpoint-on-step-done-and-feedback-question.md](checkpoint-on-step-done-and-feedback-question.md) | **PROPOSED 2026-12-10**. A1, A2, A4, B1 buildable now; A3 waits on 1.1.162 M5; D1–D4 are M's | ~5.25d | From M's 12 Nov ask. **A:** a checklist step links to a concept-map node, and finishing it makes that node's checkpoint due. **B:** one teacher-written feedback question as a card in the chat after a chosen step, on 1.1.78's response store. Triggers stay in 1.1.162; the student-screen work stays in 1.1.183 |
| 1.1.183 | [followups-2026-11-05-to-09.md](followups-2026-11-05-to-09.md) | **PROPOSED 2026-12-10**. M1, M2, M4, M6 buildable now; M3, M5's N and M8's wording are M's | ~6d + M7 | Leftovers from the 5–9 Nov sessions (v0.1.106, upstream #170, student view A+D). M1 (P1) nobody has looked at the student views in a browser; M2 the ⋯ menu; M3 views B/C (M decides); M4 template orange in the student chat; M5 photos replayed every turn toward the 32 MB limit; M6 upstream pull-downs; M7 port-up; M8 per-env `tool_calls` view, Billardbord author, *Stuck* wording. |
| 1.1.182 | [ui-sweep-leftovers.md](ui-sweep-leftovers.md) | **PROPOSED 2026-12-10**. A and D buildable now; B stops at a mockup for M's approval; C is M's | ~4.75d | Leftovers from the Nov UI sweeps (v0.1.107–110). **A:** guide screenshots are from 2026-10-05: fix `capture.mjs` for the wizard and the ✨ pill, re-capture, reprint, reseed dev. **B:** the agreed second set of icon-plus-word and wording mockups for the remaining teacher and researcher pages, plus the menu keyboard model. **D:** shared-document Delete is offered to every teacher but the backend 403s non-researchers. **C:** 10 audit questions still open for M. |
| 1.1.178 | [research-survey-instrument.md](research-survey-instrument.md) | **BLOCKED 2026-12-10** — waiting for the consent form + survey (OpenStax-based) and D1–D4 | — | Not for the mission loop until unblocked. From [notes-2026-11-19](../../../notes-2026-11-19.md) actions 7–9. |
| 1.1.170 | [year-grade-portfolio.md](year-grade-portfolio.md) | **PROPOSED 2026-12-08 (JB discussion)** | — | Student-held portfolio / journal against ADR-001; spring trial recommended before build. |

---

## 3. Shipped & Released Extension Docs (Verified on `test` + `prod`)

| ID | Doc | Released In | Summary |
|---|---|---|---|
| 1.1.118 | [student-notation-strip.md](student-notation-strip.md) | `v0.1.56` | `Ω` Unicode physics notation strip on chat composer and writing element. |
| 1.1.123 | [researcher-acts-for-teacher.md](researcher-acts-for-teacher.md) (+ [sprint](researcher-acts-for-teacher-sprint.md)) | `v0.1.60` | Researcher ownership-aware editing on behalf of teachers. |
| 1.1.124 | [teacher-onboarding-scaffold.md](teacher-onboarding-scaffold.md) (+ [sprint](teacher-onboarding-scaffold-sprint.md)) | `v0.1.60` | Per-teacher onboarding stage + setup checklist. |
| 1.1.125 | [teacher-surface-consolidation.md](teacher-surface-consolidation.md) (+ [sprint](teacher-surface-consolidation-sprint.md)) | `v0.1.60` | Nav consolidation, library scope toggle, Insights tabs, Ask AIPLA. |
| 1.1.133 | [tutor-controls-sims.md](tutor-controls-sims.md) | `v0.1.79` | M0–M3 `control_sim` tool shipped (M4 spike open). |
| — | [ui-sweep-teacher-researcher-audit.md](ui-sweep-teacher-researcher-audit.md) | `v0.1.107` / `v0.1.108` | UI sweeps 1 & 2 (Workstreams A–D). Agreed leftovers in [1.1.182](ui-sweep-leftovers.md); broader simplification in `notes-2026-12-10-roadmap.md` Phase 3. |
| 1.1.161 | [live-status-counts-workbench-work.md](live-status-counts-workbench-work.md) | `v0.1.114` | Live status counts table/writing/checklist/sim work. *(2026-12-10 gap: `recording_routes.py` does not call `touch_work` yet.)* |
| 1.1.164 | [tutor-tracks-what-is-settled.md](tutor-tracks-what-is-settled.md) | `v0.1.114` | Compaction fix + superseded-draft collapsing (M3 not needed). |
| 1.1.165 | [activity-sheet.md](activity-sheet.md) | `v0.1.117` / `v0.1.119` | One-page printable / Word activity sheets per group code. |
| — | [group-talk-to-tutor.md](group-talk-to-tutor.md) | `v0.1.118` | M0–M2 Accountable Talk tutor hears live 5-min transcript. First real lesson 2026-12-03. Leftovers (M2b, M2c, M0a, M3) in §2 P1. |

### Reference / Planning Docs in This Folder
- [plan-2026-09-to-2027-04.md](plan-2026-09-to-2027-04.md) — extension capacity & strategy plan.
- [sim-build-cost-log.md](sim-build-cost-log.md) — empirical cost/timing log for sim generation.
- [upstream-capability-triage.md](upstream-capability-triage.md) — upstream template capability triage (`1.1.101` shipped, `1.1.102` closed).

---

## 4. New Gaps from 2026-12-10 School Feedback (Tørring · Favrskov · Nørre)

1. **Copy table from sim → prod hotfixed 2026-12-10** (`StaticArtefactFrame.tsx`: `allow="clipboard-write"` + `permissions: { clipboardWrite: {} }`, live on `prod` revision `aipla-v01-frontend-00099-2mh`; ready on `dev`). **Remaining half:** multi-cell TSV `onPaste` in `WorkbenchTable.tsx` *(no doc yet — ~1–2h)*.
2. **Recording/discussion not counted in live active/inactive status** — logged as 2026-12-10 addendum on [live-status-counts-workbench-work.md](live-status-counts-workbench-work.md) (`recording_routes.py` missing `touch_work("recording")`, ~30 min).
3. **Sim publish `409 id_taken` slug collision** (8× in prod logs Dec 8–9) — logged as 2026-12-10 addendum on [in-app-sim-authoring.md](in-app-sim-authoring.md).
4. **Shorter tutor replies / configurable reading level (`simple` default on Class)** — recorded in [tutor-prompt-coherence.md](tutor-prompt-coherence.md) M6.
5. **Remaining tokens / budget visibility** — noted on [../v1.1.0-feedback/session-resource-transparency.md](../v1.1.0-feedback/session-resource-transparency.md) (`1.1.94`).
6. **Calculated / formula columns in `WorkbenchTable`** — new request from Nørre Gymnasium *(no design doc yet)*.
