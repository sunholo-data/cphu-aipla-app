# Cloud Build — increment 2.
# Mirrors ensure_cb_repository(), ensure_cb_service_agent(), ensure_cb_trigger()
# in scripts/bootstrap-aipla-dev.sh, and implements the build-once promotion
# trigger shapes from build-once-artifact-promotion.md (1.3a):
#   test → `aipla-test-release`  (tag push ^v.*$, cloudbuild.yaml)
#   prod → `aipla-prod-promote`  (manual, cloudbuild.promote.yaml)  ← added at the PROD cut, not here
#
# dev's connection + trigger stay script-managed until Phase B (dev import);
# this root is applied to test (now) and prod (later).

# ---- GitHub connection ------------------------------------------------------
# A 2nd-gen GitHub connection is fundamentally a console-OAuth artifact: the
# GitHub App install + authorization cannot be done by Terraform. Pattern
# (verified against provider issue #14162): the operator creates the connection
# in the console (manual gate G1), then we `terraform import` it here and manage
# it with ignore_changes so the console-owned github_config never perma-diffs.
#
#   terraform import google_cloudbuildv2_connection.github \
#     projects/<project>/locations/<region>/connections/<cb_connection>
resource "google_cloudbuildv2_connection" "github" {
  project  = var.project_id
  location = var.region
  name     = var.cb_connection

  github_config {}

  lifecycle {
    ignore_changes = [github_config, annotations]
  }

  depends_on = [google_project_service.apis]
}

resource "google_cloudbuildv2_repository" "app" {
  project           = var.project_id
  location          = var.region
  name              = var.cb_repo_name
  parent_connection = google_cloudbuildv2_connection.github.name
  remote_uri        = var.github_remote
}

# ---- Cloud Build service agent + the auth-gap fix ---------------------------
# Force-materialise the CB service agent (post-2024 projects don't auto-create
# it), so the actAs grant below has a principal to bind.
resource "google_project_service_identity" "cloudbuild" {
  provider = google-beta
  project  = var.project_id
  service  = "cloudbuild.googleapis.com"

  depends_on = [google_project_service.apis]
}

# CB service agent must be able to act as the runtime SA the triggers deploy as.
# (bootstrap-aipla-dev.sh ensure_cb_service_agent — "Side effect 7".)
resource "google_service_account_iam_member" "cb_agent_actas" {
  service_account_id = google_service_account.runtime.name
  role               = "roles/iam.serviceAccountUser"
  member             = google_project_service_identity.cloudbuild.member
}

# THE 1.1 AUTH-GAP FIX (hypothesis): the runtime SA must be able to mint ID
# tokens FOR ITSELF, or the deploy-time seed step's `generate-id-token` returns
# empty → 403 on /api/admin/seed-platform-skills. The `test` apply + first deploy
# is the experiment that confirms/refutes this (see sprint M4).
resource "google_service_account_iam_member" "runtime_token_creator_self" {
  service_account_id = google_service_account.runtime.name
  role               = "roles/iam.serviceAccountTokenCreator"
  member             = "serviceAccount:${google_service_account.runtime.email}"
}

