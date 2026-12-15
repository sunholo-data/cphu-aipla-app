# Runbook — deploying AIPLA (dev · test · prod)

**How code reaches each environment.** For the one-time *creation* of an
environment see [prod-cut.md](prod-cut.md); this is the routine path.

> **Every `gcloud` command here needs a config whose account is `m@sunholo.com`
> — the examples use `CLOUDSDK_ACTIVE_CONFIG_NAME=aipla` — and an explicit
> `--project=aipla-<env>-2026`.** No AIPLA config is the *active* one on these
> machines, so an unqualified call lands in the template's Aitana project (or in
> AILANG) and returns `PERMISSION_DENIED`. Single most common time-waster.
>
> ✅ **`aipla` (→ `aipla-dev-2026`) was created on the studio
> (`voightkampff@Voights-Mac-Studio`) 2026-09-16**, and this runbook now names
> it everywhere `sunholo` used to appear.
>
> ```bash
> gcloud config configurations create aipla --no-activate   # --no-activate: see below
> CLOUDSDK_ACTIVE_CONFIG_NAME=aipla gcloud config set account m@sunholo.com
> CLOUDSDK_ACTIVE_CONFIG_NAME=aipla gcloud config set project aipla-dev-2026
> ```
>
> ⚠️ **`sunholo` is no longer the AIPLA config — on the studio.** It still
> exists and still carries the right ACCOUNT, but on 2026-09-16 its project was
> repointed at `ailang-multivac-dev`, so the name stopped saying what it does.
> It keeps working for every command in this runbook (all of them pass
> `--project`), and it may still point at `aipla-dev-2026` on the laptop — which
> is exactly the ambiguity `aipla` exists to remove. Prefer `aipla`.
>
> `--no-activate` matters on a shared box: creating a config normally makes it
> active, which would switch other agents' sessions off theirs underneath them.
> Every command in this runbook names the config explicitly anyway.
>
> ⚠️ **Do not assume `aipla` on another machine** — it was created on the
> studio and nowhere else. Setting the variable to a config that is absent
> prints `Could not open the configuration file` and then fails with *"You do
> not currently have an active account selected"* — which reads like an auth
> problem and is not. **Check `gcloud config configurations list` first.** The
> config is a convenience over the account, which is what actually carries
> permission: passing `--project=aipla-<env>-2026` explicitly works on any
> machine where `m@sunholo.com` is authenticated, and is immune to whichever
> config happens to be active. Belt and braces is to do both.

> ⚠️ **Cloud Build here is REGIONAL — always pass `--region=europe-north1`**
> (ADR-007). A bare `gcloud builds list --project=aipla-dev-2026` queries
> `global`, finds nothing, and prints **`Listed 0 items.` with exit code 0** —
> indistinguishable from "no builds have run". This is the
> reassuring-wrong-answer shape in CLAUDE.md's footgun table, and it cost time
> on 2026-09-09 mid-deploy. `--region=global` is also silently empty; there is
> no warning that you asked the wrong queue.

## The three routes at a glance

| Env | Trigger | Command | What ships |
|---|---|---|---|
| **dev** | push to `dev` | `git push origin dev` | Rebuild of both containers from the branch tip |
| **test** | `v*` git tag | `git tag -a vX.Y.Z -m "…" && git push origin vX.Y.Z` | Rebuild of both containers from the tag |
| **prod** | manual, **or** a `v*` tag held for approval | `make promote VERSION=vX.Y.Z FROM=test TO=prod GO=1` — or `gcloud builds approve <ID>` / the console **Approve** button | **Copies** test's tested backend digest; rebuilds only the frontend, from the tag |

