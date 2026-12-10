# UCloud AI (SDU, Denmark) — from a wired route to calls that actually run there

**Status:** **M0 SHIPPED** (`v0.1.106`, all envs). **M1–M3 BLOCKED on the API key** (human step, below). **M4 BUILDABLE NOW.** M5–M7 gated on M1 — **1.1.173**
**Priority:** **P1** — the model half of [1.1.158 hosting off Google](hosting-off-google-options.md). Student trials are gated on the Google DPA; every purpose moved to Denmark is one fewer thing that question has to cover
**Estimated:** M1 ~0.5d · M2 ~0.5d · M3 ~1.5d · M4 ~1d · M5 ~0.5–1d · M6 research-gated · M7 ~1d
**Scope:** `backend/llm/`, `backend/config/{models.yaml,models.py,ucloud.py}`, `backend/analytics/rate_card.py` + `backend/observability/llm_metrics.py` (the two price tables), `backend/budget/spend_guard.py`, `backend/adk/svg_preview.py`, `backend/tools/documents/ai_extract.py`, `cloudbuild.yaml` + `cloudbuild.promote.yaml`
**Dependencies:** [docs/ops/runbooks/ucloud-ai.md](../../../ops/runbooks/ucloud-ai.md) (the operator steps; this doc does not repeat its commands) · [public-access-tiers-and-spend-control.md](../v1.1.0-feedback/public-access-tiers-and-spend-control.md) (`guard_spend`, Ring 1b) · [live-group-synopsis.md](live-group-synopsis.md) M2 (wants to be `guard_spend`'s first caller too)
**Created:** 2026-12-10, collecting what was agreed in the 2026-10-26 sessions so the mission loop can pick it up

## What exists (M0, shipped)

| Commit | What |
|---|---|
| `3b829707` | `ucloud/` api_name prefix → UCloud in `adk.agent.resolve_model` (tutor turns, via LiteLLM); registry entries, prices, a hidden picker group; `make ucloud-smoke`; the runbook; Terraform secret shell (`infrastructure/env/secrets.tf`, applied on prod 2026-11-05) |
| `31d326b0` | **One router for every non-tutor call:** `llm.generate(purpose=...)` in `backend/llm/`. Model per purpose in models.yaml `purposes:`, env `<PURPOSE>_MODEL` overrides, provider from the registry. All ten former `genai.Client` sites moved. `make check-model-calls` (CI) fails on any new direct call. Verified end to end against GLM 5.3-Flash on a local OpenAI-compatible server — **not yet against SDU** |

Behaviour today is unchanged: every purpose still names the same Gemini model as before.

## Human steps — not for the loop

The loop must **not** attempt these; it stops at M1 until they are done.

0. **JB adds M to the UCloud project, as Admin.** The grant sits in JB's project; nobody else can use it until invited (runbook §0, from the UCloud docs 2026-11-26). Not known to be done as of 2026-12-10.
1. **Credits → API key.** Access was granted (notes 2026-11-19) but the API cannot be called yet. JB got the approval. Key generated under the **AIPLA project**, not a personal workspace (runbook §1). If **Generate API key** is greyed out, the grant has no inference credits and they are applied for separately (runbook §0).
2. **Key into `backend/.env` locally and into Secret Manager per env** (runbook §4). Never printed, never committed. `printf … --data-file=-` only.
3. **The nine questions for SDU** (runbook, "Questions for SDU"). Question 1, *permitted use for upper-secondary pupils and whether a DPA is needed*, **gates every purpose that carries student text** (M3b). Question 8, *is a key tied to the person or the project*, must be answered before M2 puts a key on prod.
4. **Check what was actually granted** against the sizing in the runbook ("What the application was sized on") and correct that section. If compute (core-hours, GPU-hours) was granted, decide whether a B200 slice answers open question 1 of the [local-model test plan (1.1.143)](../v1.1.0-feedback/local-model-test-plan.md). That is M's decision, not a milestone here.

## Milestones

### M1 — Verify against SDU itself · blocked on human step 1

- `make ucloud-smoke` with the real key and base URL: raw stream, one ADK turn with a tool call, the two `llm.generate` one-shot calls. All four ✓.
- Correct the served model names in `models.yaml` and **both** price tables to what `/v1/models` lists. Set `DEFAULT_BASE_URL` in `config/ucloud.py` (not secret, same on every env).
- Price: keep 1 credit = 1 EUR/USD until SDU answers question 2. It is deliberately high so the spend gate cannot under-count.
- **Verify, do not assume:** on a UCloud tutor, does the curriculum RAG tool become an ordinary function call that still queries Vertex (runbook "What still leaves Denmark")? Record the answer in the runbook.
- Re-check the claim that no skill uses `google_search` / `ai_search` / `code_execution`, by **tool name** per env, not by skill count (the 2026-10-26 check could only count skills: reading full skill docs was refused by the permission classifier).

**Acceptance:** smoke output pasted in the runbook's Status table; registry names match `/v1/models`; `make test-fast` green.

### M2 — Put it on the envs · blocked on M1 + human step 2

- Secret exists on dev, test and prod (placeholder is enough for "not configured").
- Mount in **both** pipelines in the same commit (runbook §5). A `--set-secrets` naming a missing secret fails the deploy, and a missing promote twin means prod never gets it.
- One test skill on dev pinned to `ucloud/glm-5.3-flash` (runbook §6).

**Acceptance:** `/api/models` on dev shows the UCloud group; a turn on the pinned skill answers; `make check-cloudbuild` green; prod's next promote carries the secret.

### M3 — Move purposes, one line each · blocked on M2

The order, by risk:

| Step | Purposes | Gate | Check before switching |
|---|---|---|---|
| **M3a** | `live_summary`, `curriculum_summary` | none beyond M2 — no student text | compare 5 outputs side by side with Gemini |
| **M3b** | `chat_title` (every chat), `chat_summary`, `analysis` (rubric judge, report narrative) | **SDU question 1 answered yes** | `analysis`: re-score ≥10 existing sessions on both models, scores within one band on ≥80%. Titles: no empty or cut-off titles over 20 samples |
| **M3c** | `compaction` | M3b | later answers build on it: run the compaction fixtures (`tutor-tracks-what-is-settled`, 1.1.164) on GLM and read them |
| — | `document_extract` | **stays on Gemini** until M7 | the OpenAI-compatible route refuses PDFs |

Each step is a `purposes:` edit in `models.yaml` (or a per-env `<PURPOSE>_MODEL` first, to try one env). New purposes added since 2026-10-26 (`sim_compat`, `interjection_check`, `prompt_coherence`, `live_synopsis`, an STT purpose) join the table at whichever step their data puts them.

**Acceptance:** the runbook §7 table carries a "Where it runs" column, updated per step; `make test-fast` green.

### M4 — `guard_spend` on every `llm.generate` call · **buildable now**

`budget.spend_guard.guard_spend` has existed since the spend-control design and has **no caller** (checked again 2026-12-10). Tutor turns are metered by the ADK callback; nothing gates the one-shot calls, including compaction, which is student-triggered, auto-fires on long chats and uses the smart tier. Now that every such call goes through one function, the gate goes there once instead of at ten sites.

- `generate(..., payer: User | None = None)`. With a payer, call `guard_spend(payer, purpose=..., projected_usd=...)` **before** the provider; projected cost from the registry price × (prompt length estimate + `max_output_tokens`).
- Which callers pass a payer: `chat_title` and `compaction` (the student's group → its teacher, through `auth.spend_authority`, never the group itself — see the "money gate" footgun), `analysis`, `chat_summary`, `live_summary` (the teacher who asked). `curriculum_summary` and `structured_extract` run without one, and say why in a comment.
- What a refusal does, per caller: title → `None`, which callers already read as "no title yet" (`db/title_generator.py`); analysis / summaries → the error the route already returns for a failed model call, naming the cap; **compaction → decide during the sprint** (skipping it keeps the long context, which makes the next tutor turn dearer, so it may be better to allow compaction and let the turn be refused).
- Unreadable spend authority raises, as `auth.spend_authority` already does; it must never fall into "allow".

**Acceptance:** a test with a capped teacher proves the provider is **never called** and the caller degrades as above (a test that only asserts `guard_spend` was called does not count); a test with **two group codes** under one teacher proves both draw on one cap; `make check-model-calls` and `make test-fast` green. Coordinate with [live-group-synopsis](live-group-synopsis.md) M2, which planned to be the first caller.

### M5 — The diagram check on GLM · blocked on M1

`svg-illustrator`'s check hands the rendered PNG back inside a Gemini multimodal function response (`adk/svg_preview.py`). On a GLM tutor that part probably fails, and the rule is that only a checked diagram is delivered.

- Test it on the dev skill from M2.
- If it fails: run the check as its own `llm.generate(purpose="diagram_check", ...)` call with the PNG as an image `Attachment` (images work on the UCloud route), instead of inside the function response.

**Acceptance:** a GLM tutor delivers a checked diagram, or refuses visibly. Never an unchecked one.

### M6 — Curriculum retrieval in Denmark · research-gated

Needs our own embeddings and index. First ask SDU whether they serve an embedding model (question 7 in the runbook). Then this becomes an option-C milestone of [1.1.158](hosting-off-google-options.md), not work here.

### M7 — Scanned PDFs on the UCloud route · blocked on M1

Rasterise PDF pages to PNG and send them as images when the `document_extract` model is OpenAI-compatible. Text PDFs should go through deterministic parsing first and never reach a model. The backend has **no PDF rasteriser today** (no pypdfium2 / PyMuPDF / pdf2image in `pyproject.toml`), so this adds one; prefer `pypdfium2` (no system poppler in the image). Then `document_extract` can join M3.

**Acceptance:** a 3-page scanned PDF extracts on GLM; `UnsupportedInputError` is raised only for types that cannot be rasterised.

## Not in scope

- **Voice** (STT/TTS) stays on Google by decision (2026-10-26). `voice/` is allowlisted in the guard for that reason.
- Retry / fail-over for UCloud: `ResilientLlm` and the tutor chain are Gemini-only. A UCloud 429 is a failed turn. Revisit only after SDU answers question 3 (concurrency).
