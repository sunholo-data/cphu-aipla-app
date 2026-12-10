# Leftovers from the October session-log review

**Status**: **PROPOSED 2026-12-10** — **1.1.180**. Nothing built. **M1, M2a, M4, M5 and M6 are buildable now.** M2b depends on M2a's number. **M3 needs JB/AR's decision first.** A mission loop should not make that call itself
**Priority**: **P2** (M1, M4) · **P3** (M2, M3, M5, M6)
**Estimated**: **~3d** in all. M1 ~0.5d · M2a ~0.25d · M2b ~1d · M3 ~0.5d once decided · M4 ~0.5d · M5 ~0.1d · M6 ~0.25d
**Scope**: `backend/adk/` (a house-style preamble beside `praise_style.py` and `math_notation.py`; the sim ledger prose in `iframe_context.py` / `sim_ledger.py`), `backend/analytics/live_class.py`, `frontend/content/guides/t1-set-up-a-class{,.da}.md`, `scripts/`
**Dependencies**: none between milestones except M2b → M2a. Related: [1.1.129 explain-on-the-second-ask](../v1.1.0-feedback/explain-on-the-second-ask.md) (M1 must not reopen its per-approach decision) · [1.1.155 sim context](../v1.1.0-feedback/sim-context-and-class-report.md) (M4 builds on its ledger) · [1.1.173 UCloud routing](ucloud-model-routing.md) and [1.1.143 local-model test plan](../v1.1.0-feedback/local-model-test-plan.md) (M6 gives them a Danish baseline)
**Source**: the prod chat-log review of 2026-10-29 ([meeting-prep-2026-10-29.md](../../../meeting-prep-2026-10-29.md), "What the logs show"), covering two sessions. 20 Oct: *Fysik C – Energi*, the Elkedel and Faseovergange activities. 26 Oct: *De Empirisk Eksperimentelle Videnskaber (E2026)*, the neutron diagnostic with the custom diSessa approach. Every other item from that review is either released or owned by another doc (see [Already covered](#already-covered-checked-2026-12-10))
**Created**: 2026-12-10

## M1 — The tutor always rephrases its own question (P2, ~0.5d)

**Evidence (26 Oct, `warm-orchard-34`).** The student said twice that they did not
understand the tutor's question, *"Hvad får dig til at tænke det om neutroner og
radioaktivt henfald?"*. The tutor answered *"Det kommer vi ind på i forløbet"* **five
times** and repeated the question word for word. The student ended by asking whether
the tutor knew the answers itself. Notes 2026-11-05 log the same transcript as the
model for a real "stuck" signal.

**This is not an explain-policy question.** 1.1.129 decides whether the tutor explains
*the physics*, per approach. A diagnostic is right to withhold that. The defect here is
different: the tutor would not clarify **its own question**. That rule belongs to every
approach. So it goes in the house-style layer that already carries praise and notation
for every tutor (`adk/agent.py` ~L1082–1088), **not** in `_EXPLAIN_POLICY_TEXT`. This
keeps 1.1.129's per-approach decision and the framework passthrough guarantee intact.

- A short preamble, `adk/clarify_style.py` (same shape as `praise_style.py`: a cached
  read of a resource file and a `build_*_block()`), appended next to
  `build_praise_block()`. It says three things:
  1. When the student says they do not understand **your question**, ask it again in
     different, simpler words. This is not explaining the answer.
  2. Never give the same deflection twice in a row. If you have said "we'll come to
     that later" once, say what you can do now instead.
  3. Never repeat a question word for word.
- The text must not name a language (the content-localisation rule).

**Acceptance**:
- A unit test shows the block in the composed instruction for a tutor with no framework,
  and for one with `explainPolicy: hand_back`.
- An eval case built from the `warm-orchard-34` shape (paraphrased, no student text
  copied) passes: after "I don't understand your question", the reply is neither the
  same question nor a deflection.
- `make check-tutor-docs` is still green. The block is house style, so the generated
  tutor docs should not change. If they do, the block was put in the wrong layer.

## M2 — Measure deflection loops, then decide whether to signal them (P3)

### M2a — Read-only measurement on prod (~0.25d)

A query script, `scripts/deflection-loops.sh ENV=… DAYS=…`, reads only from
`chat_turns`. It counts sessions where **two consecutive tutor turns** are near-identical
(normalised text, or one contains the other), or where a student turn matching a
not-understood marker (*forstår ikke*, *omformuler*, *don't understand*, *rephrase*)
is followed by a tutor turn that repeats the previous one. It prints a count per
activity and approach, plus session ids. It prints no student text.

**Acceptance**: the script finds `warm-orchard-34` on prod with `DAYS` covering
2026-10-26. A seeded fixture shows it does not flag a session with no repeats.

### M2b — A "deflecting" state in the live view and researcher lens (~1d) · only if M2a finds it recurring

**Gate:** M2a finds **≥3 sessions in 30 days** outside `warm-orchard-34`. Otherwise
record the number here and close M2b.

If the gate passes, `analytics/live_class.py` adds a reason beside the quiet/stuck
heuristic, computed from the same rule as M2a. It is a *reason*, not a new colour.
Notes 2026-11-05 item 5 explains why: the existing "stuck" label asserts a cause it
cannot know, and this one is evidence. Copy goes in `messages/{da,en}/teacher-classes.json`.

## M3 — The diagnostic's 1–4 self-rating as data (P3, ~0.5d) · **needs JB/AR first**

**Evidence (26 Oct).** The neutron diagnostic asks for a 1–4 confidence rating on three
areas. The answers that came back:
- several students gave **one** number for all three, and the tutor accepted it;
- one student needed four turns to produce the three numbers.

If the ratings are research data, chat is a poor way to collect them.

**Decision for JB/AR (the loop does not choose):**
- **(a)** Keep it in chat. The prompt insists on one number per area, and the
  post-lesson analysis extracts them (an `analysis` purpose).
- **(b)** A structured element: a three-row 1–4 scale. First check whether the
  [question-set element](../v1.1.0-feedback/question-set-element.md) can express it
  before building anything new.
- **(c)** It is not research data; leave it alone.

Build only the chosen option, and record the decision here first.

## M4 — The tutor keeps the student's measurement (P2, ~0.5d)

**Evidence (20 Oct, Faseovergange, `tipsy-pond-17`).** The student read **210 kJ** for
vaporisation off the sim. The tutor answered with **226 kJ** (the textbook 100 g ×
2 260 J/g) without saying it had switched values. It then built a ratio on its own
number. The calculator (1.1.152, released) checks arithmetic. It does not stop the
tutor replacing the student's measurement.

- Add one sentence where the ledger is rendered for the tutor (1.1.155,
  `adk/sim_ledger.render` / `iframe_context._ledger_prose`). Work with the student's
  recorded values. If a reference value differs, name both and treat the gap as
  something to discuss (the sim's assumptions, a reading error). Never silently swap
  one for the other.
- The sentence appears **only when a ledger is present**, so sims without a `record:`
  block are unchanged.

**Acceptance**:
- A unit test shows the sentence in the rendered ledger prose, and absent when there is
  no ledger.
- An eval case on Faseovergange with a recorded 210 kJ, where the student asks for the
  latent-heat ratio: the reply uses 210 kJ, or names both values.

## M5 — Teachers' own tests count as class data (P3, ~0.1d)

**Evidence (26–27 Oct).** The teacher tested the neutron activity on two **real** class
codes (both open with the same sentence). The next day the teacher asked the analytics
chat for an overview, and it reported **7 groups / 114 messages**, which included those
tests. **Try as student** (`preview-` codes) is already excluded from research and
insights.

- Add a short note to `frontend/content/guides/t1-set-up-a-class.md` **and** its `.da.md`
  twin: to see the student view, use **Try as student** / **Prøv som elev**, not a class
  code. A test on a class code counts in the class's insights and research data. Link
  to t2's section on the button.
- No product change. Marking a past session as "this was me" would be a new research
  data rule and belongs with JB, not here.

**Acceptance**: `make check-guides` is green, and both language versions carry the note.

## M6 — A Danish spelling baseline for tutor output (P3, ~0.25d)

**Evidence (26 Oct, flash-lite).** Recurring non-words in tutor replies: *sikkerheid* ×3,
*partikkel*, *laverinde*, *kerneklasser*. When we compare GLM on UCloud (1.1.173 M3) or
a local model (1.1.143), there is no number for this, so nobody can say whether a
candidate is better or worse.

- A script, `scripts/tutor-danish-spelling.py ENV=… DAYS=…`, reads tutor-role turns only.
  It strips LaTeX, code and URLs, then checks the remaining Danish tokens against a
  Danish word list (`hunspell` `da_DK`, or the `wordfreq` list as fallback). It reports
  the non-word rate per 1 000 tokens per model, plus the top non-words. **It prints no
  student text.**
- Record flash-lite's prod baseline in this doc. 1.1.173 M3 and 1.1.143 M4 can then
  cite it as a criterion: no worse than baseline.

**Acceptance**: `sikkerheid` appears among the top non-words for October on prod. A
fixture of correct Danish scores near 0.

## Questions for JB/AR (not milestones)

1. **M3**: options (a), (b) or (c).
2. **20 Oct, Faseovergange.** A student said they couldn't be bothered to summarise,
   and the tutor wrote the summary for them. Under 1.1.129's line ("never hand over the
   activity's *product*"), is a summary the student was asked to write a product? If
   yes, add it as an eval case to 1.1.129 M2.

## Already covered (checked 2026-12-10)

| From the 2026-10-29 review | Where it lives now |
|---|---|
| Prod release + `tf-apply` for tool-call logging | **Done.** Prod is on `v0.1.120` (`make deploy-status`), and `chat_logs.aipla_tool_call` exists on prod |
| Calculator / equation-first (the 20 Oct "1 542 J" error) | [1.1.152](../v1.1.0-feedback/verifiable-maths-tool.md): M1–M4 released v0.1.106. M0, M2b, M5–M7 open there |
| Lesson openings, sim de-flooding, lesson overview | 1.1.153, 1.1.155 M1–M3, 1.1.139 M0–M3: all released v0.1.106 |
| Pacing, pointing, sim pedagogy gates | 1.1.154 (M4 superseded by [1.1.162](tutor-interjects.md)), 1.1.156, 1.1.157: open in their own docs |
| 1.1.129 explain-policy values | [1.1.129](../v1.1.0-feedback/explain-on-the-second-ask.md): M0 released v0.1.106. The values wait on JB/AR there. M1 above deliberately does not touch them |
| A model turn stalling 600 s (23 Oct) | **Done.** `adk/resilient_llm.py` has a 10 s first-token deadline and one stall retry (`AIPLA_FIRST_TOKEN_DEADLINE_S`) |
| `NoFallbackError` on `/project/[...slug]` | [1.1.176](ops-follow-ups-2026-11.md) |
| UCloud credits sizing, SDU questions, real prices | [1.1.173](ucloud-model-routing.md) plus the runbook ("What the application was sized on") |
| DPA / legal questions; STIL + KU DNS | Human steps: [1.1.158](hosting-off-google-options.md), [1.1.159](identity/protocol-first-identity.md) |
| Live view "Stuck" wording | Reworded already (`statusQuietStuck` in `messages/en/teacher-classes.json`). The evidence-based signal is M2 here |