> **prod has two routes into the same pipeline.** The terminal one is fastest;
> the approval one means shipping never depends on one working laptop. Neither
> builds anything locally — `make promote` runs `gcloud builds triggers run`, so
> Cloud Build does the work from the tag either way. See
> [Promote — two routes, one pipeline](#promote--two-routes-one-pipeline).

Those three routes ship **code**. Infrastructure is a fourth, separate route —
nothing above ever runs Terraform:

| What | Trigger | Command | Applies? |
|---|---|---|---|
| **infra plan** | push to `dev` touching `infrastructure/env/**` | automatic | Never. Read-only, and the drift detector this layer went without until 2026-08-03 |
| **infra apply** | manual | `make tf-apply ENV=test\|prod GO=1` | Yes — the trigger plans and stops unless the run passes `_CONFIRM=APPLY` |

Both run in Cloud Build as `aipla-terraform@<project>`, an identity separate from
the app's `aipla-v6@`, with enumerated roles. **A deploy never changes
infrastructure, and a push never applies it** — so pending infra changes sit
visible in every plan build until someone deliberately applies them. See
[infrastructure/env/README.md](../../../infrastructure/env/README.md).

`scripts/tf.sh <env> <action>` runs Terraform from a laptop and exists for the
two cases CI cannot cover: **bootstrap** (the CI triggers are themselves
Terraform resources, so a fresh env has nothing to run them) and **recovery**.
Never hand-run `terraform init`/`apply` in that directory — a `-var-file` that
disagrees with the initialised backend destroyed prod on 2026-08-03
([INFRA-1](../incidents/infra-1-prod-destroyed-by-varfile-mismatch.md)).

`dev` is the only branch in the repo. There is no `test` or `prod` branch —
they were deleted 2026-07-30 after two months of sitting at the fork's bootstrap
commit and causing a wrong "test/prod were never deployed" conclusion. **Never
infer an environment's state from git refs**; [deployed-urls.md](../deployed-urls.md)
is the source of truth for what is live.

---

## dev — push to the branch

Dev enables the compact teacher navigation by default. Check `/teacher/classes`
for Classes, Activities, Insights and Setup. The AI Helper shortcut appears
when the page registers a copilot. The new-activity wizard keeps its own
navigation. To roll back the layout, rebuild with `_TEACHER_COMPACT_SHELL=0`.
Next.js reads this setting when the frontend image builds.

```bash
git push origin dev          # fires the `aipla-dev-deploy` trigger
```

Builds and deploys `aipla-v01-frontend` in **`aipla-dev-2026`** (triggers live in
the env project itself; `aipla-deploy` holds only tfstate and has the Cloud Build
API disabled). Takes **~15–20 min**.

```bash
# Watch it (Cloud Build is REGIONAL — a global list returns empty, which is the trap)
CLOUDSDK_ACTIVE_CONFIG_NAME=aipla gcloud builds list \
  --project=aipla-dev-2026 --region=europe-north1 --limit=5 \
  --format="table(status,createTime.date('%H:%M'),substitutions.SHORT_SHA)"

CLOUDSDK_ACTIVE_CONFIG_NAME=aipla ./scripts/smoke-deployed.sh dev all
```

**A red test blocks every dev deploy.** `cloudbuild.yaml` opens with a CI gate
running backend lint + pytest **and** the full frontend suite. One failing test
means nothing ships — indefinitely — even though `git push` succeeded. If a push
produces no new revision, check the build status *before* concluding anything;
`gh run list --limit 6` mirrors the same checks.

Run CI parity locally first:

```bash
cd backend  && make lint && make test-fast
cd frontend && npm run quality:check      # NOT quality:check:fast — that skips tests
```

---

## test — push a version tag

For a **test-only preview** of compact navigation, set `SHA` to the full commit
ID verified on dev. This runs the test app trigger
without publishing a release tag or starting the production sandbox trigger.
The preview replaces the test app until its next deployment. Regular test
builds and production promotions keep the previous layout by default.

```bash
gcloud builds triggers run aipla-test-release --configuration=aipla \
  --project=aipla-test-2026 --region=europe-north1 --sha="${SHA:?Set SHA to the verified dev commit}" \
  --substitutions="_IMAGE_TAG=compact-${SHA},_TEACHER_COMPACT_SHELL=1"
```

For a regular release, use the tag workflow below.

```bash
git push origin dev                                      # FIRST, and on its own
git tag -a v0.1.4 -m "what changed" && git push origin v0.1.4
```

> ⚠️ **Never chain the branch push and the tag push in one command.** On
> 2026-09-09 a `git push origin dev && git tag … && git push origin <tag>` had
> its *branch* push rejected (the remote had moved on — concurrent work from
> another machine) while the **tag push went through regardless**. The result was
> a `v*` tag pointing at a commit that was not on `dev`, which fired a test build
> and — see the sandbox warning below — deployed prod's sandbox from an
> off-branch commit.
>
> **Because prod promotes FROM THE TAG, a tag that is not on `dev` is a route to
> shipping unreviewed code to production.** Push the branch, confirm it landed,
> then tag. Before any promote, verify:
>
> ```bash
> git merge-base --is-ancestor v0.1.4 origin/dev && echo "on-branch, safe to promote"
> ```
>
> To recover from one: cancel the builds
> (`gcloud builds cancel <ID> --project=… --region=europe-north1`), delete the
> tag locally and on the remote (`git push --delete origin v0.1.4`), reconcile
> the branch, and re-tag on the merged tip.

Fires **`aipla-test-release`** (frontend+backend) and **`aipla-test-sandbox-release`**
(the MCP-app artefact host), both matching `^v.*$`. Same CI gate as dev.

```bash
CLOUDSDK_ACTIVE_CONFIG_NAME=aipla gcloud builds list \
  --project=aipla-test-2026 --region=europe-north1 --limit=4 \
  --format="table(status,createTime.date('%H:%M'),substitutions.TAG_NAME)"

CLOUDSDK_ACTIVE_CONFIG_NAME=aipla ./scripts/smoke-deployed.sh test all
```

**The same tag does NOT deploy the prod APP.** `aipla-prod-release` is disabled
(see below). Before 2026-07-30 it was armed and a tag hit test and prod
simultaneously — prod running code test had never been verified on.

> ⚠️ **But it DOES deploy the prod SANDBOX, immediately and with no approval.**
> `aipla-prod-sandbox-release` matches `^v.*$` in `aipla-prod-2026` and is
> **not** gated. Discovered 2026-09-09, when an off-branch `v0.1.39` tag put
> prod's sandbox on that commit while the prod app was still on `v0.1.37`.
>
> So the accurate statement is **not** "a tag only reaches test" — it is "a tag
> reaches test, and reaches prod's MCP-app artefact host". Harmless when the tag
> touches nothing under `infrastructure/mcp-sandbox/`; a production deploy of
> unreviewed artefact code when it does.
>
> `make deploy-status` prints the sandbox version per env alongside ui/backend,
> so a sandbox that has run ahead of the app is visible there — expect it after
> any tag that changes a sim, and treat sandbox ahead of ui as normal rather
> than as drift to fix.
>
> **Since 1.1.140 M7 (2026-09-30) a tag with no sandbox change is a no-op.**
> The first step of `infrastructure/mcp-sandbox/cloudbuild.yaml`
> (`sandbox-changed`) diffs `infrastructure/mcp-sandbox/` between the tag the
> live service is running and the new tag, and compares `ALLOWED_HOST_ORIGINS`;
> if neither moved, build/push/deploy print `skipped` and the live revision is
> kept (the smoke step still runs). So the sandbox version in `deploy-status`
> now also sits **behind** ui for tags that touched no sim — normal, not drift.
> It fails open: any read it cannot complete deploys, as before.

---

## prod — promote the tested artifact

### Step 0 — ask which version, never assume it

```bash
make deploy-status          # what test and prod are ACTUALLY running
```

**Take the version from here, not from this runbook and not from
[deployed-urls.md](../deployed-urls.md).** Both drift: on 2026-08-04, restoring
prod after [INFRA-1](../incidents/infra-1-prod-destroyed-by-varfile-mismatch.md),
the version was read off the dead revision *and* the doc — both said `v0.1.4`,
while test had been on `v0.1.5` since the previous day. Prod came back a release
behind and nothing in the process caught it. The example below is illustrative;
`make deploy-status` prints the promote command with the real version in it.

`deploy-status` also reports whether each env is actually **serving 200**. A
correct version reference is not health — prod pointed at a perfectly valid
`v0.1.4` while returning 500, because the images behind it had been deleted with
the Artifact Registry repository.

### Promote — two routes, one pipeline

Prod is never built from source. It receives the **byte-identical backend image**
test was verified on, pinned by digest. Both routes below run the same
`cloudbuild.promote.yaml` in Cloud Build; they differ only in where the human
decision is made.

**Route A — from a terminal (the fast one):**

```bash
make promote VERSION=vX.Y.Z FROM=test TO=prod              # dry-run plan first
make promote VERSION=vX.Y.Z FROM=test TO=prod GO=1         # run it
```

> **Any hour.** Prod promotes at any time of day. The school-hours refusal
> (1.1.138 M1, 2026-09-29) was **removed 2026-11-11** at M's request: what keeps
> a deploy from crashing open tabs is the stale-tab reload (1.1.138 M2/M3), and
> M4 measured 0 unrecovered stale crashes in 21 days. `FORCE=1` / `--force` are
> accepted and do nothing. If a release changes where things are on a screen
> teachers use mid-lesson, it is still worth asking whether a class is on right
> now — that is a judgement, not a gate.

**Route B — without a laptop.** Pushing a `v*` tag also queues a prod promote on
the `aipla-prod-promote-on-tag` trigger, **held pending approval**. Nothing
reaches prod until someone approves it — the same decision `GO=1` encodes, in a
place reachable from a browser or a phone:

```bash
# 1. List what is waiting. CHECK THE TAG — see the stale-approval warning below.
gcloud builds list --project=aipla-prod-2026 --region=europe-north1 \
  --filter='status=PENDING' --format='table(id,substitutions.TAG_NAME,createTime)'

# 2. Release it. Note: `alpha`, and `--location` (NOT `--region`).
gcloud alpha builds approve <BUILD_ID> \
  --location=europe-north1 --project=aipla-prod-2026
```

or click **Approve** in the Cloud Build console. Cutting a release from the
GitHub web UI and approving in the console needs no working machine at all.

> **Why that exact incantation** (corrected 2026-08-07 — the command documented
> here until then did not run). `approve` is not in the GA track, and the two
> obvious fallbacks both fail in ways that look like different problems:
>
> | Command | Result |
> |---|---|
> | `gcloud builds approve … --region=…` | "available in one or more alternate release tracks" |
> | `gcloud beta builds approve … --region=…` | `unrecognized arguments: --region` |
> | `gcloud beta builds approve …` (no region) | `NOT_FOUND` — it looked in `global`; our builds are regional |
> | `gcloud alpha builds approve … --location=…` | **works** |
>
> The `NOT_FOUND` is the trap: it reads as "wrong build id" when it is actually
> "right id, wrong location". Confirmed on SDK 557.0.0. Note `builds list` DOES
> take `--region` while `alpha builds approve` takes `--location` — same
> concept, different flag, on adjacent commands.
>
> If the alpha track is unavailable, the REST call underneath it works with any
> gcloud that can mint a token:
>
> ```bash
> curl -s -X POST -H "Authorization: Bearer $(gcloud auth print-access-token)" \
>   -H "Content-Type: application/json" \
>   -d '{"approvalResult":{"decision":"APPROVED","comment":"vX.Y.Z"}}' \
>   "https://cloudbuild.googleapis.com/v1/projects/aipla-prod-2026/locations/europe-north1/builds/<BUILD_ID>:approve"
> ```

> **Stale approvals are a silent rollback.** A queued promote does **not**
> expire, and it is pinned to the tag it was created for. Every tag you have
> ever pushed leaves one sitting in the queue forever unless it is approved or
> rejected — on 2026-08-07 the prod queue still held pending builds for `v0.1.9`
> and `v0.1.10` from 2026-08-04, three days after prod had moved to `v0.1.11`.
>
> **Approving one of those would deploy the OLDER version over prod**, quietly,
> through a UI button whose whole purpose is to look safe. Always read the
> `TAG_NAME` column before approving, and reject what you have superseded.
>
> Rejecting is the console button, or REST — **not** gcloud. `alpha builds
> reject` has no `--location` at all (unlike `alpha builds approve`, which does),
> so it can only ever see `global` builds and answers `NOT_FOUND` for every
> regional one. Verified on SDK 557.0.0:
>
> ```bash
> curl -s -X POST -H "Authorization: Bearer $(gcloud auth print-access-token)" \
>   -H "Content-Type: application/json" \
>   -d '{"approvalResult":{"decision":"REJECTED","comment":"superseded by vX.Y.Z"}}' \
>   "https://cloudbuild.googleapis.com/v1/projects/aipla-prod-2026/locations/europe-north1/builds/<BUILD_ID>:approve"
> ```
>
> (Yes — `:approve` is the endpoint for both; the `decision` field is what
> differs.)
>
> Rejecting a superseded build is part of finishing a release, not housekeeping.

> Approving needs `cloudbuild.builds.approve` — held today only via
> `roles/owner` (M). Anyone covering a release needs
> `roles/cloudbuild.builds.approver` on `aipla-prod-2026`, which is the whole
> point of the route: it can be granted to a second person without granting
> them a laptop, a checkout, or gcloud auth to push images.

> **Approve only after `aipla-test-release` for that tag is green.** The tag
> fires both at once, and the promote COPIES the image test builds. Approving
> early hits the pipeline's `guard-source-image` step, which fails with
> "`<project>` has not published `vX.Y.Z` yet" — loud and harmless, nothing is
> deployed, and you re-run after test finishes.

This is **not** a return to the pre-v0.1.3 behaviour where a tag deployed prod
outright. A tag only *queues* prod. It also leaves an audit trail the terminal
route never had: who approved which version, and when.

`GO=1` is the confirmation and passes `--yes`. It used to pass neither
`--dry-run` nor `--yes`, so the script fell through to an interactive prompt
that a make recipe has no TTY to answer — printing the whole plan and then
failing, which looks exactly like a failed promotion. Fixed 2026-08-04.

### Afterwards

```bash
./scripts/smoke-deployed.sh prod all   # also runs inside the promote build
make deploy-status                     # confirm test and prod are level
make smoke-sim-reopen ENV=prod         # if the release touched the student workspace or a sim frame
```

`smoke-sim-reopen` is the one check here that drives a **real browser** as a
student. It exists because a sim lost students' typed work on close and reopen
(2026-11-23, fixed in v0.1.113), and nothing short of a browser can see an
iframe reload. Run it on test before promoting and on prod after; v0.1.113 went
out that way.

**Your local checkout is irrelevant** — you do not need to check out the tag.
`promote-env.sh` runs `gcloud builds triggers run aipla-prod-promote
--tag=vX.Y.Z`, so Cloud Build checks the repo out AT THE TAG. The only
requirement is that the tag exists on `origin` (the script verifies this).

`scripts/promote-env.sh` → `cloudbuild.promote.yaml`, running **in the prod
project**:

1. `copy-backend` — `crane copy` moves test's `backend:vX.Y.Z` to prod by digest,
   then asserts the digest is unchanged in transit.
2. `build-frontend` — the frontend *must* be rebuilt: `NEXT_PUBLIC_*` is
   compile-time inlined, so a test-built UI carries test's config. Rebuilt from
   the same tag with prod's values.
3. `deploy` — updates the existing service; backend pinned by `@sha256:…`.
4. `smoke` — fails the build on any non-200.

**Verify the promotion actually copied** rather than silently rebuilt — digest
equality is the whole point:

```bash
CLOUDSDK_ACTIVE_CONFIG_NAME=aipla gcloud run services describe aipla-v01-frontend \
  --project=aipla-prod-2026 --region=europe-north1 \
  --format="value(spec.template.spec.containers[].image)"      # prod: backend@sha256:…

CLOUDSDK_ACTIVE_CONFIG_NAME=aipla gcloud artifacts docker images describe \
  europe-north1-docker.pkg.dev/aipla-test-2026/cphu/aipla-v01-frontend/backend:v0.1.4 \
  --format='value(image_summary.digest)'                       # must be the SAME sha256
```

### Why a trigger and not `gcloud builds submit`

`builds submit .` uploads the **operator's local working tree** as the build
source, so the frontend prod runs would be built from whatever is checked out on
someone's laptop — and it bit us exactly that way (prod's `ui:v0.1.3` was built
from `07d4751`, not from the tag). A `HEAD == tag` guard is a seatbelt on a
design that should not need one.

