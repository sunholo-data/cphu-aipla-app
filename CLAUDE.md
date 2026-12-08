# CLAUDE.md — AIPLA execution repo (forked from AI Protocol Platform v6)

> ⚠️ **This repo is AIPLA, not Aitana.** The bulk of this file is inherited
> from the upstream template (`sunholo-data/ai-protocol-platform`) and still
> describes itself as "Aitana Platform v6". The **architecture, commands,
> dev workflow, code style, ADK patterns, testing, and ports below are all
> still correct** for AIPLA — they describe the template AIPLA runs on.
>
> **What is *not* correct below for AIPLA:** project IDs, Cloud Run service
> names, GitHub org/repo, deployed-URL pointers, git push account, and any
> Aitana-specific skills referenced. Use the **AIPLA Fork Context** section
> directly below as the authoritative override.

## AIPLA Fork Context

This repo is **`sunholo-data/cphu-aipla-app`** — the execution fork for AIPLA
(AI in Physics Learning and Assessment), the technical-infrastructure
engagement for the University of Copenhagen Center for Digital Education,
inside a 3-year research programme.

- **Forked from upstream template:** 2026-05-19 (initial commit `160c9fe`).
- **Engagement window:** 2026-05-15 → **at least 2027-04-30**. The original
  4-month contract (2026-05-15 → 09-15, ~17 weeks) was **extended** — the
  extension runs 2026-09-01 → 2027-04-30 (35 weeks) at **2.5 days/week**,
  ~75 realistic working days, roughly HALF the weekly rate of the contract
  window that preceded it. Plan: [docs/design/aipla/v2.1.0-extension/plan-2026-09-to-2027-04.md](docs/design/aipla/v2.1.0-extension/plan-2026-09-to-2027-04.md).
- **2026-09-15 is a CHECKPOINT, not the end.** It is the v2.0.0 handover
  milestone with a contracted bar that should be met — but it is two weeks of
  the plan, not its purpose. **Do not describe it as a final handover.**
  Documents written before August 2026 inherit the old boundary and are stale
  in that respect; the retrospective is
  [docs/design/aipla/retrospective-2026-05-to-09.md](docs/design/aipla/retrospective-2026-05-to-09.md).
- **AD is a colleague, not a successor.** AD starts ~2026-10-01 and M is
  present to at least April 2027 — **~6 months of overlap**, so onboarding is
  by pairing, not by farewell package. Any doc claiming "no overlap with M, so
  these documents carry the handover" is false in its load-bearing half.
- **Strategic remit for the extension:** the **discipline layer, not the
  shell** — activity authoring, the sims/artefact surface, curriculum RAG on
  cleared material, rubric-scored logs as assessment evidence. Capacity affords
  ~two substantial workstreams plus maintenance, not five.
- Historical gates (all passed): Jutland v0.1 demo 2026-05-27 · mid-point
  review 2026-06-26 · teacher pilot start 2026-08-14.

### Source of truth for AIPLA design

**The scoping site was a separate Quarto repository, `sunholo-data/aipla`**,
checked out at `~/dev/sunholo-data/aipla`. **Verified 2026-09-07:** the
pre-move path `~/Documents/clients/cph-uni` no longer exists, so that
reconcile-before-trusting note is discharged — there is one checkout.

⚠️ **That repo is READ-ONLY to the bot account.** `sunholo-voight-kampff` is an
org member with `push: false` on `sunholo-data/aipla` and admin on
`sunholo-data/cphu-aipla-app`. This is why that clone sat 30 commits behind with
two June commits stranded since 2026-06-05: they could never be pushed. **Do not
plan work that ends in a push there.** New work belongs in this repo.

Its public-safe content has been audited and migrated into
this app. Maintained English project copy now lives under
`frontend/content/project/` and renders at `/project`, including nested
activity case studies. Every Markdown file must include content status, owner,
reviewed date, review deadline, order, and navigation visibility. Run
`cd frontend && npm run check:project-content` after editing it.

**The Quarto site itself was retired 2026-09-01** (`sunholo-data/aipla`
commit `92133d9` — **pushed**; it is `origin/main` there, contrary to the earlier
"still unpushed" note). **`https://aipla.ku.dk/project` is live** and is the
current public site — verified 2026-09-07: HTTP 200, no `X-Robots-Tag`,
`robots.txt` allows crawling, sitemap published.

⚠️ **The redirect is NOT live yet.** `https://www.sunholo.com/aipla/` still
returns 200 and serves the original Quarto pages — it does **not** redirect. The
redirect package is built but gated on production acceptance. So both sites are
currently live and indexable, which is the one state worth not sitting in for
long. Cite `aipla.ku.dk` regardless; it is the URL that survives the cutover. See
[docs/ops/project-site-cutover.md](docs/ops/project-site-cutover.md) for the
cutover sequencing (the redirect only goes live after production acceptance;
until then the old Quarto site stays up).

Use the legacy source for historical AIPLA design; do not restore it wholesale
or treat its volatile schedules, model rankings, API-key demos, and hosting
claims as current public facts:

| File | What it contains |
|---|---|
| `index.qmd` / `about.qmd` | Project context, ADDIE method, research questions |
| `strands.qmd` | The three strands (A bots, B sims/games, C scoping), full skill catalogue with v0.1 / v1 / Year-2 scope markers |
| `timeline.qmd` | 17-week plan, handover fan-out, ownership map |
| `architecture.qmd` | **ADRs 001–015** for Strand A — read for any architectural question |
| `evaluation.qmd` | Capability-floor framework — task taxonomy, model panel, KPIs |
| `self-hosting.qmd` | UCPH on-prem migration table |

The scoping site has private dirs (`briefs/`, `notes/`, `admin/`,
`sources/aipla-proposal/`) that are gitignored and never published. Don't
copy from them into this repo. People are referred to by **initials**
(M, JB, AR, DS, ZL, P2, K) in the scoping site for light anonymisation —
keep that convention in commits and PR descriptions here too.

**How to cite the scoping site from a doc in this repo (P4.2, 2026-09-01).**
Never with a `file://` path. 138 citations used to resolve on one laptop only,
which made every ADR reference a dead link for anyone else — including AD, who
starts ~1 Oct with no in-person overlap with M.

| Citing | Use |
|---|---|
| `index.qmd` | `https://aipla.ku.dk/project` |
| `about.qmd` | `https://aipla.ku.dk/project/about` |
| `strands.qmd` | `https://aipla.ku.dk/project/workstreams` |
| `examples.qmd` | `https://aipla.ku.dk/project/activities` |
| `timeline.qmd` | `https://aipla.ku.dk/project/progress` |
| `architecture.qmd` (**ADRs**) | ⚠️ **The snapshot, not the public site:** [`docs/design/aipla/_scoping-snapshot/architecture.qmd`](docs/design/aipla/_scoping-snapshot/architecture.qmd)`#adr-NNN-…`. Verified 2026-09-02: the anchors did not survive, and neither did the **numbering** — `/project` is a deliberately unnumbered narrative (`decisions.md`) with **no `ADR` string anywhere in `frontend/content/project/`**. For the public *narrative* of a decision, cite `https://aipla.ku.dk/project/decisions`; for **ADR-NNN by number**, cite the snapshot |
| `evaluation.qmd` | `https://aipla.ku.dk/project/evaluation` |
| `self-hosting.qmd` | `https://aipla.ku.dk/project/data-and-hosting` |
| `led-planck.qmd` | `https://aipla.ku.dk/project/activities/led-planck` |
| `kinebot.qmd` | `https://aipla.ku.dk/project/activities/kinebot` |
| A **prototype brief** (`strand-a-pedagogical-bot/prototypes/*.md`, tracked but not rendered) | the pinned snapshot: [`docs/design/aipla/_scoping-snapshot/prototypes/`](docs/design/aipla/_scoping-snapshot/) |
| Anything in `briefs/`, `notes/`, `admin/`, `sources/` | **no link** — name the file as plain text and mark it private |

The old `https://www.sunholo.com/aipla/<page>.html` form still serves the
original Quarto pages today — the redirect is built but not yet enabled (gated
on production acceptance, per the cutover doc above). Cite the new domain
directly regardless; it is the one that will still resolve once the cutover
completes.

`scripts/check-local-path-links.sh` (`make check-local-path-links`) fails the
build on any reintroduced ``` (local path — not in this repo)`, so this cannot
silently regress.

**Everything consolidates in THIS repo now** (2026-09-07). The older instruction
here — *"don't write new AIPLA design docs in this repo's `docs/`; AIPLA-specific
ADRs and progress live in the scoping site"* — was written while the scoping site
was live and is **no longer correct**. The site is retired and the bot cannot
push there, so pointing new work at it sends the writer to a dead end.

- **The tutor layer (1.1.91)** — a tutor is now an object carrying its teaching
  theory as structured data, editable by researchers in-app and published at
  `/project/tutors`. **Start at
  [docs/design/aipla/v1.1.0-feedback/tutors-handover-2026-09-10.md](docs/design/aipla/v1.1.0-feedback/tutors-handover-2026-09-10.md)**
  — it carries the map, the passthrough guarantee that must not break, and the
  five things to read before changing anything. ⚠️ `docs/design/aipla/tutors/*.md`
  and `frontend/content/project/tutors/*.md` are **generated** from
  `backend/frameworks/*.yaml` (`make tutor-docs`; `make check-tutor-docs` is
  CI-gated) — never hand-edit them.
- **New AIPLA design docs** → `docs/design/aipla/<version>/` (that tree is
  already the real home: `v1.1.0-feedback`, `v2.0.0-handover`, `v2.1.0-extension`).
  `docs/design/v6.*` is still the inherited template's own material — don't mix.
- **Historical ADRs by number** → the pinned snapshot
  [`docs/design/aipla/_scoping-snapshot/architecture.qmd`](docs/design/aipla/_scoping-snapshot/architecture.qmd).