# ---- Triggers ---------------------------------------------------------------
# Per-env override substitutions. Only the values that are `terraform_managed`
# or per-env in cloudbuild.yaml are set here; everything else uses the file's
# defaults. `_IMAGE_TAG=$${TAG_NAME}` makes the tag trigger tag images
# immutably by the release tag (build-once, 1.3a). `$${...}` is TF-escaped so
# the literal ${TAG_NAME} reaches Cloud Build.
locals {
  # Which origins may embed the sandbox iframe. BOTH the run.app URL and the
  # ku.dk custom domain, for the whole cutover: the sandbox rejects any embedder
  # not listed here, so a single-valued list would kill every sim (Boldkast,
  # KineBot, LED-Planck) on whichever origin was left out. serve.ts splits on
  # ",". Empty entries dropped — dev has no custom_domain.
  sandbox_allowed_host_origins = join(",", compact([var.frontend_url, local.custom_domain_url]))

  deploy_substitutions = merge({
    _PROJECT_ID                        = var.project_id
    _REGION                            = var.region
    _ARTIFACT_REGISTRY_REPO_URL_CLIENT = "${var.region}-docker.pkg.dev/${var.project_id}/${var.ar_repo}"
    _CONFIG_BUCKET                     = "${var.project_id}-config"
    _ADMIN_SEED_ALLOWED_SAS            = google_service_account.runtime.email
    _IMAGE_TAG                         = "$${TAG_NAME}"
    _MCP_SANDBOX_URL                   = var.mcp_sandbox_url
    _SIM_VERIFY_URL                    = var.sim_verify_url
    # This env's own public origin, advertised to external MCP hosts as the
    # sims' widget domain. Stays on the run.app URL until the ku.dk certs are
    # ACTIVE and the app is actually served there — advertising a domain that
    # does not yet resolve would be worse than advertising the old one.
    _MCP_WIDGET_DOMAIN = var.frontend_url
    # NOTE: _TEACHER_MOCK is intentionally omitted (dev-only; test/prod render
    # the real sign-in). _FIREBASE_TAG uses the cloudbuild.yaml default ("dev").
  }, local.feature_flag_substitutions, local.oidc_substitutions)

  # OIDC coexistence & Scaleway TEM substitutions shared by deploy AND promote.
  oidc_substitutions = {
    _OIDC_ENABLED           = var.oidc_enabled ? "true" : ""
    _OIDC_ONLY              = var.oidc_only ? "true" : ""
    _AUTH_ISSUER            = var.auth_issuer
    _AUTH_CLIENT_ID         = var.auth_client_id
    _AUTH_CLIENT_SECRET_REF = var.auth_client_secret_ref
    _AUTH_HOOK_SECRET_REF   = var.auth_hook_secret_ref
    _APP_ORIGIN             = local.custom_domain_url != "" ? local.custom_domain_url : var.frontend_url
    _SCW_TEM_PROJECT_ID     = var.scw_tem_project_id
    _MAIL_API_KEY_REF       = var.mail_api_key_ref
    _MAIL_FROM_EMAIL        = var.scw_tem_project_id != "" ? var.mail_from_email : ""
    _MAIL_REPLY_TO          = var.scw_tem_project_id != "" ? var.mail_reply_to : ""
    _MAIL_ENV               = var.scw_tem_project_id != "" ? var.env : ""
  }

  # Preview feature flags, baked into the frontend bundle at BUILD time.
  #
  # Shared by the deploy triggers AND the promote pipeline. They must be one
  # value: the promote REBUILDS the frontend, so a flag set only on the deploy
  # side reaches test and silently never reaches prod. That was the state until
  # 2026-08-04 — see the substitutions block in cloudbuild.promote.yaml.
  feature_flag_substitutions = {
    _AUTHORING_COPILOT = var.preview_feature_flags ? "1" : ""
    _CONCEPT_MAP       = var.preview_feature_flags ? "1" : ""
    _AIPLA_HELP        = var.preview_feature_flags ? "1" : ""
    # The Sim workshop menu entry (2026-10-13). Released with the other preview
    # features; per-teacher access (the register's features) decides greyed or not.
    _SIM_WORKSHOP = var.preview_feature_flags ? "1" : ""
  }

  # Everything the promote pipeline needs on the TARGET env. Factored out because
  # there are TWO triggers running the same cloudbuild.promote.yaml — the manual
  # one (`make promote`) and the tag-queued approval one — and a value added to
  # only one of them makes prod's config depend on which route shipped it.
  promote_substitutions = merge({
    _SOURCE_PROJECT  = local.promote_source_project[var.env]
    _TARGET_PROJECT  = var.project_id
    _REGION          = var.region
    _REPO            = var.ar_repo
    _SERVICE_NAME    = "aipla-v01-frontend"
    _MCP_SANDBOX_URL = var.mcp_sandbox_url
    _SIM_VERIFY_URL  = var.sim_verify_url
    # Re-stamped on every promoted revision. `gcloud run services update`
    # preserves env vars, so without this the target keeps the value it was
    # first deployed with — which for prod was DEV's origin (cloudbuild.yaml
    # hardcoded it for every env until 2026-08-04). The promote guard fails the
    # build if this is ever empty.
    _MCP_WIDGET_DOMAIN = var.frontend_url
    # The post-promote seed job runs as the runtime SA and writes Firestore via
    # ADC. Passed explicitly rather than left to deploy-seed-job.sh's
    # aipla-v6@<project> default, so overriding var.sa_name can't quietly point
    # the job at a service account that does not exist.
    _ADMIN_SEED_ALLOWED_SAS = google_service_account.runtime.email
  }, local.feature_flag_substitutions, local.oidc_substitutions)
}

