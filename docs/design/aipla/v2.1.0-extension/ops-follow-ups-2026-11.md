# Ops follow-ups from the November log and dependency sweep

**Status**: **PROPOSED 2026-12-10** — **1.1.176**. Four independent milestones; nothing built. **M2 and M4 need M's decision first** (marked below). A mission loop should not make either call itself
**Priority**: **P2** (M1, M2) · **P3** (M3, M4)
**Estimated**: **~2d** in all. M1 ~0.5d · M2 ~0.5d · M3 ~0.5d · M4 ~0.5d
**Scope**: `backend/pyproject.toml` + `uv.lock`, `scripts/security-check.sh`, `cloudbuild.yaml`, `frontend/src/app/(site)/project/[...slug]/page.tsx`, `backend/observability/`, `scripts/log_health.py`
**Dependencies**: none between milestones; any order
**Source**: the 2026-11-20 to 11-24 sessions: the sim-checker fix (v0.1.111), the Dependabot sweep (`99339bbe`, 49 → 0 open alerts) and the log cleanup + `make log-health` (`a3e67454`, `c0d43fb7`), all released in v0.1.112. These are the items left "for after the demo"
**Created**: 2026-12-10

## M1 — Upgrade litellm to 1.96.x and drop both ignores (P2, ~0.5d)

`scripts/security-check.sh` ignores two litellm advisories, PYSEC-2026-4066 and
GHSA-g5ff-637f-6q2m. Both are bugs in the LiteLLM **proxy server**, which AIPLA
does not run, so reachability is none. On 2026-11-23 the
`google-cloud-aiplatform[evaluation]` cap that blocked the fix was found lifted:
`uv lock -P 'litellm>=1.95.0' --dry-run` resolved 1.96.2. It wasn't taken in demo
week because it's an 11-minor jump (lock today: **1.85.7**) in the client behind
every non-Gemini model call: `llm.generate`'s OpenAI-compatible route and ADK's
`LiteLlm`.

- `cd backend && uv lock -P 'litellm>=1.95.0'` and raise the floor in `pyproject.toml` (`litellm>=1.83.10` today) with a comment naming the two advisories.
- Remove both `--ignore-vuln` entries and their header paragraphs from `scripts/security-check.sh`.
- `make lint && make test-fast`, `make security-check`, then **`make ucloud-smoke`**: that is the call path the jump could break.

**Done when:** the security gate passes with no litellm ignores, and `ucloud-smoke` passes on dev.

## M2 — The security gate also runs in Cloud Build (P2, ~0.5d) — ⚠️ needs M's decision

GitHub's `security-audit` job (`.github/workflows/ci.yml:312`) was red on every
push to `dev` from about 5 Nov to 23 Nov and nobody acted on it, because GitHub
CI does not block deploys. Cloud Build does. Running `scripts/security-check.sh`
in `cloudbuild.yaml` beside `ci-gate-backend` / `ci-gate-frontend` makes a red
gate impossible to miss.

**The decision:** a gate that blocks will also stop a dev deploy the day a new
advisory is published, even for an unrelated change. Options:

- **(a) Blocking**, with an escape hatch like the existing `_SKIP_CI_GATE`
  (`cloudbuild.yaml:101`). Recommended: four weeks unseen is the failure this
  fixes, and an advisory is usually a ~30 min fix with `/aipla-security-checkup`.
- **(b) Report only**: the step runs and logs but never fails the build. This
  is close to what GitHub already gives, so it is unlikely to change anything.

After the decision: add the step (the builder needs `node`, `npm`, `uv`/`uvx`).
Have the push steps wait on it if (a). Note it in the Footguns table if it blocks.
**Done when:** a dev build shows the step. For (a), a deliberately vulnerable
lockfile on a scratch build fails at that step.

## M3 — Unknown /project pages return 404 without an ERROR log (P3, ~0.5d)

Crawlers ask for project pages that don't exist (for example
`/project/evaluation/capability-floor-2026-11`). The site correctly answers 404,
but because the route sets `dynamicParams = false` (`page.tsx:13`), Next.js 15
also logs `NoFallbackError` at ERROR severity. Those lines were all 10 of prod's
ERRORs on 2026-11-24. `make log-health` labels them NOISE today
(`scripts/log_health.py`, the `NoFallbackError` rule), but they still fill the
ERROR count in Cloud Logging.

The cheap route: set `dynamicParams = true`. The page already calls
`notFound()` for an unknown slug (`page.tsx:38`), and `generateStaticParams`
still pre-renders every real page. Check before taking it:

- an unknown slug renders on demand. Confirm it returns 404, not 200, and logs nothing at ERROR;
- what bots can make it do: `getProjectPage` reads content from disk (`lib/projectContent.ts`). Confirm an arbitrary slug can't be used to read outside `CONTENT_ROOT`, and that each request stays cheap.

Middleware (`frontend/src/middleware.ts`) is the other route, but it can't read
the content directory, so it would need a generated slug list: more moving parts
for the same result.

**Done when:** an unknown `/project/...` URL on dev returns 404 with no ERROR line,
every real project page still renders, `npm run quality:check` passes, and the
`NoFallbackError` rule in `log_health.py` is removed (or kept with a note that it
should no longer fire).

## M4 — Gemini calls are traced again (P3, ~0.5d) — ⚠️ needs M's decision

At startup the OTel instrumentation logs `GoogleGenAiSdkInstrumentor only
instruments …`: the installed `opentelemetry-instrumentation-google-genai`
**0.7b0** (pinned `<1.0.0` in `pyproject.toml`) predates `google-genai` **2.33**.
So Gemini calls are probably not traced on prod. `make log-health` lists this
under KNOWN.

**The decision:** the 1.x instrumentation supports google-genai 2.x, but turning it
on starts recording a span for every model call, and it can capture prompt
and response content. AIPLA's prompts carry what students write. Upgrading
changes both behaviour and privacy, which is why it wasn't done as cleanup.

After the decision:
- Raise the pin, keep content capture **off**
  (`OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT` unset/false — confirm the
  variable name for the version taken), and assert it in a test.
- Confirm on dev that a tutor turn produces a Gemini span in Cloud Trace with no
  message content in its attributes.
- Remove the KNOWN rule from `log_health.py`.

**Done when:** a dev tutor turn shows a model span without content, and the startup
warning is gone.

## Not for a loop

- **`DEPENDABOT_TOKEN`**: the weekly scan (`.github/workflows/security-weekly.yml`)
  has failed every Monday since 26 Oct, because `GITHUB_TOKEN` gets a 403 on the
  Dependabot alerts API. Its audit half passes. The fix is a fine-grained PAT
  (repo-scoped, Dependabot alerts read/write) added as the `DEPENDABOT_TOKEN`
  repo secret. That is a credential, so **M creates it**. Already tracked in
  [../v1.1.0-feedback/SEQUENCE.md](../v1.1.0-feedback/SEQUENCE.md) (§ "Activate
  Dependabot auto-close").
- **The explicit context cache stays off** (`ADK_CONTEXT_CACHE`, commit
  `37310438`). Measured on 19 Nov, it *lowered* the cached-input share from 67–78%
  (Gemini's implicit caching) to 23%. This was decided on 2026-11-23, and nothing
  needs doing. It stays a flag for measuring.
- **Raising the sim checker's `--max-instances=3`** was offered and not taken; the
  busy message covers it. 3D sims are [1.1.174](sim-check-3d-sims.md).
