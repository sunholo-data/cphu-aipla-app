# Sim author: price what Gemini caches, and find out why each step takes minutes

**Status**: **PROPOSED 2026-12-10** — **1.1.177**. M1, M4 and M5 are buildable now. M2 needs a run budget (a few dollars) and M's choice of candidates. M3 is M's decision, not code
**Last Updated**: 2026-12-10
**Priority**: **P1 for M1** (the spend gate overcharges every teacher's cap, not only sim builds) · **P2 for the rest** (the sims surface, workstream D)
**Estimated**: **~2d** (M1 cached-input pricing ~0.75d · M2 alternative-model replay ~0.5d plus run cost · M3 capacity decision, M's time · M4 local-check setup and local-mode parity ~0.25d · M5 measure pruning on a multi-version session ~0.25d)
**Scope**: Backend: `observability/llm_metrics.py` (`estimate_cost`, `_COST_PER_1M`), `analytics/rate_card.py`, `budget/callback.py` (post-call actuals), `adk/sim_author.py` (`record_sim_usage`), `db/sim_drafts.py` (`add_usage`), `scripts/sim_import_replay.py`. Infra: `infrastructure/mcp-sandbox/package.json` (devDependency), root `Makefile`. Auth: `auth/features.py` (`has_feature` in LOCAL_MODE). **No change to which model teachers get until M2 is read and M decides.**
**Dependencies**: [in-app-sim-authoring](in-app-sim-authoring.md) (**released**) · [1.1.172 sim-import-compatibility](sim-import-compatibility.md) (the import check turn this measures) · the measurements in the Bohr fixture's [README](../../../../backend/tests/fixtures/sim_imports/bohr-spektrum/README.md) (2026-11-19) · [notes-2026-12-10-roadmap.md §1.2](../../../notes-2026-12-10-roadmap.md) (teachers find in-app authoring slow and import from Claude Code instead: this doc is about the part of that slowness the platform owns)
**Source**: the 2026-11-19 session that fixed the build helper and the import flow (`52f7f83a`, `d63f321f`, `a208e5bc`, `37310438`, all released in `v0.1.111`). Each follow-up below was found and agreed there but not built.

## What is known (measured 2026-11-19, `make sim-import-replay`)

One import of the Bohr fixture plus the workshop's "check it, change nothing"
turn, against `make sim-author-local` (`gemini-3.8-flash`, Vertex `eu`, dev
project, `thinkingBudget: 16384`). n = 1 per row.

| run | turn | model / tools | calls | input (cached) | thinking |
|---|---|---|---|---|---|
| no pruning, no `check_sim` | 531 s | 508 s / 24 s | 6 | 202k (67%) | 9.1k |
| + pruning + `check_sim` | 506 s | 481 s / 24 s | 12 | 277k (78%) | 7.5k |
| + `ADK_CONTEXT_CACHE=1` | 564 s | 540 s / 23 s | 9 | 224k (23%) | 8.1k |

1. **The wait is the model endpoint.** One call took 30–250 s while thinking
   about 1k tokens and writing about 30. A raw one-shot call of the same size,
   outside the agent, got `429 RESOURCE_EXHAUSTED` after 8 s and `503
   UNAVAILABLE` after 600 s. Prod's logs for the 19 Nov session show no retries
   in `ResilientLlm`, so there too each call was simply slow. Context size and
   thinking are not the cause.
2. **Gemini's implicit cache already serves 67–81% of input.** ADK's explicit
   `ContextCacheConfig` cut that to 23%: it pins one prefix and implicit caching
   stops matching. **`ADK_CONTEXT_CACHE` stays off** (the flag exists, default
   off, `adk/session.py`).
3. **Nothing prices the cache.** `usage.tokensCached` is recorded on every
   draft since `a208e5bc`, but `costUsd` and **the spend gate** both price every
   input token at the full rate: `budget/callback.py:247-256` passes
   `prompt_token_count` straight to `estimate_cost`, which has no cached rate.
   The 19 Nov conversation was metered at $1.60, and every tutor turn is
   overcharged the same way against the teacher's monthly cap.
4. **Pruning had nothing to prune** in that test (one version, no stale reads),
   so its effect is unmeasured. The prod session it was written for had three
   versions.

## Milestones

### M1 — Price cached input at the cached rate (~0.75d, P1)

- Add a cached-input rate per model next to the input and output rates in
  `_COST_PER_1M` and `analytics/rate_card.py`, **from Google's published price
  list for each model, cited in a comment with the date read**. Do not guess a
  discount. A model with no published cached rate keeps the full rate.
- `estimate_cost(model, input_tokens, output_tokens, *, cached_tokens=0)`:
  `cached_tokens` (a part of `input_tokens`) at the cached rate, the rest at the
  input rate.
- Pass `cached_content_token_count` through in the post-call path of
  `budget/callback.py` (the actuals) and in `record_sim_usage`. The pre-call
  *projection* cannot know the cache and stays at the full rate: it is an upper
  bound, which is the safe direction for a gate.
- `scripts/bench-sims.py` and `sim_import_replay.py` print both figures.
- Tests: a call with `cached_content_token_count` costs less than the same call
  without; the projection is unchanged; an unpriced cached rate falls back to
  the full rate.

### M2 — Measure an alternative model for the sim author (~0.5d + run cost)

- Let the local backend override the sim author's model without editing the
  template (an env var read only in LOCAL_MODE, or a `--model` on the replay
  that seeds a local copy of the skill).
- Replay the Bohr fixture with `gemini-3.8-flash` (baseline) and each candidate
  **from the curated registry in `config/models.yaml`**: Gemini only for now,
  per the model-provider direction, plus a `ucloud/` model once the UCloud key
  exists (see the [runbook](../../../ops/runbooks/ucloud-ai.md)). Three runs per
  model, not one: the n = 1 table above cannot separate a model from a bad
  minute.
- Report per model: turn time, the slowest single call, calls, input and cached
  tokens, cost at the M1 rates, and whether the turn reached level 3 and
  followed "change nothing". Append to the fixture README.
- **Decision for M:** which model the sim author uses. This doc does not make it.

### M3 — Capacity (M's decision, no code)

If M2 keeps `gemini-3.8-flash`: check the dev and prod projects' Vertex quota for
that model on `eu`, and decide between asking for an increase and buying
Provisioned Throughput. The 429 on 19 Nov came after one call, so it was the
shared pool, not our project's own quota.

### M4 — Local sim check works on a fresh laptop (~0.25d)

- Declare `playwright@1.63.0` (the version `infrastructure/sim-verify/Dockerfile`
  pins) as a devDependency of `infrastructure/mcp-sandbox`, and add a `make`
  target that installs it plus Chromium. On 19 Nov the local check stopped every
  sim at level 1 because Playwright was missing, and only `37310438` made it
  say why.
- `auth/features.has_feature` should answer like `has_feature_for_uid` in
  LOCAL_MODE (true for the stub teacher). Today the sim author's tools pass
  locally and the workshop's own routes 403. `make sim-author-local` papers over
  this with `LOCAL_MODE_RESEARCHER=1`; remove that once the two agree, with a
  test that the import route answers locally without it.

### M5 — Does pruning help? (~0.25d + run cost)

Replay the fixture with a follow-up turn that makes two edits (so there are
three versions and stale reads), with `SIM_PRUNE_STALE_READS=0` and `=1`, three
runs each. Report input tokens, cached share and turn time. If it does not help,
say so in this doc and consider removing it.

## Acceptance

- A teacher's spend reflects Google's cached-input rate on every skill, with
  the rate's source cited in the code.
- The fixture README has a per-model table with three runs per model, and M has
  chosen the sim author's model.
- `make sim-author-local` plus `make sim-import-replay` reach level 3 on a laptop
  that has only run the documented setup target.

## What this doc does not do

- It does not change the sim author's model, thinking budget or prompt.
- It does not touch the import flow, the compatibility pass (1.1.172) or the
  one-click *Try with tutor* (roadmap §1.2).