- **The capability-floor benchmark harness** (`stx-bench`, AILANG) →
  **[`research/stx-bench/`](research/stx-bench/)**, migrated out of the scoping
  repo on 2026-09-07. `./preflight-local.sh` then `./run-local-gpu.sh`. The exam
  corpus is **never committed** (Prøvebanken, §11 c — see the harness README).

### How AIPLA diverges from the template's defaults

| | Template ("Aitana Platform v6") | **AIPLA** |
|---|---|---|
| GCP project IDs | `aitana-multivac-{dev,test,production}` | `aipla-{dev,test,prod}-2026` |
| Cloud Run services | `aitana-v6-{backend,frontend}` | `aipla-v01-{backend,frontend}` (deployed dev — first frontend at `aipla-v01-frontend-wgwhd7mspa-lz.a.run.app`); `aipla-v01-sandbox` for the MCP-app sandbox (Boldkast / LED Planck / KineBot iframes) |
| GitHub repo | `Aitana-Labs/platform` | **`sunholo-data/cphu-aipla-app`** |
| Region | EU (multi) | **`europe-north1` (Finland)** — see ADR-007 |
| Git push account | `sunholo-voight-kampff` → Aitana-Labs org | `sunholo-voight-kampff` → `sunholo-data` org |
| Default branch | `dev` (template's `main` deploys to dev env) | **`dev` is the only branch.** It is the default, the working branch, and the only one that deploys. `main` does not exist (renamed to `dev` on 2026-05-19). `test` / `prod` branches **were deleted on 2026-07-30** — they had sat at the May-2026 bootstrap commit since the fork and were never the promotion mechanism, which made them actively misleading. Promotion is tag-based; see "Environment promotion" below. |
| Skills | Aitana skill set | Physics-specific (v1: `problem-set-helper-config`, `concept-dialogue-config`, `manage-class`, student problem-set hints, student conceptual exploration) — see `strands.qmd` |
| Auth | Firebase Auth (student + teacher) | **Anonymous group IDs for students** (ADR-001), UCPH SSO for teachers |
| Document parsing | Generic | **AILANG Parse** (ADR-004) — 13 deterministic formats, 2 AI |
| Model providers | Gemini / Claude / OpenAI | 4 tiers (ADR-003): cloud API · self-hosted GPU cluster (DeepSeek) · server-local (Qwen / Gemma) · on-device (Apple Intelligence / Gemini Nano) |

### Skills referencing Aitana

The `.claude/skills/` directory still contains Aitana-named skills
(`aitana-frontend-verify`, `aitana-adk-testing`).
They may reference Aitana service URLs, project IDs, or CLI auth flows.
**Check what they actually run before invoking** — most logic is reusable,
but URLs and IDs need AIPLA equivalents. The generic skills
(`adk-cheatsheet`, `adk-dev-guide`, `adk-eval-guide`, `adk-deploy-guide`,
`adk-scaffold`, `design-doc-creator`, `sprint-planner` / `sprint-executor` /
`sprint-evaluator`) work as-is.

### Upstream tracking — wired 2026-09-08

The template is M's own work and has its own roadmap. **Until 2026-09-08 this
fork had no route back to it**: the porting tooling was built upstream in sprint
TEMPLATE-INVERT on 2026-08-17, three months *after* AIPLA forked, so it never
arrived here. Four months of guards — each written because a bug shipped once —
existed only in this repo, and the next engagement would have forked a template
with none of them. That is now connected.

```
  sunholo-data/platform-source        SOURCE OF TRUTH  ← port up to HERE
        │
        ├── publish (force-push) ──> sunholo-data/ai-protocol-platform  (PUBLIC template)
        │                                    │
        │                                    └── fork, 2026-05-19 ──> THIS REPO
        └── merge down ─────────────> Aitana-Labs/platform + commercial forks
```

⚠️ **Port to `platform-source`, never to `ai-protocol-platform`.** The public
template is *generated* by force-pushing a fresh single-commit history, so a PR
opened against it is destroyed by the next refresh. The bot has **admin on
`platform-source`** and push on the public template (verified 2026-09-08) — this
is not the read-only dead end `sunholo-data/aipla` was.

| Task | Command |
|---|---|
| **Before pushing:** which of my changed paths are platform code? | `make check-upstream-routing RANGE=origin/dev..HEAD` |
| Full divergence report against the template | `make upstream-reconcile` |
| Port improvements up (dry run) | `make port-up RANGE=<range>` |
| Port improvements up (push + open PR) | `make port-up RANGE=<range> GO=1` |
| Port a hand-curated list (**preferred**) | `PATHS=<file> scripts/port-up.sh '' GO=1` |

`scripts/check-upstream-routing.sh` is the single source of truth for "is this
template content", and `port-up.sh` consumes it via `PATHS_ONLY=1` — never
re-derive the classification. It sorts changed paths into four buckets: **A**
template candidate (shared with upstream, we changed it, no AIPLA markers) ·
**B** AIPLA-owned · **C** new here and marker-free (*often this fork's best
contribution, and always a judgement call*) · **D** upstream's own work.

**Three things about this fork make it differ from the upstream script of the
same name**, and they are the reasons not to "simplify" it back:

1. **There is no merge base.** This repo's root (`160c9fe`) is a squashed
   "Initial commit" of the public template and shares no ancestor with
   `platform-source` (genesis `d731c40`). `git merge-base` returns nothing.
   `FORK_BASE` in `.template-fork-target` stands in for it — which is what it is
   in substance. **A merge-down is therefore not available**; porting is
   per-path copy, which is history-agnostic and works.
2. **The inherited sanitizer cannot be the classifier.** Upstream derives
   "template content" by asking whether a file survives its sanitizer. Here,
   `scripts/sanitize-for-template.sh` and `refresh-public-template.sh` are
   inherited from the *publisher* and describe this repo as the thing that
   generates the public template. It isn't. `refresh-public-template.sh` would
   have force-pushed this tree over the public template; **a guard was added
   2026-09-08** so it refuses in a fork, matching the guard its sibling already had.
3. **The marker screen is deliberately over-broad.** Any diff naming `aipla`,
   `ku.dk`, KU red, Boldkast/LED-Planck/KineBot, Danish or physics is classed
   AIPLA-owned. A false "customer-owned" costs one manual override; a false
   "template" puts a KU string in someone else's repo. Several genuinely generic
   guards (`check-brand-literals.sh`, `check-iam-posture.sh`, `deploy-status.sh`,
   `tf.sh`, `security-check.sh`) screen into B because they *name* AIPLA — the
   mechanism is portable, the literals are not, so each needs a de-KU-ing edit
   before it can go up. That is authoring, not copying.

**Pin discipline:** `.template-fork-target` now records `UPSTREAM_REPO`,
`FORK_BASE` and the last-reconciled `UPSTREAM_PINNED` SHA (it previously held the
literal placeholder `FORK_TARGET`, flagged in the handover audit and never
filled). Update `UPSTREAM_PINNED` when you port up.

**Reconcile as of 2026-09-08** (`upstream/main` @ `b322f55d`): 93 bucket-A paths,
435 bucket-C, 897 AIPLA-owned, 423 upstream-only. Ported and outstanding items
are tracked in [docs/upstream-feedback.md](docs/upstream-feedback.md).

**First port: 2026-09-08**, [platform-source#6](https://github.com/sunholo-data/platform-source/pull/6)
— six guards (`check-auth-dispatcher`, `check-cloudbuild-substitutions`,
`check-skill-catalogue`, `audit-trust-cards`, `check-doc-links`,
`audit-residuals`), upstream suite green with no AIPLA content present.

#### The down direction is INSPIRATION, not a merge — decided 2026-09-08

Do not plan work that ends in pulling the template down wholesale. Upstream has
**725 files this repo does not**, plus **423 shared files it changed that we
never touched**, and there is no merge base — `git merge` here means
`--allow-unrelated-histories` across ~1,900 files. That is not a sync, it is a
rewrite.

**So: read upstream for ideas, port down deliberately per-file, never merge.**
When something upstream is worth having, copy that file and adapt it like any
other dependency — with review, not with git.

What is actually worth mining, verified absent here rather than reinvented
under another name: `backend/adk/resilient_llm.py` · `resilient_session.py` ·
`model_errors.py` · `stream_invariants.py` · `agent_cache.py` ·
`compaction_second_pass.py` · `elicitation.py`, and a much larger
`backend/admin/` (audit, tenants, scope, platform config, tool permissions).

The first four are the **silent-failure family**, which makes them a candidate
*inside* workstream F of the
[extension plan](docs/design/aipla/v2.1.0-extension/plan-2026-09-to-2027-04.md)
rather than a separate sync project — F currently budgets ~5 days to write that
class of guard from scratch, and adapting may be cheaper than writing. Decide in
October with AD, who can share the review.

**And when the next engagement forks: fork from `platform-source`, not from
AIPLA.** This repo is ~900 files of KU-specific content deep. The corollary is
the reason the port above happened when it did — anything this fork wants the
next one to inherit has to reach upstream *before* that fork is cut.

---

> The rest of this file is **inherited from the template** and describes
> the v6 architecture, commands, dev workflow, code style, ADK patterns,
> testing, and project structure. All still applies to AIPLA — read the
> overrides above when project IDs / service names / repo URLs differ.

## Overview (template — applies to AIPLA)

Aitana Platform v6 is a greenfield rebuild of the Aitana AI assistant platform. Skills replace assistants as the user-facing abstraction. Google ADK replaces Sunholo for agent orchestration.


## Architecture

- **Backend**: Python 3.11+, FastAPI, Google ADK — `backend/`
- **Frontend**: Next.js 15, React 19, TypeScript, Tailwind — `frontend/`
- **CLI**: `aiplatform` CLI tool — `cli/`
- **Infrastructure**: Cloud Run (same as v5), Firestore, Firebase Auth

### Key Principles

1. **Pure ADK + FastAPI** — no Sunholo, no LangChain, no Flask
2. **Skills, not assistants** — skills are the primary user-facing concept
3. **Protocol-native** — AG-UI (streaming), A2UI (declarative UI), MCP Apps (tool UIs), A2A (discovery), MCP (tools)
4. **Three model providers** — Gemini, Claude, OpenAI
5. **Copy proven code from v5** — don't reinvent, wrap as ADK FunctionTools
6. **Speed** — first token <1s without tools, <3s with tools

### Protocol Stack

```
Layer 4 — UI: A2UI (declarative JSON) + MCP Apps (sandboxed iframes)
Layer 3 — Transport: AG-UI / CopilotKit (SSE streaming)
Layer 2 — Coordination: A2A (agent discovery) + MCP (tools)
Layer 1 — Framework: Google ADK (orchestration, sessions, memory)
```

## Project Structure

```
platform/
├── frontend/          # Next.js 15 + React 19
├── backend/           # FastAPI + Google ADK
│   ├── app.py         # Root ADK agent definition
│   ├── fast_api_app.py # FastAPI application (uses ADK's get_fast_api_app)
│   ├── skills/        # Skill config, processor, templates
│   ├── adk/           # Agent factory, tool wrappers, sessions
│   ├── tools/         # AI search, file browser, code execution, MCP
│   ├── channels/      # Telegram (primary), email, WhatsApp
│   ├── protocols/     # A2A, MCP server, AG-UI
│   ├── auth/          # Firebase auth, permissions
│   ├── db/            # Firestore client, Pydantic models
│   ├── observability/ # OpenTelemetry, logging
│   └── tests/         # Unit, integration, eval
├── cli/               # `aiplatform` CLI
├── docs/              # Design docs, versioned
├── cloudbuild.yaml    # Branch-based deployment
└── firestore.rules    # Skills collection rules
```

## Commands

### Backend
```bash
cd backend
make install           # Install dependencies with uv
make dev               # FastAPI on port 1956 with hot-reload
make playground        # ADK dev UI on port 8501
make test              # Run all tests
make test-fast         # Fast CI tests (skip slow/integration)
make eval              # Run ADK evaluation suite
make lint              # Ruff + codespell
make format            # Auto-format with ruff
```

**CRITICAL:** Always use `uv run` for backend commands. Never use global `python` or `pip`.

### Frontend
```bash
cd frontend
npm install
npm run dev            # Next.js dev (raw: port 3000)
npm run build          # Production build
npm run quality:check:fast  # Lint + typecheck
```

> Use **`make dev`** (from the repo root) for the normal dev loop — it binds the
> frontend to **3456** (via `scripts/dev.sh`, because 3000 is often taken) and
> starts the backend together. Only a raw `npm run dev` uses 3000.

### Server Ports
- Frontend: **http://localhost:3456** (`make dev`; a raw `npm run dev` uses 3000)
- Backend API: http://localhost:1956
- ADK Playground: http://localhost:8501

## Deployment

Same GCP projects as v5, but v6 runs as **new parallel Cloud Run services** so v5 stays untouched during bring-up. DNS cutover is a separate later decision.

- **Project IDs**: `aitana-multivac-dev`, `aitana-multivac-test`, `aitana-multivac-production` (unchanged)
- **v6 Cloud Run services**: `aitana-v6-backend`, `aitana-v6-frontend` (new; live in dev once CI-WIRE lands)
- **v5 Cloud Run services**: `backend-api`, `frontend` (still running, will be decommissioned after DNS cutover)
- **WHO MAY SPEND → [docs/ops/runbooks/access-requests.md](docs/ops/runbooks/access-requests.md)**
  — the access register (visitor/pilot), where `/teacher-access` requests land, and how to
  review and grant them. **An empty register means every account on that env is a visitor**,
  including established teachers — so a fresh deploy needs `scripts/grandfather_access.py`
  in the SAME change window.
- **HOW TO DEPLOY → [docs/ops/runbooks/deploy.md](docs/ops/runbooks/deploy.md)**
  is the runbook for all three environments (dev: push `dev` · test: push a `v*`
  tag · prod: `make promote`). Read it before deploying anything; the summary
  below is orientation, not instructions. It also covers **running two versions
  side by side for A/B research** — tagged Cloud Run revision URLs per class,
  with `revision` stamped on every chat-log row as the arm key.
- **Branch deployment (v6)**: `dev` → dev. `dev` is the only branch in the repo.
- **Environment promotion (AIPLA — TAG-based, not branch-based).** All three
  environments are live, cut from committed Terraform (`infrastructure/env/`):
  dev, test (v0.1.0, 2026-07-27) and prod (v0.1.1, 2026-07-28). Promotion is
  **artifact-based**: a `^v.*$` git tag fires `aipla-test-release`, then
  `make promote VERSION=<tag> FROM=test TO=prod` (`scripts/promote-env.sh`,
  dry-run by default, `GO=1` to submit) copies the built artifact onward. See
  [docs/design/aipla/v1.0.0-pilot/build-once-artifact-promotion.md](docs/design/aipla/v1.0.0-pilot/build-once-artifact-promotion.md).
  There are **no `test` / `prod` branches** — they were deleted on 2026-07-30
  after sitting at the fork's bootstrap commit for two months and causing a
  wrong "test/prod were never deployed" conclusion. **Never infer an
  environment's state from git refs.**
  **[docs/ops/deployed-urls.md](docs/ops/deployed-urls.md) is the source of truth
  for what is live in each environment.**
- **Cloud Build connection**: `github-voight` in `multivac-deploy-aitana/europe-west1` (authorizer `sunholo-voight-kampff`). v5 still uses the older `github` connection.
- **SA for Cloud Run**: `aitana-v6@{project_id}.iam.gserviceaccount.com`
- **CI gate**: `.github/workflows/ci.yml` — lint + test-fast on PR and push to `dev`.
- **Post-deploy smoke**: both `cloudbuild.yaml` pipelines end with a smoke step that curls critical endpoints and fails the build on any non-200. Run the same checks from a laptop with `./scripts/smoke-deployed.sh [dev|test|prod] [all|frontend|backend]`. Live service URLs are recorded in [docs/ops/deployed-urls.md](docs/ops/deployed-urls.md).
- **Auto-seed on deploy (P1.3, since 2026-07-23):** the Cloud Build pipeline now seeds `backend/skills/templates/**/SKILL.md` → Firestore automatically, as its last step, via the **`aipla-seed-skills` Cloud Run job** (`scripts/deploy-seed-job.sh`, invoked from `cloudbuild.yaml`). The job runs **as the runtime SA (`aipla-v6@`)** and writes Firestore directly through ADC — no HTTP, no ID-token mint — so it sidesteps the old Cloud-Build 403 that made this a manual step. It runs `python -m admin.platform_seed`, which **exits non-zero on any failed template, failing the build** (a bad seed can no longer silently ship). No new IAM: the build already deploys the *service* as `aipla-v6@` (needs `run.admin` + `actAs`), which suffices to create + run the job. **First-deploy caveat:** the very first `dev` build after this merges will create the job; if that build's seed step fails, run `make seed-job ENV=dev` locally to diagnose. The `seed-reminder` CI job's warning is now belt-and-braces.
- **Seed WITHOUT a deploy (manual):** to push a template change live before the next build, `make seed ENV=dev` (= `scripts/seed-platform-skills.sh dev`, the HTTP path) still works. Symptom of a stale seed: "shipped feature works in tests but the deployed app shows the old skill data."

## Key Differences from v5

| v5 | v6 |
|---|---|
| Assistants | Skills |
| Sunholo + Flask | ADK + FastAPI |
| Custom SSE streaming | AG-UI protocol |
| Bespoke rendering | A2UI + MCP Apps |
| LangChain | Removed |
| Custom memory (10 files) | ADK MemoryService |
| Custom content limiting | ADK Artifacts + Compaction |
| first_impression → orchestrator → smart_model | ADK agent loop (one pass) |
| Langfuse v2 SDK | OpenTelemetry → Cloud Trace + Cloud Logging + BigQuery (all internal) |
| Custom TTS | Gemini Live (ADK LiveRunner) |

## Copying Code from v5

When copying v5 code, follow this pattern:
1. Read the v5 file from `<your-v5-source>/`
2. Strip Sunholo imports and dependencies
3. Wrap as ADK FunctionTool if it's a tool
4. Place in the correct v6 directory (see design doc for mapping)
5. Write tests

**Key v5 files to copy (see design doc for full list):**
- `backend/tools/` → `backend/tools/` (wrap as ADK FunctionTools)
- `backend/telegram_service.py` → `backend/channels/telegram.py`
- `backend/email_integration.py` → `backend/channels/email.py`
- `backend/a2a_config.py` → `backend/protocols/a2a.py`
- `backend/tool_permissions.py` → `backend/auth/permissions.py`
- `backend/tools/mcp_servers.py` → `backend/tools/mcp/registry.py`

## Project Skills (`.claude/skills/`)

Project-local skills auto-load when their trigger keywords match. Live in `.claude/skills/<name>/SKILL.md` with optional `resources/` and `scripts/` siblings. Adding a new skill: `~/.claude/skills/skill-builder/scripts/create_skill.sh --project <name> "<description with triggers>"` or invoke the `skill-builder` skill directly.

**AIPLA operational skills** (load when debugging the platform). Every skill named
here exists in `.claude/skills/` — a CI check (`scripts/check-skill-catalogue.sh`)
fails the build if this list ever names one that doesn't:

- **`aitana-adk-testing`** — ADK session/event/artifact inspection via the HTTP endpoints `get_fast_api_app(web=True, ...)` ships. Use when the question is "where do messages live", "did the loader save the artifact", or anything that bypasses the Firestore mirror.
- **`aitana-frontend-verify`** — Drive a real Chrome via the chrome-devtools MCP to verify frontend behaviour static checks can't see (SSE streams, hydration, auth state, DOM after click).
- **`aipla-security-checkup`** (AIPLA-specific) — Triage runbook for the dep-security pile (frontend npm + sandbox npm + backend Python). Load whenever the CI gate's `security-audit` job fails, when the Monday weekly rolling issue surfaces a CVE, or when the user says "run the security audit", "triage dependabot", or "is this gate going to pass". Encodes the reachability rubric (direct prod / transitive / dev-only / deprecated) from the 2026-06-05 sweep + the per-ecosystem command tree + the `npm overrides` conflict pattern. Policy of record: `docs/design/aipla/v1.1.0-feedback/security-monitoring-pipeline.md`.
- **`guide-maintenance`** — keep the user-facing how-to guides in sync with the product. Since 1.1.116 they are **app content** (`frontend/content/guides/<slug>.md` → `/guides/<slug>`), not Quarto documents: no render step, no LaTeX, and the old `/guides/<slug>.html` URLs redirect. Covers screenshot-capture on deployed dev, printing the PDFs from the pages (`make guides-pdf`), seeding the in-product corpus + onboarding tutors, and the staleness check. Load when guides go stale or a documented UI surface changes.

> **Referenced-but-not-present skills.** Earlier drafts of this file named
> `aiplatform-cli`, `aitana-v6-deploy`, `aitana-template-publish`, and
> `cloud-run-diagnostics`. **These are not in `.claude/skills/` — do not try to
> load them.** Their runbooks are being extracted into `docs/ops/runbooks/`
> (audit item P4.3): **dev→test→prod promotion is DONE —
> [docs/ops/runbooks/deploy.md](docs/ops/runbooks/deploy.md) (2026-07-30)**.
> Still unextracted: CLI debugging + token-mint, template publish, Cloud Run
> diagnostics — that knowledge lives in the `aiplatform` CLI README
> (`cli/README.md`) and `cloudbuild*.yaml`.

**Cross-project skills** (used everywhere, not Aitana-specific):

- **`adk-cheatsheet` / `adk-dev-guide` / `adk-eval-guide` / `adk-deploy-guide` / `adk-scaffold`** — ADK API + lifecycle references.
- **`agent-protocols`** — Vendored snapshots of the four-protocol stack the platform speaks: Agent Skills (`SKILL.md` format), AG-UI (streaming transport), A2UI (declarative UI), MCP + MCP Apps (interactive iframes). Load when writing a design doc that touches any of these or when answering *"is this A2UI, MCP App, or AG-UI?"* (they get confused often). References are local files so they survive spec-site outages and are quotable in design docs. Should ship in the upstream template — see [docs/upstream-feedback.md](docs/upstream-feedback.md).
- **`mcp-app-artefact`** (AIPLA-specific) — How to ship a new MCP App artefact (Boldkast sim, future physics sims): the static-artefact path under `infrastructure/mcp-sandbox/artefacts/<name>/v<version>/`, the ADR-013 security gates (200 KB cap, no external fetches, sandboxed iframe + CSP), the decision tree for static-artefact vs dynamic MCP server, the AIPLA-side frontend wiring (shared `SimFrameHeader`, `useSimSnapshotPush`, `frontend/src/_sim-template/` scaffold + `aiplatform sim scaffold <name>` CLI), and the Cloud Build / Cloud Run wiring (`aipla-mcp-sandbox-deploy` trigger, `aipla-v01-sandbox` service). Load whenever the user says "add a sim", "new artefact", "deploy a sandbox iframe", "scaffold a sim", or references Boldkast / LED-Planck / KineBot / jitt-dk / mcp-sandbox.
- **`anatomy`** (vendored third-party, MIT; pinned in its `AIPLA.md`) — Build a crafted, interactive isometric figure of a real apparatus whose working *is* the concept (the upstream `ripple-tank` example is a school ripple tank on a real wave model). A **build-time Claude Code skill for authoring sims**, not a tutor skill: a figure reaches students only by going through `mcp-app-artefact`, and only the smallest Figure size fits the 200 KB artefact cap. **Read `.claude/skills/anatomy/AIPLA.md` first.** Not to be confused with the *AIPLA app* skill `svg-illustrator` (`backend/skills/templates/`), which tutors call at runtime for a chat diagram: mechanics geometry is computed from the physics (`backend/adk/physics_diagram.py`), every diagram is rendered and checked (`backend/adk/svg_preview.py`), and only a checked diagram is ever delivered (`IllustrationCard`).
- **`workbench-element-builder`** (AIPLA-specific) — Wire a new student-facing workbench/activity element (table, calculator, checklist, future ones) so it reaches the tutor on BOTH surfaces: the `useSimSnapshotPush` → iframe-context state push AND the visible `useHumanToolEvents.dispatch` "shared with the AI" trust card. Encodes the decision rule by interaction shape (one-shot → card per action; continuous entry → debounced card; sends a real turn → no card; read-only → no card), copy-paste snippets, test stubs, and an `audit-trust-cards.sh` that flags any element that pushes without carding. Load when adding a workbench element, when "the AI didn't see what the student did", or wiring/debugging the trust card. Exists because the card half kept getting dropped (calculator + table). Recipe of record: `docs/design/aipla/v1.1.0-feedback/activity-elements-palette.md` (steps 4 + 4b).
- **`ui-guidelines-check`** (ported from `platform-source` 2026-11-09) — check UI code against Vercel's web interface guidelines plus AIPLA's own rules (`useT` copy, brand tokens, the `components/ui` kit, 11px floor, auth helper per surface), reporting `file:line – issue → fix`. Scoped to a diff or named files; it does not judge layout or busyness, so a simplification sweep judges that separately.
- **`ui-simplify`** (vendored Impeccable references, Apache 2.0, pinned 2026-11-12) — the judgement `ui-guidelines-check` leaves out: is a screen too busy, and can a non-technical teacher find the next step? One primary action, ≤4 visible choices, icon plus word, no intro that restates its heading, steps for first-time flows, mock up before building. Vendors only Impeccable's distill/clarify/onboard/critique references — no launcher, binary or hook.
- **`design-doc-creator`** — scaffolds new design docs in the right v6.X.Y layout, scores against product axioms, registers in SEQUENCE.md.
- **`sprint-planner` / `sprint-executor` / `sprint-evaluator`** — the planning → execution → quality-check loop for non-trivial work.
- **`skill-builder`** (global) — for creating/optimizing skills like the ones above.

**These skills expand as the project grows.** When a recurring debug task or workflow emerges that's worth >10 minutes per session of re-derivation (auth incantations, multi-step CLI sequences, architecture lookups), it's signal to add a new skill or extend an existing one — invoke `skill-builder` to do it cleanly. New skills must be added to the catalogue above (the CI check enforces the reverse: no catalogue entry may name a missing skill).

## ADK Development

### ADK MCP Server (installed globally)
The ADK MCP server provides deep ADK expertise via `search_code` and `read_docs` tools.
Skills available: `/adk-scaffold`, `/adk-cheatsheet`, `/adk-dev-guide`, `/adk-eval-guide`, `/adk-deploy-guide`

### ADK Patterns (from reference scaffold)
- Agent definition: `google.adk.agents.Agent` with `google.adk.models.Gemini`
- App wrapper: `google.adk.apps.App`
- FastAPI integration: `google.adk.cli.fast_api.get_fast_api_app()`
- Testing: `google.adk.runners.Runner` with `InMemorySessionService`
- Evaluation: `adk eval` CLI with evalsets and rubric-based scoring

### ADK Reference Project

## Design Documents

- `docs/design/v5.0.0/migration-to-v6.md` — Full migration plan (v5 → v6 decisions, feature map, architecture)
- `docs/design/v6.0.0/` — v6.0.0 core bring-up sprint (see SEQUENCE.md for build order)
- `docs/design/v6.1.0/` — v6.1.0 channels, CLI, MCP apps
- `docs/design/v6.2.0/` — v6.2.0 DB tooling, v5 migration, agent CLI
- `docs/vendor/` — External documentation (ADK MCP guide, etc.)

## Testing

### Backend
```bash
cd backend
make test-fast         # Fast CI tests
make test              # All tests
make eval              # ADK evaluation
```

### Frontend
```bash
cd frontend
npm run test:run       # Vitest
npm run quality:check  # Full quality check
```

### Test Organization
- `backend/tests/unit/` — Unit tests for models, utils
- `backend/tests/integration/` — Integration tests (require GCP)
- `backend/tests/eval/` — ADK evaluation sets and config
- `frontend/src/**/__tests__/` — Component and hook tests

## Code Style

### Backend (Python)
- See `backend/CLAUDE.md` for Python-specific guidelines
- Use `ruff` for linting and formatting
- Type hints on all function signatures
- Async/await for all I/O operations

### Frontend (TypeScript)
- TypeScript strict mode
- React hooks for state/effects
- Radix UI + Tailwind for components
- Follow v5 patterns (copied from `src/contexts/`, `src/components/`)

## Automation Principle

Any local workflow that requires more than one manual step — setting env vars, running commands across directories, starting multiple processes — **must have a script or `make` target**. Never document a multi-step manual process without automating it.

| Task | Command |
|------|---------|
| Start local dev servers | `make dev` |
| **Seed SKILL.md templates → Firestore** — *automatic on deploy since P1.3* (Cloud Build runs the `aipla-seed-skills` job) | `make seed-job ENV=dev` (job path, same as CI) · `make seed ENV=dev` (HTTP path, seed without a deploy) |
| **(Re)assert demo student join codes (e.g. `aipla-demo-1`) — manual, like seed; demo codes lapse on TTL/clean-slate** | `make seed-demo-codes ENV=dev` |
| **Seed the in-product how-to guides** (shared corpus + platform-owned onboarding tutors) — manual, per env, NOT part of any deploy. Runs as the env runtime SA via `/api/admin/guide-corpus/*` (no person's account). Dry run unless `GO=1`; idempotent (an unchanged PDF writes nothing), so re-run to publish updated guides; `GUIDE_EXCLUDE=<slug>` leaves an unreleased guide out | `make seed-guide-corpus ENV=prod [GUIDE_EXCLUDE=t5-introduce-the-tutor] [GO=1]` |
| Smoke-test proxy bridge | `make proxy-check` |
| Verify chat-log pipeline e2e (join → turn → BigQuery) | `make verify-chat-logs GROUP=<code> ENV=<env>` |
| Backend tests (fast) | `cd backend && make test-fast` |
| Frontend quality check (inner dev loop, no tests) | `cd frontend && npm run quality:check:fast` |
| **Frontend pre-push CI parity (tests + build)** | `cd frontend && npm run quality:check` |
| **Backend pre-push CI parity (lint + format + tests)** | `cd backend && make lint && make test-fast` |
| **Who holds a role on an env?** (researcher / admin / programme-admin — claims are per-env and never sync) | `make list-roles ENV=prod` · one person: `make check-role ENV=prod UID=<email>` |
| **Switch the Sim workshop on for a teacher** — the locked page's "ask" button mails M; that mail is the request (not in `list-requests`). Researchers can also flip it on `/teacher/programme` → Register. Email must be on the register; `OFF=1` switches it off | `make sim-workshop ENV=prod EMAIL="<email> <email>"` (`users set-feature`; `list-access` shows a FEATURES column) |
| **Grant or revoke the researcher claim on ONE env** — token minted for you; a bare `aiplatform users grant-researcher` 403s from a laptop | `make grant-researcher ENV=prod UID=<email>` (`scripts/aiplatform-admin.sh <env> <users verb…>` for the other verbs) |
| **Verify the IAM posture** — state cannot witness its own correctness | `make check-iam-posture` |
| **Plan the infra layer** (also runs on every push to `dev` touching `infrastructure/env/**`) | `make tf-plan ENV=test\|prod` |
| **Apply the infra layer** — Cloud Build, as `aipla-terraform@`, not your laptop | `make tf-apply ENV=test\|prod GO=1` |
| Install the `aiplatform` CLI globally | `make cli-install` |
| Verify the `aiplatform` CLI works end-to-end | `make cli-selftest` |
| **Is a sim really live on a deployed env?** (sandbox + `/vendor` libs + the teacher catalogue, signed in as the test teacher, which exists on all three envs) | `make smoke-sim ENV=test ID=<id>` |
| **Screenshot the built-in sims** (picker / activity thumbnails, and what the activity co-pilot's `describe_sim` looks at) — re-run after a sim's look changes; `test_artefact_screenshots.py` fails while a live sim has none | `make sim-screenshots [ID=<id>]` (`scripts/sim-screenshots.sh` → `backend/artefacts/screenshots/`) |
| Scaffold a new sim's frontend wiring | `aiplatform sim scaffold <name>` (uses `frontend/src/_sim-template/`; see `mcp-app-artefact` skill) |
| **Run the CI dep-security gate locally** (before pushing dep changes) | `make security-check` (invokes the same `scripts/security-check.sh` the CI gate runs — see `aipla-security-checkup` skill for triage rubric) |
| **Run the trust-card footgun gate locally** (after adding/editing a workspace element) | `make audit-trust-cards` (same `scripts/audit-trust-cards.sh` the CI `local-mode-safety` job runs — see `workbench-element-builder` skill) |
| **Check Cloud Build step scripts before pushing a pipeline edit** | `make check-cloudbuild` (same script the CI `local-mode-safety` job runs) |
| **Check the literature corpus stays out of student turns** (after touching RAG or agent wiring) | `make check-literature-isolation` (same `scripts/check-literature-corpus-isolation.sh` the CI `local-mode-safety` job runs) |
| **Check no backend model stores a student's identity** (after adding a field to `backend/db/models/`) | `make check-student-identity` (same `scripts/check-student-identity-fields.py` + its fixture test the CI `local-mode-safety` job runs) |
| **Check every Next.js route is actually tracked by git** (after adding a route directory) | `make check-routes-tracked` (same `scripts/check-app-routes-tracked.sh` the CI `local-mode-safety` job runs) |
| **Check no model call bypasses the registry** (after adding any LLM call) — one-shot calls go through `llm.generate(purpose=...)`; the provider per purpose is `purposes:` in `backend/config/models.yaml` | `make check-model-calls` (same `scripts/check-direct-model-calls.py` + its fixture test the CI `local-mode-safety` job runs) |
| **Run the brand-drift gate locally** (after touching /project or any brand colour) | `make check-brand-literals` (same `scripts/check-brand-literals.sh` the CI `local-mode-safety` job runs) |
| **Run the localisation gate locally** (after touching a student surface's copy) — student UI text lives in `frontend/messages/{da,en}/`, read with `useT()` from `@/i18n` | `make check-i18n` (same `scripts/check-i18n-literals.sh` the CI `local-mode-safety` job runs) |
| **Check the how-to guides** (front matter, stranded translations, missing screenshots; CI-gated) and whether a documented surface changed under them | `make check-guides` · `make guide-staleness` (the `check-guide-nav` / `guides-publish` targets this row once named were retired with the Quarto guides in 1.1.116) |
| **Republish the sim authoring prompt** (after editing `.claude/skills/mcp-app-artefact/resources/authoring-prompt.md`) — the `/project/build-a-simulation` page and `/sim-authoring-prompt.txt` are generated from it | `make sim-prompt` (`make check-sim-prompt` is the CI gate) |
| **Is a deployed env healthy?** — every warning/error from the last HOURS sorted into PROBLEMS / LOOK AT / RECOVERED / KNOWN / NOISE (bot probes for `/.env` etc. are ~95% of prod WARNINGs and bury the rest), plus browser errors and sim checks. Read-only; exit 1 on problems, 2 if the logs could not be read (never "healthy" by default). When a line turns out harmless, add a rule WITH its reason to `scripts/log_health.py` | `make log-health ENV=prod [HOURS=24]` (`scripts/log_health.py`, tests `make test-log-health`) |
| **What screen sizes are people using?** — read-only viewport-width × surface distribution (plus DPR, pointer) from the `aipla_client_env` beacons in Cloud Logging | `make screen-sizes ENV=prod [DAYS=30] [DRY_RUN=1]` (`scripts/screen-sizes.sh`) |
| **Does what a student typed into a sim survive closing and reopening it?** (1.1.160 M1, the 2026-11-23 bug) — a headless Chromium joins as a group, types into the sim, closes, reopens, reads it back; prints `survived` and how many iframe loads the close/reopen caused (0 = kept alive). Throwaway activity in the test teacher's smoke class, deleted after; one tutor greeting per run. Run it after any change to the student workspace or a sim frame | `make smoke-sim-reopen ENV=prod` · other sim: `SIM=<built-in id> FIELD='<css selector>'` (`scripts/smoke-sim-reopen.sh`) |
| **Does a group-talk tutor (Accountable Talk) hear what the group SAID?** — a `say`-spoken sentence goes through the real recording upload + STT in the test teacher's "Smoke: group talk" class (recording on, group_talk tutor), then the tutor is asked what the group said and must name it. One STT call + one tutor turn; erases the recording and the activity after. macOS only | `make smoke-group-talk ENV=test` (`scripts/smoke-group-talk.sh`) |
| **Does a teacher's "student view" (layout) reach the student on a deployed env?** — test teacher saves an activity per view, a joined group reads it back from `/active`. No model call; deletes what it creates | `make smoke-student-view ENV=dev` (`scripts/smoke-student-view.sh`) |
| **Did students' photos upload?** — what the BROWSER decided for each picked photo (staged, blocked by the on-device person screen, over the cap, not an image, unreadable), by device type, MIME and version, from the `aipla_client_upload` beacons. The server sees only what arrives; this is the other half. Rows exist from the release after 2026-11-09 | `make upload-outcomes ENV=prod [DAYS=14]` (`scripts/upload-outcomes.sh`) |
| **Is UCloud AI (SDU, Denmark) usable?** — key + base URL, served names vs `models.yaml`, a raw streamed completion, one ADK turn with a tool call, two `llm.generate` one-shot calls. Reads `UCLOUD_AI_*` from env / `backend/.env`; costs a few thousand tokens. Getting the key and putting it on an env: [docs/ops/runbooks/ucloud-ai.md](docs/ops/runbooks/ucloud-ai.md) | `make ucloud-smoke [MODEL=ucloud/<name>]` (`backend/scripts/ucloud_ai_smoke.py`) |
| **Release notes for Teams** — teacher-readable Markdown from conventional-commit subjects, one section per tag, grouped Teachers / Students / Researchers / Behind the scenes; `docs:`/`test:`/`chore:` left out unless `ALL=1`. Deterministic first draft, edit before posting | `make release-notes FROM=v0.1.69 TO=v0.1.74` (`TO` defaults to `HEAD`; `scripts/release_notes.py`, tests `make test-release-notes`) |
| **Restore join codes an old Revoke hard-deleted** (1.1.146) — writes tombstones so their sessions are reviewable again; the codes stay revoked. Dry-run by default; `ENV=prod` without `CLASS=` refused unless `FORCE=1`; idempotent; never deletes | `make repair-revoked-codes ENV=prod CLASS=<id> [GO=1]` (`backend/scripts/repair_revoked_group_codes.py`) |
| **Make test/dev teach what prod teaches** — copy researcher tutor→framework assignments (Firestore is per-env; prod is the source of truth). Dry-run by default; `PRUNE=1` removes target-only rows; `TO=prod` refused without `FORCE=1`. `make deploy-status` prints the `assign` line + ASSIGNMENT DRIFT | `make sync-tutor-assignments FROM=prod TO=test [GO=1]` (`backend/scripts/sync_tutor_assignments.py`) |

When adding a new workflow, add it to `scripts/` and the root `Makefile` in the same PR.

> **Pre-push gotcha:** `npm run quality:check:fast` runs lint + typecheck
> + auth-fetch but NOT tests. `make lint` runs ruff check + format-check
> but NOT pytest. If you've touched backend/frontend code and are about
> to push, use the **CI parity** rows above. The faster checks are for
> inner-loop iteration. The LOCAL-MODE-AND-FORK sprint shipped 9 dev
> commits before noticing CI was red because it relied on the fast
> variants.

## Footguns & their guards

The bugs this repo has shipped repeatedly. Each row says whether a machine catches
it (**enforced**) or you must remember (**manual**). The handover goal is to drive
every row to *enforced* — see `docs/design/aipla/v1.1.0-feedback/handover-maintainability-audit.md` (P1).

| Footgun | Symptom | Guard | Status |
|---|---|---|---|
| **Dual-auth wrong token (frontend)** | student calls a teacher-auth helper → 401 | pick `fetchWithAuth` (student/group) vs `fetchWithTeacherAuth` (Firebase) by surface; dual-audience endpoints let the caller pick | **partly enforced** — eslint `no-restricted-imports` (`frontend/.eslintrc.json`) fences teacher (`app/teacher`, `components/teacher`) and student (`app/lessons`, `app/chat`, `components/{workspace,chat,doc-browser,protocols}`) surface dirs against the wrong helper (P1.1 Step 1); the role-typed `api.student.*`/`api.teacher.*` client (Step 2) is the remaining follow-on |
| **Dual-auth teacher gate (backend)** | divergent "is this a teacher?" predicates | one `auth.guards.assert_teacher` (predicate `not user.is_teacher`); students carry a group JWT | **partly enforced** — curriculum + teacher_prefs migrated (2026-07-22); `test_dual_auth_rejection` nets it |
| **Route imports the Firebase-ONLY `get_current_user`** | every anonymous-group student 401s "Invalid token" on that endpoint — unrecoverably, because the token is fine. Diagnostic signature: one endpoint 401s while `/api/auth/group/pulse` 200s for the SAME group, SAME token | import from `auth` (the dispatcher), never `auth.firebase_auth`; `scripts/check-auth-dispatcher.sh` (`make check-auth-dispatcher`) | **enforced** (CI `local-mode-safety`, 2026-08-14) — writing/checklist/concept progress all had it; student writing autosave 401'd on prod for every group, so text lived only in a tab-scoped buffer and died with the tab. **Each route's tests `dependency_overrides` the same wrong symbol the route imports, so they pass in lockstep with the bug** — only a REAL minted group token through the REAL dispatcher witnesses it (`tests/api_tests/test_dual_auth_rejection.py`) |
| **Seed after SKILL.md change** | "works in tests, deployed app shows old skill data" | Cloud Build post-deploy `aipla-seed-skills` job (`scripts/deploy-seed-job.sh`); `make seed`/`make seed-job` for no-deploy seeds | **enforced** — on BOTH pipelines since 2026-08-04, and a failed seed reds the build. `cloudbuild.yaml` had it from P1.3 but `cloudbuild.promote.yaml` never did, and prod is reached only by promote — so prod's skill docs sat frozen at its 2026-07-28 env cut for a week |
| **Client-rendered tool result not allow-listed** | a student's card (checklist mark, checkpoint) silently stops rendering — no error, no log line, because the SSE filter replaced the result with the redaction sentinel | anything the client parses by `tc.name` must be in `_CLIENT_RENDER_TOOLS`; `scripts/check-stream-render-allowlist.sh` (`make check-stream-allowlist`) | **enforced** (CI `local-mode-safety`, 1.1.101 2026-09-08) — inverting the filter's default to deny-unless-declared turned a pre-existing accident into a regression: `mark_checklist_item` is outside `TOOL_REGISTRY`, so the OLD rule passed it as an "unknown name", the same loophole that let teacher-authored tools through. Caught by hand between test and prod |
| **Trust card dropped** | tutor gets element state but student sees no "shared with AI" card | `scripts/audit-trust-cards.sh` (`make audit-trust-cards`) | **enforced** (CI `local-mode-safety` job, P1.4) |
| **Single-`$` shell var in a Cloud Build step** | build dies at SUBMIT with "key in the template is not a valid built-in substitution" — and only on the pipeline you edited, which for promote means only when you next ship to prod | `scripts/check-cloudbuild-substitutions.py` (`make check-cloudbuild`) | **enforced** (CI `local-mode-safety` job) — a *comment* naming a shell variable broke the first v0.1.9 promote on 2026-08-04; Cloud Build never gets as far as bash, so comments are not comments |
| **Full-overwrite activity POST** | partial payload silently wipes activity data | send the COMPLETE element+sim payload; `useActivityBuilder.elementPayload()` | **partly enforced** — `useActivityBuilder.test.ts` nets the FE; backend twin is P1.5 |
| **CLI installs a stale build** | new `aiplatform` commands missing | `make cli-install` bakes in `--no-cache` | **enforced** |
| **Group code used on the wrong environment** | student enters a valid code, gets 401 "code not found" — the code was minted in a *different* env (Firestore is per-project) | `GET /api/environment` (runtime, never build-time) + `EnvironmentBanner` names dev/test on every page; the class page hands out a full join **link** (`…/group?code=`), not a bare code | **partly enforced** — the label + link are shipped; nothing *stops* a teacher reading a code aloud. Cost a teacher ~2h on 2026-08-04 |
| **CLAUDE.md names a missing skill** | agent told to load a skill that doesn't exist | `scripts/check-skill-catalogue.sh` | **enforced** (CI `local-mode-safety` job) |
| **New public page ships with no footer** | a framing surface has no route to privacy/terms/credits | put the route in `src/app/(site)/` — the group layout renders `SiteFooter` structurally; own-shell surfaces (`/teacher`, `/lessons`) mount it themselves | **enforced** (1.1.74) — `route-chrome-coverage.test.ts` fails by filename on a public page outside the group, and separately asserts `/chat/*` still renders none. Per-page mounting had already been forgotten on `/guides` and `/lessons` |
| **Brand colour hardcoded instead of tokenised** | two brand primaries in one app | use `bg-brand`/`text-brand`/`primary` (KU red `#901A1E`), never a `red-*` literal on a brand surface | **enforced** (1.1.74) — `scripts/check-brand-literals.sh` (`make check-brand-literals`). `--primary` was the inherited Sunholo **orange** while `/project` hardcoded KU red, so the homepage CTA and `/project`'s CTA were different colours under the same KU coat-of-arms. Semantic reds (error, recording) are allowlisted by name + reason. Dark mode carries a **lightened** brand because KU red scores only ~2.2:1 on the dark background — `brand-contrast.test.ts` asserts both modes |
| **User-facing text hardcoded inline in JSX / prompt prose / a sim** | a translator cannot reach it without a code change; an English activity shows Danish buttons; the deferred i18n grows by every string written | **language is data, text is content, neither is code** — new UI copy goes in a `const copy = {…}` object at the top of the component (or `t()` once the message layer reaches that surface), never inline in JSX; every new content surface ships with a locale axis (`<slug>.md` + `<slug>.da.md`, the guides' shape); language is CHOSEN, never `navigator.language`: the students' language is `activity.language` (wins inside an activity), the person's own is the DA | EN switch (`useUserLocale()`, remembered in this browser, everywhere else); prompt prose never bakes a language in (the directive comes from config); a sim carries its strings in one object. Full rule: [1.1.108 content-localisation](docs/design/aipla/v1.1.0-feedback/content-localisation.md) M4 | **enforced for student surfaces** (1.1.108 M0a, 2026-09-28) — student UI reads `frontend/messages/{da,en}/*.json` via `useT()` from `@/i18n`, locale from `activity.language`; `scripts/check-i18n-literals.sh` (`make check-i18n`, CI `local-mode-safety`) fails on æ/ø/å in code there — it failed with 62 hits on the pre-extraction tree. **Teacher surfaces enforced too since M2 (2026-09-30)** — `components/teacher` + `app/teacher` in the guard. Before M0 ~213 Danish literals sat inline because nothing said not to. SH's first-contact reaction on prod was *the Danish is confusing*, and the ~2–3d i18n estimate from August has held only because two people wrote every string; that ends when AD starts |
| **Terraform reports success having done nothing** | state says a hardening is applied; the project disagrees; `plan` says "No changes" forever | `scripts/check-iam-posture.sh` (`make check-iam-posture`) compares DEPLOYED IAM against what the posture requires | **manual** — `google_project_default_service_accounts` did exactly this on 2026-08-03 (`service_accounts = {}`, SA left enabled with `roles/editor`) |
| **A checker answers when it could not read its subject** | `make deploy-status` reports "test and prod are level" having read nothing — the *reassuring* answer is the one a broken read produces | never let a read failure fall into the same bucket as a real value; `deploy-status.sh` classifies "Cannot find service" (→ `(not deployed)`) apart from auth/permission (→ `(CANNOT READ)`, no verdict, exit 1), and prints the account it used | **enforced for `deploy-status`** (2026-08-13) — `2>/dev/null` turned PERMISSION_DENIED into an empty image string → `(not deployed)` on all three envs, and two of those compare EQUAL. Under the wrong gcloud account it declared parity it had not checked, in the script written *because* the promote step must not trust an unverified number. Audit any other `2>/dev/null` before trusting its verdict. **Third instance, 2026-10-12:** `audit_artefact.sh`'s gate 1 (*no external fetches*) used a `(?!…)` lookahead that POSIX `grep -E` rejects; grep exited 2, `2>/dev/null` hid it, and the empty output read as a pass — so the gate never checked anything for the life of the skill. The gates now live once in `backend/sim_gates/` with a broken fixture per gate (`test_sim_gates.py`) **Second instance, 2026-08-18:** the spend gate could not tell "this group has no owner" from "Firestore did not answer", so neither could fail closed without the other taking every lesson down on a blip. `auth.spend_authority` now raises on unreadable and refuses only on a real answer |
| **Anything per-env in `cloudbuild.yaml` needs a `cloudbuild.promote.yaml` twin** | a per-env value corrected on the deploy path never reaches prod — prod is reached only by `make promote`. **Fourth instance, found 2026-09-01: `firestore.rules` itself.** `cloudbuild.yaml` runs `firebase deploy --only firestore:rules,firestore:indexes`; promote runs nothing of the kind, so **security rules cannot reach prod by any pipeline**. Live rulesets confirm it — dev and test 2026-08-31, prod **2026-07-30**. No known exposure (Firestore default-denies and both undelivered changes are hardening: ACCESS-1 M4's explicit deny on `teacher_access`/`access_requests`, and P4.4's claim-based `isAdmin`), but a rules change that actually granted or restricted something would drift silently | promote re-stamps per-env **env vars** (`APP_VERSION`, `MCP_WIDGET_DOMAIN`, guarded non-empty) **and** passes per-env **build-args** (`_AIPLA_HELP`, `_AUTHORING_COPILOT`, `_CONCEPT_MAP`) — both halves matter, and it runs the seed job | **partly enforced** — the guard covers today's values; a new `--set-env-vars` or `--build-arg` in `cloudbuild.yaml` without a promote twin re-opens it. Bitten three ways: `MCP_WIDGET_DOMAIN` sat on DEV's origin in prod until 2026-08-04; the feature flags were never passed at all, so no tfvar could light up prod; and the seed step was missing entirely |
| **A money gate joins on a denormalised field** | every teacher reads as UNCAPPED and every student's owner reads as "not on the register" — and both silently mean ALLOW. `users list-access` looks perfectly correct; only the `uid` column is null | one join, `db.teacher_access.grant_for_uid`, which falls back from the uid index to the register's email primary key and stamps on the way through; `scripts/backfill_register_uids.py` fills existing rows | **partly enforced** (2026-08-18) — 17 of 18 prod rows had `uid: null` because it was written only on a tier CHANGE, and a teacher granted while already signed in never changes tier, so the rows that got stamped were exactly the ones nobody used. The cap had never bound for anyone: 30 days of logs, zero `budget.block`. Regression tests net both halves; nothing stops a NEW gate re-deriving its own `("uid", "==", …)` query. **Spend was also metered under the CALLER** (a group code) while the cap was resolved through the payer, so a teacher got one full cap per class — only a test with TWO group codes can see that |
| **A startup dependency on something no code reads** | instances fail to start on an infra blip, for a resource the app never touches. Prod was unstartable ~8h on 2026-08-28/29 on `volume (type: gcs, name: gcs_config): mount operation failed` | before adding a volume/mount/secret to a deploy step, grep that something reads it; `_CONFIG_FOLDER=/gcs_config` was inherited from Sunholo v5 at the fork's initial commit and read by nothing for three months, over three EMPTY buckets | **manual** — removing it from the pipelines is only half: `gcloud run deploy` AND `services update` both preserve volumes they are not told to drop, so a live service keeps one long after the YAML forgets it. Prod never had it in `cloudbuild.promote.yaml` at all and carried it anyway, inherited from its env cut |
| **A `.gitignore` rule swallows a source directory** | a route ships a nav link to a page that was never committed — and ten tests stop being counted. `git add` refuses it on stderr among other output, **`git commit` succeeds**, `git status` looks clean, and the build stays green because a missing route is not a compile error | anchor directory rules to the repo root (`/logs/`, not `logs/`); `scripts/check-app-routes-tracked.sh` (`make check-routes-tracked`) fails on any app-router page/layout/route/test that git ignores, or (in CI) that is present but untracked | **enforced** (CI `local-mode-safety`, 1.1.109 2026-09-11) — an unanchored `logs/`, meant for log output, matched `frontend/src/app/teacher/research/logs/`. Git applies such a pattern at EVERY depth. The rule was protecting nothing: the only non-vendored match in the tree was that route. ⚠️ **The class is still live** — `dist/`, `build/`, `coverage/` and `htmlcov/` are all still unanchored, and a route by any of those names vanishes identically; they are not anchored speculatively because nested build output may legitimately rely on the loose match, so the guard checks the *outcome* rather than enumerating causes |
| **A second RAG corpus reachable from the wrong audience** | a tutor quotes a copyrighted journal paper at a 16-year-old; or the tutor's prompt starts differing turn to turn, so it can no longer be checked against the paper it claims to implement | AIPLA has TWO corpora with opposite audiences — **curriculum** (student-reachable by design, scoped per activity) and **literature** (researcher authoring only). `db/literature_corpus.py` exposes **no tool builder**, so there is nothing for an agent to be handed; `scripts/check-literature-corpus-isolation.sh` (`make check-literature-isolation`) fails on an import from the agent path, or on that module growing a tool builder | **enforced** (CI `local-mode-safety`, 1.1.110 2026-09-11) — the separation is structural rather than a policy anyone has to remember. ⚠️ Grounding the tutor in the literature would destroy the reviewability the framework layer exists for: retrieval makes the prompt differ per turn, and "hold the prompt against the paper" needs it to be the same thing every time |
| **A student's name stored server-side** | a convenience field (`student_name`, `names`, a `roster` on a class) quietly rebuilds the code→person map ADR-001 removed — and with it names in the chat logs, BigQuery and research reports, in the middle of a data-agreement negotiation that property simplifies | names against codes live in the teacher's BROWSER only (1.1.137: localStorage + the teacher's own Excel file). Storing them needs JB + a DPIA decision, an ADR-001 revision and UCPH IT informed, recorded as a line in `scripts/student-identity-allowlist.txt` whose reason cites the DPIA. `scripts/check-student-identity-fields.py` (`make check-student-identity`) fails on any model field or alias under `backend/db/models/` that tokenises to student+name / names / roster / pupil / elev(er) / first/last/full name | **enforced** (CI `local-mode-safety`, 1.1.137 §Guard 2026-10-26) — checks every model, not only class/group records: a roster hung off anything is the same map. `scripts/tests/test_check_student_identity.py` plants each shape and asserts the check FAILS, so the guard is witnessed, not assumed |
| **A resolver ships with one consumer** | the abstraction is correct, its unit tests pass, and the feature is a no-op — a teacher picks a tutor and the student sees the old one. The *bundling* claim is the tell: four axes promised, one wired | before calling a bundling abstraction shipped, name every read site the bundle claims to own and assert each END-TO-END; `test_class_tutor_reaches_the_student.py` does it per axis | **enforced for the tutor bundle** (1.1.112 2026-09-14) — ⚠️ **except the tone axis** (found 2026-12-08, [1.1.171](docs/design/aipla/v2.1.0-extension/tutor-prompt-coherence.md)): its check calls `inject_interaction_style_preamble` directly, a function 1.1.111 had already taken out of the prompt chain, so it proves a dead function. `interaction_style` reaches no prompt today — 1.1.91's `resolve_teaching` honoured the class tutor and `test_tutor_resolution.py` proved it in 100+ green lines, but its ONLY consumer was the chat-log stamp + the framework preamble. Name/avatar, voice and tone went on reading `class.persona`, which `update_class_tutor` never writes — and since no base tutor carries a framework *by design*, picking any tutor a teacher can select changed **nothing**. `d05500d2` had already removed the old persona panel, so prod had no working control at all for four days. ⚠️ A test seeding only a tutor PASSES against this bug: the persona chain falls through to the global default, which is Sofie. The stored fields must CONFLICT to witness it. Same shape as the dropped trust card and the missing promote twin — a two-ended wiring where one end is invisible from the end you are looking at |
| **A whole stack ships with the control unmounted** | the endpoint works, the API client has a passing test, and the user cannot do the thing — "I can not find a way to do that" | `scripts/check-client-api-mounted.sh` (`make check-client-api`) fails on any exported API-client function with no call site outside the client and its tests; deliberate exceptions live in `scripts/client-api-unmounted-allowlist.txt` **with a reason each** | **enforced** (CI `local-mode-safety`, 1.1.135 2026-09-29) — was manual, and manual is what let it recur. ⚠️ **A TEST IS NOT A CALL SITE**, which is why test files are excluded: "a test on the client function proves the client function". The first mechanical run found **seven** unmounted exports, six never noticed — including `revokeGroupCode` (a teacher whose join code leaks cannot revoke it) and `clearTutorFramework` (its `set` sibling is mounted, so an approach can be given to a tutor and never taken away). It was written because a HAND audit of this same question, days earlier, got it wrong in both directions: reported `createCustomApproach` as unmounted when it is mounted and tested, and missed all six real ones (1.1.112 2026-09-14; **second instance 1.1.123 2026-09-21** — ALS-SHARE M3b's researcher edit/unpublish/delete on any activity shipped as a *backend* milestone on 2026-06-26 and had no call site for three months, while three pages and the researcher guide said *read-only*; JB asked whether it was possible) — `PATCH /api/classes/{id}` has accepted `{name, description, cohort}` since the permission model landed, so a teacher who mistyped a class name had no way to correct it for months. A test on the client function proves the client function. ⚠️ The tempting workaround is worse than the fix: duplicate-and-delete re-mints group codes (killing every join link already handed out) and splits one class's logs and rubric runs across two `class_id`s — append-only is right for *claims*, not for a label on a container |
| **A bare scalar next to `UploadFile` is a QUERY parameter** | the client sends `skill_id` as a multipart form field, FastAPI reads `skill_id: str = ""` from the query string, the field is silently `""`, the upload returns **200**, and the file never appears — because the list filters on the field that was dropped. Each half has green tests; only the join fails | declare form fields `Annotated[str, Form()]`; and for any upload→list pair, one test that drives BOTH routes against ONE store with the frontend's exact field name (`test_upload_reaches_the_workbench_list.py`) | **enforced for documents** (1.1.121, 2026-09-16) — every workbench upload since the fork's initial commit was stored with `skillId=""`; 14 orphan rows in prod across three student groups. ⚠️ **The triage was wrong twice because of a second footgun:** the "zero requests reached the route" finding was a log query filtered on the *group*, a field the access-log line does not carry — the same "a checker answers when it could not read its subject" shape as `deploy-status`. When a server-side log query returns nothing, re-run it **unfiltered** before concluding the request never arrived |
| **Blocking I/O inside an `async def` route** | a researcher opens a dashboard and a student's tutor reply stalls for a minute with no error — every stream on the instance freezes, because uvicorn runs `--workers 1` and the loop is blocked. The stalled route itself looks merely slow | synchronous BigQuery / heavy Firestore work in an `async def` goes through `await asyncio.to_thread(...)` (`CACHE.aget_or_compute` for insights); `db.bigquery.run_query` logs `run_query on the event loop` with the caller's stack if you forget; `test_blocking_queries_off_the_loop.py` drives the real route beside a `/ping` | **partly enforced** (1.1.131, 2026-09-22) — `insights/compare?scope=all` held the loop 59 s during a 1st-year class; the student re-sent. The runtime log catches BigQuery only; a long synchronous Firestore scan in an `async def` is the same bug and nothing flags it |
| **A test passes on the laptop and fails in CI because of the Node version** | green locally, red `ci-gate-frontend`, and dev silently stops deploying — five builds in a row on 2026-09-30 | the laptop runs Node 26, CI runs **Node 22** (`cloudbuild.yaml` `node:22`). Node ≥ 25 ships a global `localStorage` that **shadows jsdom's**, so storage never persists between tests locally; on Node 22 it DOES persist across a file's tests. A page that remembers UI state in `localStorage` then leaks it from one test into the next. Give such tests a fresh in-memory `localStorage` per test (the `Object.defineProperty(window, "localStorage", …)` shape used across `__tests__`); before pushing a storage-touching change, run the suite on an older Node: **`make test-frontend-ci-node`** (added 2026-09-30 — it finds node@20/node@22 itself and skips with a clear message if neither is installed, so it is a command rather than an incantation to remember) | **manual** — and **check the dev build after every push** (`gcloud builds list --project=aipla-dev-2026 --region=europe-north1`): a red gate means nothing after it deploys, and nobody is paged. The first "fix" here blamed a fetch race and changed nothing; reproducing on the CI's Node would have found it in one run |
| **Revoke hard-deleted the binding; evidence disappeared from every class surface** | a teacher tidies up join codes after a lesson and a researcher can no longer review those sessions — the conversations are intact in BigQuery, but the class page, recent sessions, insights KPIs and progress all silently drop the group (fewer groups, no error), and the owner's group timeline 404s | **Revoke ends access, never evidence.** `revoke_group_code` writes a TOMBSTONE (`anon_groups/<code>` keeps `classId`, gains `revoked`) and the code STAYS in `Class.groupCodes`, also listed in `revokedGroupCodes`. Evidence surfaces read `group_codes`; LIVE surfaces (joinable list, reset, live signals, onboarding) read `Class.active_group_codes` / `activeGroupCodes()`. Mint refuses any string whose `anon_groups` doc exists. Codes revoked before the fix: `make repair-revoked-codes` | **enforced** (1.1.146) — `test_research_survives_code_revocation.py` drives a real group token through the real dispatcher. ⚠️ The direction is deliberate: a live surface that forgets to filter shows a revoked code a teacher SEES; an evidence surface reading a filtered list would under-count a research table plausibly. Never add an `evidence_group_codes` beside `groupCodes` — that inverts it |
| **A model call hardcoded to one provider** | "what still goes to Google?" can only be answered by grepping, and moving a call to UCloud AI (Denmark) means editing code at every site. Ten modules each built their own `genai.Client(vertexai=True)` | agent turns → `adk.agent.resolve_model`; **everything else → `llm.generate(purpose=...)`**, model per purpose in models.yaml `purposes` (env `<PURPOSE>_MODEL` overrides), provider from the registry entry. A new kind of call adds a key to `config.models.PURPOSES` | **enforced** (CI `local-mode-safety`, 2026-10-26) — `scripts/check-direct-model-calls.py` (`make check-model-calls`) fails on `genai.Client` / `litellm.completion` outside `backend/llm/` (voice/, scripts/, tests/ allowlisted with reasons). ⚠️ The OpenAI-compatible route **refuses PDFs** (images only) and pads `max_output_tokens` by 4096 for reasoning: a GLM title spent 334 tokens on a 6-word answer |
| **Google narrows a predefined role under us** | every tutor chat 403s on `aiplatform.sessions.list` with no deploy and no IAM change of ours — the binding is still there, it just no longer grants what it did | `roles/aiplatform.sessionUser` on the runtime SA (Terraform `runtime_roles`, `bootstrap-aipla-dev.sh`); `make check-iam-posture` checks the runtime SA holds `sessionUser`, and from a laptop also **calls `sessions.list` AS the runtime SA** (CI's `aipla-terraform@` cannot impersonate it, so the post-apply check prints a named SKIP for that half) | **partly enforced** (2026-12-07) — Google moved the session permissions out of `aiplatform.user` and enforced it per project: prod from 2026-12-05 21:48 UTC (two days of failed chats, found mid-demo), test ~2026-12-07 12:45; dev had not flipped yet but holds the role too. The role is in Terraform state on test and prod. A role-presence check passed throughout, which is why the laptop run makes the real call. The posture check runs after every `tf-apply` and on demand; nothing pages |
| **Wrong terraform state for the var-file** | apply compares env A's state to env B's config and destroys everything | `scripts/tf.sh <env> <action>` binds prefix+tfvars from one argument; `terraform_data.env_guard` refuses the plan | **enforced** — cost prod's entire data plane on 2026-08-03 |

Full history + fixes for the dual-auth one: memory `feedback-anonymous-users-are-corner-case`.

## Git Policy

> ⚠️ The three lines that used to sit here (`Aitana-Labs` org, `Aitana-Labs/platform`)
> were inherited from the template and were never right for AIPLA. Corrected
> 2026-09-07 against the live GitHub permissions.

- Push with the `sunholo-voight-kampff` account
- GitHub org: **`sunholo-data`**. Repo: **`sunholo-data/cphu-aipla-app`**
- **Access, verified 2026-09-07:** the account is an org *member* (not owner),
  with **admin on `cphu-aipla-app`** and **pull-only on `sunholo-data/aipla`**
  (the retired scoping repo). A push there fails with 403 — that is a permission
  boundary, not a broken credential, and there is no second account or working
  SSH key on this machine to fall back to
- `dev` is the only branch; commit straight to it, no PRs for dev work.
  Promotion is **tag-based**, not branch-based — `test`/`prod` branches do not
  exist (deleted 2026-07-30). See "Environment promotion" above
- Never force-push to `dev`
- Commit messages: conventional commits (`feat:`, `fix:`, `docs:`)

## Common Mistakes

### Frontend API Calls
Always use `/api/proxy` to reach the backend — frontend (port 3456 via `make dev`) and backend (port 1956) are separate services.

### Wrong Python Environment
Always `cd backend && uv run ...` — never use global `python` or `pip`.

### Copying v5 Code Without Removing Sunholo
Every v5 file has Sunholo imports. Strip them when copying. Replace with direct Firestore/ADK calls.

### Anonymous-Group Auth — the one we keep forgetting
AIPLA has **two** kinds of authenticated user (ADR-001): **teachers** (Firebase
SSO) and **anonymous-group students** (a custom group JWT, `email=""`,
`domain=""`, no `firebase.auth().currentUser`, synthetic `uid`). The inherited
template was built for teachers only, so any identity-touching surface breaks for
students unless explicitly wired. We have shipped this bug **4+ times** — check it
on *every* identity-touching change.

- **Frontend auth helpers (the recurring one).** `fetchWithAuth` sends the
  **group** token (`getIdToken` → anon-group sessionStorage); `fetchWithTeacherAuth`
  sends the **Firebase teacher** token. A student calling a teacher-auth helper
  sends a null token → **401**. A **dual-audience** endpoint (one the backend ACLs
  for *both* roles, e.g. `GET /api/curriculum/{id}/content`) must let the CALLER
  pick — never hardwire one helper for all calls. Student-facing components
  (`components/workspace/*`, `app/lessons/*`, chat) → group token; teacher
  components (`components/teacher/*`, `app/teacher/*`) → Firebase token.
- **Backend.** Guard `User.email` / `User.domain` before using them as Firestore
  keys or gates (empty string → `400 invalid document path` / silent deny). The
  student branch keys off `user.group_id` / `user.group_tags`.
- **Firestore `onSnapshot`.** Gate listeners on `isAnonymousGroupAuthMode()` —
  group JWTs aren't Firebase identities, so client-SDK rules deny them.
- **Streaming agent (AG-UI) on teacher surfaces.** `AGUIProvider` mints the
  stream's `Authorization` token. On a teacher-only chat (`/teacher/analytics`)
  pass `useTeacherAuth` — otherwise it mints the *group* token (or, since
  `useAuth()` is the group context whose `user` is null for a teacher, mints
  **nothing** → stream POST `401: Missing Authorization header`).

Full history + fixes: memory `feedback-anonymous-users-are-corner-case`. New
identity bugs → log them in [docs/upstream-feedback.md](docs/upstream-feedback.md)
(template gap). Smoke: `make smoke-curriculum-content GROUP=<code>`.