# test: build-once release trigger — fires on an annotated version tag.
resource "google_cloudbuild_trigger" "test_release" {
  count = var.env == "test" ? 1 : 0

  project         = var.project_id
  location        = var.region
  name            = "aipla-test-release"
  description     = "Build-once release: tag push vX.Y.Z → build + deploy test (CI-gated). 1.3a."
  service_account = "projects/${var.project_id}/serviceAccounts/${google_service_account.runtime.email}"

  repository_event_config {
    repository = google_cloudbuildv2_repository.app.id
    push {
      tag = "^v.*$"
    }
  }

  filename      = "cloudbuild.yaml"
  substitutions = local.deploy_substitutions
}

# test: mcp-sandbox release trigger — deploys the aipla-v01-sandbox service
# (static MCP-App artefact host, separate origin per ADR-013) on the same version
# tags as the main service. _ALLOWED_HOST_ORIGINS pins the frontend that may embed
# the iframe (var.frontend_url — set after the first frontend deploy).
resource "google_cloudbuild_trigger" "test_sandbox_release" {
  count = var.env == "test" ? 1 : 0

  project         = var.project_id
  location        = var.region
  name            = "aipla-test-sandbox-release"
  description     = "Build + deploy aipla-v01-sandbox on tag push vX.Y.Z (test)."
  service_account = "projects/${var.project_id}/serviceAccounts/${google_service_account.runtime.email}"

  repository_event_config {
    repository = google_cloudbuildv2_repository.app.id
    push {
      tag = "^v.*$"
    }
  }

  filename = "infrastructure/mcp-sandbox/cloudbuild.yaml"
  substitutions = {
    _PROJECT_ID                        = var.project_id
    _SERVICE_NAME                      = "aipla-v01-sandbox"
    _REGION                            = var.region
    _ARTIFACT_REGISTRY_REPO_URL_CLIENT = "${var.region}-docker.pkg.dev/${var.project_id}/${var.ar_repo}"
    _LOGS_BUCKET                       = "gs://${var.project_id}-aipla-v01-logs"
    _ALLOWED_HOST_ORIGINS              = local.sandbox_allowed_host_origins
    _IMAGE_TAG                         = "$${TAG_NAME}"
  }
}

# sim-verify release triggers (in-app-sim-authoring M3, 2026-10-13) — the private
# Chromium service the Sim workshop runs drafts in. Same shape as the sandbox
# triggers: on every version tag, deploy this env's copy. It runs as
# aipla-sim-verify@ (no project roles; the drafts it runs are untrusted code) and
# only the runtime SA may invoke it. A copy per env, because each env's backend
# may call only its own.
resource "google_cloudbuild_trigger" "sim_verify_release" {
  count = contains(["test", "prod"], var.env) ? 1 : 0

  project         = var.project_id
  location        = var.region
  name            = "aipla-${var.env}-sim-verify-release"
  description     = "Build + deploy aipla-v01-sim-verify (private) on tag push vX.Y.Z (${var.env})."
  service_account = "projects/${var.project_id}/serviceAccounts/${google_service_account.runtime.email}"

  repository_event_config {
    repository = google_cloudbuildv2_repository.app.id
    push {
      tag = "^v.*$"
    }
  }

  filename = "infrastructure/sim-verify/cloudbuild.yaml"
  substitutions = {
    _PROJECT_ID                        = var.project_id
    _REGION                            = var.region
    _ARTIFACT_REGISTRY_REPO_URL_CLIENT = "${var.region}-docker.pkg.dev/${var.project_id}/${var.ar_repo}"
    _LOGS_BUCKET                       = "gs://${var.project_id}-aipla-v01-logs"
    _RUNTIME_SA                        = google_service_account.sim_verify.email
    _INVOKER_SA                        = google_service_account.runtime.email
    _IMAGE_TAG                         = "$${TAG_NAME}"
  }
}