Running it as a **trigger with `--tag`** makes the tag the single source of
truth and removes the laptop from the release path. Same mechanism as
[`sunholo-data/docparse`](https://github.com/sunholo-data/docparse)
`scripts/release.sh promote`, so both repos promote identically.

The property is easy to confirm: promote a tag that predates a fix you have
locally, and the build will use the TAG's code, not yours.

### The sandbox is deliberately NOT gated

`aipla-prod-sandbox-release` still fires on `v*`. The sandbox serves static
artefact HTML built deterministically from the tag — there is no tested digest to
preserve and the promote pipeline does not carry it. A bad sandbox deploy
degrades sims, not the tutor. This asymmetry is a decision, not an oversight.
What it no longer does (1.1.140 M7) is roll the host on a tag that changed no
sim: see the `sandbox-changed` skip gate above. A tag trigger's `included_files`
was not used for this because Cloud Build documents its changed-files diff only
for branch pushes; for a new tag the semantics are undefined, and a filter that
diffed only the tagged commit would silently drop sim changes made earlier in
the release.

---

## Running two versions at once (A/B for research)

AIPLA is a research artifact, so comparing builds — different tutor versions to
different classes — is a first-class use of the deploy pipeline, not a
special case. The immutable-artifact model makes it nearly free.

**Serve a second version.** Cloud Run keeps every revision. Give one a tag and
it gets its own stable URL, with no traffic taken from the live one:

```bash
CLOUDSDK_ACTIVE_CONFIG_NAME=aipla gcloud run services update-traffic aipla-v01-frontend \
  --project=aipla-prod-2026 --region=europe-north1 \
  --set-tags=armb=<revision-name>          # live traffic is untouched
# → https://armb---aipla-v01-frontend-<hash>-lz.a.run.app
```

Hand that URL to the classes in arm B; everyone else keeps the default URL.

**Assignment must be stable — do NOT use a percentage split.** `update-traffic
--to-revisions=a=50,b=50` splits **randomly per request**, so one student could
change arm mid-conversation and the data becomes meaningless. Tagged URLs per
group are stable by construction, which is why they are the recommended route.

**The analysis side is already wired.** Every chat turn and workbench event
carries `revision` (the arm key) and `app_version`, so BigQuery can segment by
arm:

```sql
SELECT revision, COUNT(*) turns, AVG(latency_ms) latency
FROM `aipla-prod-2026.chat_logs.chat_turns`
WHERE ts > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 7 DAY)
GROUP BY revision
```

That stamping was added 2026-07-31 and **is not retroactive** — turns logged
before it carry a null revision and cannot be backfilled. See
[chat-log-pipeline.md](../../design/aipla/v1.0.0-pilot/implemented/chat-log-pipeline.md#version-stamping--why-revision-is-on-every-row-added-2026-07-31).

**Before running a real experiment**, check the arms do not disagree about
shared state: both revisions read the same Firestore and the same curriculum
corpus. Fine when the arms differ in tutor behaviour (prompt, model, persona);
a problem if they differ in stored data shape.

---

## Cutting a new environment — the auth gate

Deploys and smokes can be fully green while **nobody can log in**: smoke only
probes anonymous endpoints, so it cannot see a broken sign-in. That is exactly
how test and prod shipped without working teacher auth until 2026-08-03.

After any new env cut:

```bash
make check-auth-config ENV=<env>     # or bare, for all three
```

It asserts the two things sign-in needs: the live Cloud Run URL present in
Firebase's `authorizedDomains`, and the `google.com` provider enabled.

`authorized_domains` is Terraform-managed (derived from `frontend_url`).
**Enabling Google is a manual console step** — Firebase console → Authentication
→ Sign-in method → Google — because it auto-mints a per-project OAuth client
whose secret Terraform would otherwise have to hold in plaintext state.

---

## Seeding and migrations

**Skill templates seed themselves.** Every deploy ends with the
`aipla-seed-skills` Cloud Run job, and a failed seed fails the build. No manual
step. To seed *without* a deploy (a `SKILL.md` tweak you want live now):

```bash
CLOUDSDK_ACTIVE_CONFIG_NAME=aipla make seed ENV=dev
```

**Data migrations are separate and manual** — they write Firestore directly via
ADC, so they are deploy-independent and must be run per environment. Always
dry-run first:

```bash
make seed-curriculum-folders ENV=dev ARGS="--dry-run"   # then without ARGS
make seed-demo-codes ENV=dev                            # demo join codes lapse on TTL
```

> **Prod content gate:** prod carries **cleared curriculum only**. Never promote
> test's corpus (full/uncleared) to prod. Metadata-only migrations are fine —
> they create no documents.

---

## Rollback

Cloud Run keeps revisions; the fastest undo is a traffic shift, not a rebuild:

```bash
CLOUDSDK_ACTIVE_CONFIG_NAME=aipla gcloud run revisions list \
  --project=aipla-prod-2026 --region=europe-north1 --service=aipla-v01-frontend --limit=5

CLOUDSDK_ACTIVE_CONFIG_NAME=aipla gcloud run services update-traffic aipla-v01-frontend \
  --project=aipla-prod-2026 --region=europe-north1 --to-revisions=<previous>=100
```

Re-promoting an older tag also works and is the cleaner audit trail.
`aipla-prod-release` is kept (disabled) as a rebuild fallback — flip `disabled`
in `infrastructure/env/cloudbuild.tf` and re-apply if a promote must be bypassed.

---

## Gotchas that have actually cost time

| Symptom | Cause |
|---|---|
| Every `gcloud` says `PERMISSION_DENIED` | Wrong gcloud config — prefix `CLOUDSDK_ACTIVE_CONFIG_NAME=aipla` |
| `gcloud builds list` returns nothing | Cloud Build is regional — pass `--region=europe-north1` |
| Push succeeded, no new revision | CI gate failed, or it is still building (~15–20 min) |
| Shipped feature works in tests, deployed app shows old skill data | Seed didn't run — check the `aipla-seed-skills` job |
| Promote builds code you don't recognise | It uses the REPO AT THE TAG, not your working tree — that is deliberate. Tag a new version to ship local changes |
| `tag vX.Y.Z not found on origin` | Push the tag: `git push origin vX.Y.Z` |
| Log timestamps look 2h stale | gcloud prints UTC; Denmark is UTC+2 |
| Teacher can't sign in on a NEW env (`auth/unauthorized-domain`, or no Google button) | Firebase auth config isn't complete — run `make check-auth-config ENV=<env>`. Authorized domains are Terraform-managed; **enabling the Google provider is a manual Firebase-console step** (it mints a per-project OAuth client Terraform can't create) |

## Related

- [deployed-urls.md](../deployed-urls.md) — what is live, per env (**source of truth**)
- [prod-cut.md](prod-cut.md) — one-time environment creation
- [build-once-artifact-promotion.md](../../design/aipla/v1.0.0-pilot/build-once-artifact-promotion.md) — why promote copies rather than rebuilds
- [infrastructure/env/README.md](../../../infrastructure/env/README.md) — the Terraform root