# prod: RETIRED rebuild fallback — kept as a resource but DISABLED (2026-07-30).
#
# This was the first-cut path: tag → build + deploy, same as test_release. It did
# its job (prod cut v0.1.1 on 2026-07-28), but leaving it armed meant a `v*` tag
# deployed test and prod SIMULTANEOUSLY — prod shipping code that test had not
# yet been verified on. v0.1.2 went out that way on 2026-07-30, safe only
# because nobody was on prod yet. That stops being acceptable at the 2026-08-14
# pilot start.
#
# Steady state is now COPY-promote (1.3a): `make promote VERSION=<tag>
# FROM=test TO=prod GO=1` runs cloudbuild.promote.yaml, copying the BYTE-IDENTICAL
# backend digest that test was verified on rather than rebuilding it. Kept
# (disabled) rather than deleted so it can be re-enabled as a rebuild fallback if
# a promote ever needs bypassing — flip `disabled` and re-apply.
resource "google_cloudbuild_trigger" "prod_release" {
  count = var.env == "prod" ? 1 : 0

  disabled = true

  project         = var.project_id
  location        = var.region
  name            = "aipla-prod-release"
  description     = "RETIRED (disabled 2026-07-30): tag-build fallback. Steady state is copy-promote — make promote FROM=test TO=prod."
  service_account = "projects/${var.project_id}/serviceAccounts/${google_service_account.runtime.email}"

  repository_event_config {
    repository = google_cloudbuildv2_repository.app.id
    push {
      tag = "^v.*$"
    }
  }

  filename      = "cloudbuild.yaml"
  substitutions = local.deploy_substitutions
}

# prod: mcp-sandbox release trigger (parity with test_sandbox_release, env=prod).
resource "google_cloudbuild_trigger" "prod_sandbox_release" {
  count = var.env == "prod" ? 1 : 0

  project         = var.project_id
  location        = var.region
  name            = "aipla-prod-sandbox-release"
  description     = "Build + deploy aipla-v01-sandbox on tag push vX.Y.Z (prod)."
  service_account = "projects/${var.project_id}/serviceAccounts/${google_service_account.runtime.email}"

  repository_event_config {
    repository = google_cloudbuildv2_repository.app.id
    push {
      tag = "^v.*$"
    }
  }

  filename = "infrastructure/mcp-sandbox/cloudbuild.yaml"
  substitutions = {
    _PROJECT_ID                        = var.project_id
    _SERVICE_NAME                      = "aipla-v01-sandbox"
    _REGION                            = var.region
    _ARTIFACT_REGISTRY_REPO_URL_CLIENT = "${var.region}-docker.pkg.dev/${var.project_id}/${var.ar_repo}"
    _LOGS_BUCKET                       = "gs://${var.project_id}-aipla-v01-logs"
    _ALLOWED_HOST_ORIGINS              = local.sandbox_allowed_host_origins
    _IMAGE_TAG                         = "$${TAG_NAME}"
  }
}

# prod: the PROMOTE trigger — how prod is actually deployed.
#
# Manual (no repository_event_config push block), invoked by
# scripts/promote-env.sh as:
#   gcloud builds triggers run aipla-prod-promote --tag=vX.Y.Z \
#     --substitutions=_VERSION=vX.Y.Z
#
# WHY A TRIGGER AND NOT `gcloud builds submit`: `submit` uploads the operator's
# LOCAL WORKING TREE as the build source, so the frontend prod runs would be
# built from whatever is checked out on someone's laptop. That is why the
# earlier script needed a HEAD==tag guard — a seatbelt on a design that should
# not need one. `triggers run --tag` makes Cloud Build check the repo out AT THE
# TAG, so the tag is the single source of truth and the laptop leaves the supply
# chain entirely. This mirrors sunholo-data/docparse `scripts/release.sh promote`
# (`gcloud builds triggers run promote-to-prod`), which had the mechanism right
# from the start; AIPLA's design doc reimplemented the promotion MODEL without
# carrying over the MECHANISM. Corrected 2026-07-30.
#
# `git_file_source` + `source_to_build` are what make a manual trigger resolve a
# revision; `--tag` at run time overrides the ref below.
resource "google_cloudbuild_trigger" "prod_promote" {
  count = var.env == "prod" ? 1 : 0

  project         = var.project_id
  location        = var.region
  name            = "aipla-prod-promote"
  description     = "Promote a tested release test→prod: copy backend digest, rebuild frontend from the tag. Run with --tag=vX.Y.Z."
  service_account = "projects/${var.project_id}/serviceAccounts/${google_service_account.runtime.email}"

  source_to_build {
    repository = google_cloudbuildv2_repository.app.id
    ref        = "refs/heads/dev" # overridden per-run by `--tag`
    repo_type  = "GITHUB"
  }

  git_file_source {
    path       = "cloudbuild.promote.yaml"
    repository = google_cloudbuildv2_repository.app.id
    revision   = "refs/heads/dev" # overridden per-run by `--tag`
    repo_type  = "GITHUB"
  }

  # _VERSION is deliberately NOT set here — it is passed per run. A promote
  # without an explicit frozen version is a rebuild, and the pipeline's
  # guard-version step fails the build if it is empty.
  substitutions = local.promote_substitutions
}

# prod: the SAME promote pipeline, reachable WITHOUT a laptop.
#
# RETIRED — disabled 2026-08-13. Kept, not deleted, like `prod_release` above:
# flip `disabled` and re-apply to bring the laptop-free route back.
#
# WHAT IT WAS FOR. The terminal trigger above is the fast path — `make promote …
# GO=1` — but it was the ONLY way prod moved, which made a working laptop a
# dependency of shipping: on holiday, with a dead machine, or with someone else
# covering, prod was stuck. This trigger closed that by having a `v*` tag create
# a prod promote build PAUSED pending approval, in a place reachable from a
# browser or a phone.
#
# WHY IT IS OFF. The queue it creates never drains by itself. A queued promote
# does not expire and stays pinned to the tag that created it, so EVERY tag ever
# pushed left one behind — and approving a stale one deploys that OLDER version
# over prod, through a button whose entire visual language says "safe". By
# 2026-08-13 the queue held five (v0.1.13–v0.1.17); on 2026-08-07 it held
# v0.1.9 and v0.1.10 three days after prod had moved to v0.1.11. Nothing in the
# release process swept it, so the hazard grew once per release and the
# mitigation was "remember to reject them", which is not a mitigation.
#
# The cost of turning it off is real and accepted: shipping to prod now requires
# a machine that can run `make promote`. That is a smaller, more visible failure
# (nobody can ship) than the one it replaces (someone ships backwards without
# noticing). Re-enable when the queue is swept automatically, or when the cover
# story needs it — and if you do, sweep it as the last step of every release.
#
# Note this does NOT re-arm tag→prod deploys: `prod_release` above stays
# disabled too. With both off, a `v*` tag reaches test only, and prod moves
# solely by an explicit `make promote`.
resource "google_cloudbuild_trigger" "prod_promote_on_tag" {
  count = var.env == "prod" ? 1 : 0

  disabled = true

  project         = var.project_id
  location        = var.region
  name            = "aipla-prod-promote-on-tag"
  description     = "RETIRED (disabled 2026-08-13): laptop-free promote route. Its approval queue never drained and stale entries silently rolled prod back. Steady state is the terminal route — make promote FROM=test TO=prod GO=1."
  service_account = "projects/${var.project_id}/serviceAccounts/${google_service_account.runtime.email}"

  repository_event_config {
    repository = google_cloudbuildv2_repository.app.id
    push {
      tag = "^v.*$"
    }
  }

  filename = "cloudbuild.promote.yaml"

  approval_config {
    approval_required = true
  }

  substitutions = merge(
    local.promote_substitutions,
    {
      # Unlike the manual trigger, the version is NOT operator-supplied: it is
      # the tag that fired the build. `$${...}` is TF-escaped so the literal
      # ${TAG_NAME} reaches Cloud Build.
      _VERSION = "$${TAG_NAME}"
    },
  )
}

# Runbook step 6, done 2026-07-30 (see docs/ops/runbooks/prod-cut.md):
#   * cross-project artifactregistry.reader → google_project_iam_member
#     .promote_source_reader in iam.tf (the one perm copy-backend lacked).
#   * prod_release disabled above, so a `v*` tag no longer reaches prod.
#   * prod_promote (above) — prod's real deploy path, source-from-tag.
#
# NOTE the asymmetry: `aipla-prod-sandbox-release` (below) is STILL tag-fired.
# The sandbox is static artefact HTML built deterministically from the tag, with
# no tested-digest to preserve and no promote pipeline covering it, so gating it
# would block sandbox updates behind a pipeline that cannot carry them. A bad
# sandbox deploy degrades sims, not the tutor. Revisit if that risk changes.
