.PHONY: backfill-rag-status sync-tutor-assignments tf-plan tf-apply tf-local tf-fmt check-iam-posture check-spend-ceiling spend-ceiling check-eu-log-routing eu-log-routing list-privacy-acks check-domains deploy-status dev dev-local dev-recompile dev-status dev-stop proxy-check logs cloud-logs cloud-errors cloud-build verify-chat-logs smoke-session-persistence smoke-chat-resume smoke-curriculum-content smoke-teacher-cli help cli-install cli-reinstall cli-uninstall cli-doctor cli-selftest-mock cli-selftest-live cli-selftest seed seed-job seed-demo-codes check-role list-roles list-unregistered grant-researcher revoke-researcher sim-workshop register-demo-teacher force-seed-demo bind-demo-code reset-group-state provision-curriculum-rag provision-agent-engine copy-docparse-secret seed-curriculum backfill-curriculum-content backfill-document-skill-ids seed-curriculum-folders check-auth-config migrate-clear-persona-voice-override docs-linkcheck check-skills sim-build sim-build-check smoke-sim guides guides-pdf check-guides guide-screens seed-guide-corpus guide-staleness

# Seed SKILL.md templates -> Firestore. Since P1.3 the Cloud Build deploy runs
# this automatically via the `aipla-seed-skills` Cloud Run job (see
# `make seed-job` / cloudbuild.yaml), so a normal deploy no longer needs a
# manual seed. This HTTP-based target remains for seeding WITHOUT a deploy
# (e.g. a template tweak you want live before the next build) — it mints an ID
# token and calls the admin endpoint.
#   make seed              # dev (default)
#   make seed ENV=test
seed:
	@scripts/seed-platform-skills.sh $(ENV)

# P1.3 — seed via the Cloud Run JOB (runs as the aipla-v6@ runtime SA; writes
# Firestore directly, no ID-token mint). This is the SAME path Cloud Build runs
# post-deploy; use it to (re)create the job or seed a deployed env from a
# laptop. Derives the backend image from the live service when --image is unset.
#   make seed-job ENV=dev          # create/update the job + run it now
#   make seed-job ENV=dev EXECUTE=0  # create/update only, don't run
seed-job:
	@scripts/deploy-seed-job.sh $(ENV) $(if $(filter 0,$(EXECUTE)),,--execute)

# (Re)assert the demo student join code(s) (default aipla-demo-1, ~300d TTL)
# against a deployed env. Like `seed`, this is a MANUAL post-deploy step (the
# admin mint-demo-group call 403s inside Cloud Build). Run it after a deploy or
# whenever a demo code has lapsed (TTL) / been wiped (clean-slate GROUPS=1),
# else verify-chat-logs / smoke-* (GROUP=aipla-demo-1) break.
#   make seed-demo-codes ENV=dev
#   CODES="aipla-demo-1 aipla-demo-2" make seed-demo-codes ENV=dev
seed-demo-codes:
	@scripts/seed-demo-codes.sh $(ENV)

# Read a Firebase user's custom claims (role:researcher, admin,
# programmeAdmin) against a deployed env. Read-only. Claims are granted
# PER ENVIRONMENT with no sync between them, which is why "it works on
# test but not prod" is usually a missing grant, not a seeding problem —
# see scripts/check-user-role.sh's header for the incident this closes.
#   make check-role ENV=prod UID=m@sunholo.com
check-role:
	@scripts/check-user-role.sh $(ENV) $(UID)

# The listing twin: "who are the researchers on prod?" — every role holder on
# one env (researcher / admin / programme-admin). Plain teachers are not listed.
#   make list-roles ENV=prod
list-roles:
	@scripts/aiplatform-admin.sh $(ENV) list-roles

# WHO IS BEING REFUSED RIGHT NOW? The register says who was INVITED; this says
# who actually signed in and holds no active grant. The two drift apart silently
# — the register is keyed by email, and Google decides which email comes back,
# so a teacher invited as x@school.dk whose browser hands over a personal Gmail
# appears here and NOWHERE else. Run it after every onboarding round.
# First run (2026-09-22) found six teachers refused since 2026-08-21, four with
# real classes built that could never run.
#   make list-unregistered ENV=prod
list-unregistered:
	@scripts/aiplatform-admin.sh $(ENV) list-unregistered

# Grant/revoke a claim on ONE env, token minted for you. Remember claims do
# not sync between envs — grant on each env the person needs. Takes effect
# on their next token refresh (sign out/in to force it).
#   make grant-researcher ENV=prod UID=m@sunholo.com
#   make revoke-researcher ENV=prod UID=m@sunholo.com
grant-researcher:
	@scripts/aiplatform-admin.sh $(ENV) grant-researcher $(UID)
revoke-researcher:
	@scripts/aiplatform-admin.sh $(ENV) revoke-researcher $(UID)

# Answer a "may I use the Sim workshop?" mail: switch the per-teacher feature
# on (or OFF=1 off) for one or more register emails. Same write as the toggle a
# researcher has on /teacher/programme. See docs/ops/runbooks/access-requests.md.
#   make sim-workshop ENV=prod EMAIL="a@school.dk b@school.dk"
#   make sim-workshop ENV=prod EMAIL=a@school.dk OFF=1
sim-workshop:
	@test -n "$(EMAIL)" || { echo 'EMAIL= is required (space-separated for several)'; exit 2; }
	@scripts/aiplatform-admin.sh $(ENV) set-feature $(EMAIL) $(if $(OFF),--off)

# Put the demo class's OWNER on the access register, so demo turns are allowed
# to spend. Without it the spend gate refuses every `aipla-demo-1` turn with
# `student_owner_not_registered` before an agent runs — which made
# `make verify-chat-logs` and the smoke scripts fail on dev and test in a way
# that looked like a broken pipeline and was not. Dry run unless GO=1.
#   make register-demo-teacher ENV=dev
#   make register-demo-teacher ENV=dev GO=1
register-demo-teacher:
	@cd backend && GOOGLE_CLOUD_PROJECT=aipla-$(ENV)-2026 uv run python -m scripts.register_demo_teacher $(if $(GO),--apply,)

# Force-seed the CURRENT demo activities into every existing teacher's "Demo
# class" (the onboarding seed no-ops for teachers who already own a class, so
# growing the demo set never reaches them). Idempotent by title. Dry-run unless
# APPLY=1; touches only each teacher's Demo class. Run after the demo set grows.
#   make force-seed-demo ENV=dev            # dry-run (preview)
#   make force-seed-demo ENV=dev APPLY=1    # write
#   make force-seed-demo ENV=dev APPLY=1 OWNER=<uid>   # one teacher
force-seed-demo:
	@cd backend && GOOGLE_CLOUD_PROJECT=aipla-$(ENV)-2026 uv run python -m scripts.force_seed_demo \
		$(if $(filter 1,$(APPLY)),--apply,) $(if $(OWNER),--owner $(OWNER),)

# Bind the shared demo student code to a Demo class so /lessons isn't empty.
# `seed-demo-codes` mints a code bound to a SKILL; /lessons renders
# my-activities, which resolves through anon_groups/<code>.classId. A code with
# no classId joins fine and then shows nothing — which is what test and prod
# looked like on 2026-08-14 while dev worked, so the student journey could only
# be rehearsed on dev. Run AFTER seed-demo-codes + force-seed-demo.
# NOTE aipla-demo-1 is a PUBLIC code: the script only accepts a class named
# exactly "Demo class", so it can never be pointed at a real pilot class.
#   make bind-demo-code ENV=test            # dry-run (preview)
#   make bind-demo-code ENV=test APPLY=1    # write
bind-demo-code:
	@cd backend && GOOGLE_CLOUD_PROJECT=aipla-$(ENV)-2026 uv run python -m scripts.bind_demo_code_to_class \
		$(if $(filter 1,$(APPLY)),--apply,) $(if $(CODE),--code $(CODE),)

# Clean-slate the anonymous-group session state for an env: wipe the
# group_sessions pointers (always) and chat_sessions mirror (SESSIONS=1),
# optionally the anon_groups codes (GROUPS=1 — invalidates all codes).
# Use when stale group→session pointers orphan history (see the script header).
#   make reset-group-state ENV=dev                 # pointers only
#   make reset-group-state ENV=dev SESSIONS=1      # + chat_sessions metadata
#   make reset-group-state ENV=dev SESSIONS=1 GROUPS=1   # full nuke incl. codes
reset-group-state:
	@scripts/reset-group-state.sh $(ENV) $(if $(filter 1,$(SESSIONS)),--sessions) $(if $(filter 1,$(GROUPS)),--groups)

# Provision the curriculum RAG corpus for an env (1.1.25 M2/M5): enables the
# Vertex AI API, grants IAM, creates/finds the RagManagedDb corpus, stores the
# resource name in Secret Manager, and wires it into the backend Cloud Run env.
# Idempotent. dev is script-provisioned; test/prod use the terraform module.
#   make provision-curriculum-rag ENV=dev
provision-curriculum-rag:
	@scripts/provision-curriculum-rag.sh $(ENV)

# Fill AGENT_ENGINE_ID: create the Vertex Agent Engine (europe-west1) + write the
# secret value. Terraform makes the secret shell; this is the per-env post-apply
# step (part of cutting a new env — see the prod-cut runbook).
#   make provision-agent-engine ENV=test
provision-agent-engine:
	@scripts/provision-agent-engine.sh $(ENV)

# Fill DOCPARSE_API_KEY on a fresh env by copying the value from one that has it.
#   make copy-docparse-secret FROM=dev TO=test
copy-docparse-secret:
	@scripts/copy-docparse-secret.sh $(FROM) $(TO)

# Seed the SHARED corpus with the cleared Danish stx physics material (1.1.25,
# A/B/C læreplan + vejledning). Reads the docparse-parsed markdown from the
# scoping site (NOT in this repo). Prereqs: corpus provisioned
# (provision-curriculum-rag) + aiplatform CLI authed as a teacher. Run ONCE per
# env (each ingest mints a fresh doc id).
#   make seed-curriculum ENV=dev                 # all levels
#   make seed-curriculum ENV=dev LEVELS="A"      # one level
seed-curriculum:
	@CURRICULUM_LEVELS="$(LEVELS)" scripts/seed-curriculum.sh $(ENV)

# Backfill curriculum_content for SHARED docs seeded before 1.1.33 M3 (so the
# læreplan/vejledning are readable in the viewer, not just retrievable). New
# ingests store content automatically — this only fixes the historical gap.
# Idempotent (skips docs that already have content). Add ARGS="--dry-run" first.
#   make backfill-curriculum-content ENV=dev ARGS="--dry-run"
#   make backfill-curriculum-content ENV=dev
backfill-curriculum-content:
	@scripts/backfill-curriculum-content.sh $(ENV) $(ARGS)

# Repair parsed_documents rows stored with skillId="" — every workbench upload
# before 2026-09-16 (the route read the form field as a query param), so the
# workbench could never list them. List first, then stamp per uid. Dry-run
# unless ARGS includes --go.
#   make backfill-document-skill-ids ENV=prod ARGS="--list"
#   make backfill-document-skill-ids ENV=prod ARGS="--uid anon-busygarden11 --skill-id <id> --go"
backfill-document-skill-ids:
	@scripts/backfill-document-skill-ids.sh $(ENV) $(ARGS)

# 1.1.151 F1 — stamp ragStatus (ready/failed) on curriculum docs written before
# it existed, and re-ingest a named doc via the same code as the teacher's
# "Prøv igen". Dry-run unless GO=1. `make backfill-curriculum-content` does NOT
# re-upload to RAG (it only fills the viewer's stored text), hence this target.
#   make backfill-rag-status ENV=dev
#   make backfill-rag-status ENV=dev GO=1
#   make backfill-rag-status ENV=prod REINGEST=<doc_id> GO=1
backfill-rag-status:
	@scripts/backfill-rag-status.sh $(ENV) $(if $(filter 1,$(GO)),--go) $(if $(REINGEST),--reingest $(REINGEST))

# 1.1.60 migration: seed the nine Danish stx physics areas as SHARED curriculum
# folders and relocate docs still carrying a physics area in `subject` (subject
# is now the BROAD class — Fysik/Matematik/... — and the areas are folders).
# Idempotent. Docs with no subject are left for the classifier, not guessed.
#   make seed-curriculum-folders ENV=dev ARGS="--dry-run"
#   make seed-curriculum-folders ENV=dev
seed-curriculum-folders:
	@scripts/seed-curriculum-folders.sh $(ENV) $(ARGS)

# Assert an env's Firebase auth config can actually sign a teacher in
# (authorized domains + the google.com provider). Catches the 2026-08-03 class
# of bug: a console-era setting present on dev and missing on the
# Terraform-cut envs, invisible to every deploy and smoke.
#   make check-auth-config            # all three envs
#   make check-auth-config ENV=prod
check-auth-config:
	@scripts/check-auth-config.sh $(if $(ENV),$(ENV),)

# Clear stale per-class voice overrides on classes that already name a persona,
# so the persona's voice takes effect (fixes "switched persona, avatar changed
# but the spoken voice stayed the old override"). Idempotent. Dry-run first.
#   make migrate-clear-persona-voice-override ENV=dev ARGS="--dry-run"
#   make migrate-clear-persona-voice-override ENV=dev
migrate-clear-persona-voice-override:
	@scripts/migrate-clear-persona-voice-override.sh $(ENV) $(ARGS)

# Verify relative links across the docs tree (default: docs/). Catches the
# link-rot that doc relocations introduce when inbound/outbound paths aren't
# updated. ARGS overrides the scan root, e.g. `make docs-linkcheck ARGS=docs/design/aipla`.
docs-linkcheck:
	@python3 scripts/check-doc-links.py $(ARGS)

# Launch backend (port 1956) + frontend (port 3000) for local development.
# Logs stream to stdout; Ctrl-C stops both.
dev:
	@chmod +x scripts/dev.sh
	@scripts/dev.sh

# The how-to guides are APP CONTENT since 1.1.116: edit
# frontend/content/guides/<slug>.md and the page at /guides/<slug> IS the guide.
# There is no render step and no quarto. This gate is what CI runs on them.
guides: ## Check the how-to guides' front matter, translations and screenshots
	@cd frontend && node scripts/check-guides-content.mjs

# Print each guide page to PDF with Playwright — the downloadable copy, and what
# `make seed-guide-corpus` ingests. Prints the LIVE page, so the PDF cannot
# disagree with what a reader sees.
#   make guides-pdf                                  # deployed dev
#   make guides-pdf BASE_URL=http://localhost:3456   # local dev server
guides-pdf: ## Print the guide pages to frontend/public/guides/*.pdf (Playwright)
	@chmod +x scripts/render-guide-pdfs.sh
	@scripts/render-guide-pdfs.sh

# Capture real teacher-guide screenshots with Playwright: logs into the deployed
# dev frontend as the test teacher (co-pilot + concept-map features on) and
# writes frontend/public/guides/assets/ — the images the guide pages serve.
# Reprint the PDFs with `make guides-pdf` once the new shots are deployed.
guide-screens:
	@chmod +x scripts/capture-guide-screens.sh
	@scripts/capture-guide-screens.sh

# Seed the how-to guides into the platform itself: ingest the guide PDFs into the
# shared curriculum corpus (subject "AIPLA guides") + an onboarding class with
# teacher + student + researcher tutors grounded in them. Dogfoods the product.
# Idempotent — re-run to publish updated guides (see the .mjs header).
# Dry-run unless GO=1. Runs as the env's runtime SA through /api/admin/guide-corpus/*
# (no person's account; needs serviceAccountTokenCreator on aipla-v6@, like list-roles).
# GUIDE_EXCLUDE=<slug,…> leaves unreleased guides out; GUIDE_SLUGS=<slug,…> seeds a
# subset (and never prunes).
#   make seed-guide-corpus ENV=prod GUIDE_EXCLUDE=t5-introduce-the-tutor          # dry run
#   make seed-guide-corpus ENV=prod GUIDE_EXCLUDE=t5-introduce-the-tutor GO=1     # write
seed-guide-corpus:
	@chmod +x scripts/seed-guide-corpus.sh
	@GO="$(GO)" GUIDE_SLUGS="$(GUIDE_SLUGS)" GUIDE_EXCLUDE="$(GUIDE_EXCLUDE)" scripts/seed-guide-corpus.sh $(ENV)

# Flag guides that may be out of date: compares each guide against the UI
# surfaces it documents (docs/guides/guide-surfaces.json). Heuristic — a prompt
# to look. Add --strict (via scripts/) to fail CI on drift.
guide-staleness:
	@chmod +x scripts/check-guide-staleness.sh
	@scripts/check-guide-staleness.sh

# AIPLA — launch backend + frontend + MCP sandbox in LOCAL_MODE.
# Pre-seeds group code LOCAL and the problem-set-hints skill. Auto-installs
# sandbox node_modules on first run. Ctrl-C stops everything.
# Model auth: GEMINI_API_KEY in backend/.env (Express Mode, no GCP) OR
# `gcloud auth application-default login` (Vertex AI).
dev-local:
	@chmod +x scripts/dev-local.sh
	@scripts/dev-local.sh

# Probe the local dev stack: backend health, frontend proxy, sandbox,
# AND the LOCAL group join. Exits 0 if everything is healthy.
dev-status:
	@chmod +x scripts/dev-status.sh
	@scripts/dev-status.sh

# Soft restart of just the frontend (Next.js): kills listener, clears
# .next, restarts. Backend + sandbox + open browser tabs stay alive.
# Use when chat/page wedges with "Cannot find module './NNN.js'" or
# "/_app" webpack-runtime errors — the recurring stale-.next failure
# mode. dev-local auto-clears .next on cold start; this is the in-
# session equivalent.
dev-recompile:
	@chmod +x scripts/dev-recompile.sh
	@scripts/dev-recompile.sh

# Stop anything listening on the dev ports (1956 / 3456 / 3457). Use when
# dev-local.sh died ungracefully and you need a clean restart.
dev-stop:
	@chmod +x scripts/dev-stop.sh
	@scripts/dev-stop.sh

# Smoke-test the frontend→backend proxy bridge locally.
# Starts both servers, probes /api/proxy/health, then exits.
proxy-check:
	@chmod +x scripts/try-proxy-local.sh
	@scripts/try-proxy-local.sh

logs:
	@scripts/logs.sh

# Tail Cloud Run logs from the deployed frontend (ui container).
# For backend sidecar: `./scripts/cloud-logs.sh tail backend`.
# For sandbox: `./scripts/cloud-logs.sh tail sandbox`.
cloud-logs:
	@chmod +x scripts/cloud-logs.sh
	@scripts/cloud-logs.sh tail

# Show the last 50 errors across all deployed AIPLA services.
cloud-errors:
	@chmod +x scripts/cloud-logs.sh
	@scripts/cloud-logs.sh errors

# Is a deployed env healthy? Sorts the last HOURS of warnings/errors into
# problems / look-at / recovered / known / noise, plus browser errors and sim
# checks. Read-only. Exit 1 on problems, 2 if the logs could not be read.
#   make log-health ENV=prod [HOURS=24]
.PHONY: log-health test-log-health
log-health:
	@test -n "$(ENV)" || { echo "ENV is required: make log-health ENV=prod [HOURS=24]"; exit 1; }
	@python3 scripts/log_health.py $(ENV) --hours $(or $(HOURS),24)

test-log-health:
	@python3 -m unittest discover -s scripts/tests -p 'test_log_health.py'

# Show recent Cloud Build runs + tail the most recent log.
cloud-build:
	@chmod +x scripts/cloud-logs.sh
	@scripts/cloud-logs.sh build

# End-to-end smoke for the chat-log pipeline (SEQUENCE 1.2): join a group,
# drive a real turn, and confirm it reached BigQuery via the report's
# BQ-only mode (?source=bq). Needs no credentials — the group JWT carries
# the whole flow. Override GROUP / ENV:
#   make verify-chat-logs GROUP=aipla-demo-1 ENV=dev
ENV ?= dev

.PHONY: adk-conformance
adk-conformance:
	$(MAKE) -C backend adk-conformance
GROUP ?= aipla-demo-1
verify-chat-logs:
	@uv run --directory cli aiplatform --env $(ENV) logs verify $(GROUP)

# 1.F session-persistence smoke: join → bootstrap → rejoin → restore → reset
# Drives a LOCAL_MODE backend; override URL for deployed:
#   make smoke-session-persistence URL=https://aipla-backend-...
smoke-session-persistence:
	@chmod +x scripts/smoke-v1-session-persistence.sh
	@scripts/smoke-v1-session-persistence.sh

# Chat RESUME / history-readback smoke — the demo-readiness gate for the
# reload-shows-history path. Joins a group, ensures a real tutor turn, then
# reads it back through GET /sessions/{id}/messages TWICE (reload sim) and
# asserts persistence + stable readback. No creds (group JWT). Targets the
# DEPLOYED dev frontend proxy by default; override BASE / GROUP:
#   make smoke-chat-resume GROUP=wooly-kettle-61
smoke-chat-resume:
	@chmod +x scripts/smoke-chat-resume.sh
	@scripts/smoke-chat-resume.sh

# Student curriculum-content auth smoke — guards the dual-audience 401 regression
# (commit 71daf47): a student opening a shared doc in the workbench must send the
# anonymous-GROUP token, not the teacher token. Join → resolve active activity →
# read a cited doc → assert AUTHENTICATED (never 401). No creds (group JWT).
# Targets the deployed dev frontend proxy; override BASE / GROUP:
#   make smoke-curriculum-content GROUP=aipla-demo-1
smoke-curriculum-content:
	@chmod +x scripts/smoke-curriculum-content.sh
	@scripts/smoke-curriculum-content.sh

# 1.G-Ph3 teacher CLI smoke: class new/list/get/lessons/groups/delete round-trip
# Requires make dev with LOCAL_MODE=1, or a deployed backend:
#   make smoke-teacher-cli URL=https://aipla-backend-... AIPLATFORM_ID_TOKEN=<token>
smoke-teacher-cli:
	@chmod +x scripts/smoke-v1-teacher-cli.sh
	@scripts/smoke-v1-teacher-cli.sh

# Build-once artifact promotion (tag->test, copy->prod). Wraps
# scripts/promote-env.sh (the single promotion implementation). Defaults to a
# dry-run plan; pass GO=1 to actually submit. Override FROM / TO / VERSION:
#   make promote VERSION=v1.1.40              # dry-run plan (test->prod)
#   make promote VERSION=v1.1.40 GO=1         # submit
#   make promote FROM=dev TO=test VERSION=v1.1.40 GO=1
# See docs/design/aipla/v1.0.0-pilot/build-once-artifact-promotion.md.
FROM ?= test
TO ?= prod
VERSION ?=
GO ?=
# GO=1 passes --yes, NOT "no flag at all".
#
# It used to pass neither --dry-run nor --yes, so the script fell through to its
# interactive `read -r -p` confirmation. A make recipe has no TTY, so read hit
# EOF, the answer was empty, and the script correctly aborted — surfacing as a
# bare `make: *** [promote] Error 1` with the plan printed above it, which reads
# exactly like the promotion failed rather than like it was never attempted.
# Found on 2026-08-04 while restoring prod, i.e. the worst possible moment.
#
# GO=1 IS the confirmation, same contract as tf-apply. The belt-and-braces
# "also type y" was never reachable through make anyway.
promote:
	@chmod +x scripts/promote-env.sh
	@test -n "$(VERSION)" || { echo "VERSION is required (e.g. make promote VERSION=v1.1.40)"; exit 1; }
	@scripts/promote-env.sh --from $(FROM) --to $(TO) --version $(VERSION) $(if $(GO),--yes,--dry-run)

# --- Terraform (infrastructure/env) ---
#
# These drive the Cloud Build triggers, NOT a local terraform binary: the build
# runs as aipla-terraform@ with the enumerated roles, so an apply does not
# depend on whose laptop it was launched from. See
# infrastructure/env/cloudbuild.terraform.yaml.
#
# tf-plan is also runnable ad hoc; the same plan runs automatically on every
# push to dev that touches infrastructure/env/**.

# The ENV guard checks the VALUE, not just presence: `ENV` is a POSIX shell
# variable that make inherits, so it is frequently already set to `dev` in the
# ambient environment. A `test -n "$(ENV)"` guard therefore passes on a bare
# `make tf-apply` and quietly targets dev — the one env the README says must
# never be applied, because doing so adopts live script-provisioned resources.
tf-plan:
	@case "$(ENV)" in test|prod) ;; *) echo "ENV must be test or prod (got '$(ENV)'). dev is plan-only by hand — see infrastructure/env/README.md."; exit 1 ;; esac
	@gcloud builds triggers run aipla-$(ENV)-infra-plan \
		--project=aipla-$(ENV)-2026 --region=europe-north1 --branch=dev

# Applies for real. _CONFIRM=APPLY is the confirmation — the trigger plans and
# stops without it, so this target is the only easy way to mutate infra.
tf-apply:
	@case "$(ENV)" in test|prod) ;; *) echo "ENV must be test or prod (got '$(ENV)'). dev is plan-only by hand — see infrastructure/env/README.md."; exit 1 ;; esac
	@test -n "$(GO)" || { echo "Refusing to apply without GO=1. Run 'make tf-plan ENV=$(ENV)' and read the plan first."; exit 1; }
	@gcloud builds triggers run aipla-$(ENV)-infra-apply \
		--project=aipla-$(ENV)-2026 --region=europe-north1 --branch=dev \
		--substitutions=_CONFIRM=APPLY

# LOCAL terraform — bootstrap and disaster recovery ONLY. Everything routine
# goes through tf-plan/tf-apply above, which run in Cloud Build with no laptop
# credential in the path. Use this when there is no CI to run: a fresh env
# (the triggers are themselves Terraform resources) or an env whose triggers
# have been destroyed.
#
# scripts/tf.sh binds env -> backend prefix -> tfvars from ONE argument, so the
# init and the var-file cannot disagree. That mismatch is what destroyed prod on
# 2026-08-03; never hand-run `terraform init`/`apply` in that directory.
# Assert the IAM posture the repo claims: nobody holds roles/editor, the compute
# default SA is disabled, break-glass owner exists. Exists because a Terraform
# resource reported success having done nothing, and `plan` said "No changes"
# forever afterwards — state cannot be the witness for its own correctness.
# Exactly the gate the pipeline's first step runs (`fmt -check -recursive`).
# Exists because plain `terraform fmt` in infrastructure/env does NOT reach
# envs/*.tfvars — they are a subdirectory — so local formatting can look clean
# while CI's recursive check fails. That has now cost two red builds.
tf-fmt:
	@cd infrastructure/env && terraform fmt -recursive && terraform fmt -check -recursive && echo "FMT OK (matches CI)"

check-iam-posture:
	@./scripts/check-iam-posture.sh $(ENVS)

# The platform-wide daily spend ceiling — the control that actually STOPS spend
# (the billing budget in infrastructure/env/spend_ceiling.tf only reports it).
# Since 2026-10-01 it is the programme daily budget in block mode, not the
# Vertex `global` quota: Gemini moved to the `eu` endpoint, which has no daily
# quota. Verify-only by default; APPLY=1 to write it. Always reads the deployed
# value back — a write that did nothing must not read as a ceiling in place.
check-spend-ceiling:
	@./scripts/spend-ceiling.sh $(or $(ENV),dev)

spend-ceiling:
	@./scripts/spend-ceiling.sh $(or $(ENV),dev) $(if $(filter 1,$(APPLY)),--apply,)

# EU residency for application logs: routes the _Default sink to a europe-north1
# bucket (the default bucket is `global` and cannot be moved). Verify-only by
# default; APPLY=1 to write. Reads the deployed routing back.
# Which teachers have acknowledged the privacy notice (KU legal, 2026-10-05)?
# Read-only. VERSION= narrows to one notice version.
list-privacy-acks:
	@cd backend && uv run python scripts/list_privacy_acks.py $(or $(ENV),dev) $(if $(VERSION),--version $(VERSION),)

check-eu-log-routing:
	@./scripts/eu-log-routing.sh $(or $(ENV),dev)

eu-log-routing:
	@./scripts/eu-log-routing.sh $(or $(ENV),dev) $(if $(filter 1,$(APPLY)),--apply,)

# Is the ku.dk cutover actually complete? Most of the chain comes up by itself
# once UCPH IT create the records. The sandbox's ALLOWED_HOST_ORIGINS does NOT —
# it is read at deploy time — and it fails invisibly: the site loads, sign-in
# works, and every simulation is blocked.
check-domains:
	@./scripts/check-custom-domains.sh $(ENVS)

# What is ACTUALLY running where. STEP 0 of any promotion: the version to
# promote comes from here, never from a doc or a runbook example — both drift,
# and on 2026-08-04 both said v0.1.4 while test had been on v0.1.5 for a day.
deploy-status:
	@./scripts/deploy-status.sh $(ENVS)

# 1.1.140 M2: copy tutor→framework assignments from one env to another. Prod is
# the source of truth (researchers assign there); test/dev drift silently
# otherwise, and `make deploy-status` reports that drift. Dry-run unless GO=1;
# PRUNE=1 also removes target-only rows; TO=prod is refused unless FORCE=1.
#   make sync-tutor-assignments FROM=prod TO=test
#   make sync-tutor-assignments FROM=prod TO=test GO=1
sync-tutor-assignments:
	@test -n "$(FROM)" -a -n "$(TO)" || { echo "usage: make sync-tutor-assignments FROM=prod TO=test [GO=1] [PRUNE=1] [FORCE=1]"; exit 2; }
	@cd backend && uv run python scripts/sync_tutor_assignments.py --from $(FROM) --to $(TO) \
		$(if $(filter 1,$(GO)),--go) $(if $(filter 1,$(PRUNE)),--prune) $(if $(filter 1,$(FORCE)),--force)

# 1.1.148 — researcher corrections of the fidelity judge as a calibration set
# (decided by M 2026-10-08: shared + calibration set). READ-ONLY on the env:
# reads rubric_reviews + rubric_runs, writes a LOCAL JSONL (default
# backend/exports/calibration-<env>.jsonl, gitignored) and prints agreement per
# framework and construct. Same rows as GET /api/research/calibration-set.
#   make calibration-set ENV=prod
#   make calibration-set ENV=prod FRAMEWORK=toulmin OUT=/tmp/cal.jsonl
.PHONY: calibration-set test-calibration-set
calibration-set:
	@test -n "$(ENV)" || { echo "usage: make calibration-set ENV=dev|test|prod [FRAMEWORK=<id>] [OUT=<path>]"; exit 2; }
	@cd backend && uv run python scripts/export_calibration_set.py --env $(ENV) \
		$(if $(FRAMEWORK),--framework $(FRAMEWORK)) $(if $(OUT),--out $(abspath $(OUT)))

test-calibration-set:
	@cd backend && uv run pytest tests/unit/test_calibration_set.py -q

# 1.1.150 M2 — stamp createdBy/createdVia/createdAt onto tutors, custom approaches
# and custom personas written before those fields existed. Only certain values:
# createdAt from Firestore's create_time, createdBy from authorUid, createdVia=seed
# for platform-seed rows (else left "not recorded"). Never overwrites. Dry-run
# unless GO=1. ⚠️ Only once the release whose models carry the fields serves
# ALL of that env's traffic — an older revision drops a row it cannot validate.
# dev, then test; prod is M's to run.
#   make backfill-authored-provenance ENV=dev
#   make backfill-authored-provenance ENV=dev GO=1
.PHONY: backfill-authored-provenance
backfill-authored-provenance:
	@test -n "$(ENV)" || { echo "usage: make backfill-authored-provenance ENV=dev|test|prod [GO=1]"; exit 2; }
	@cd backend && uv run python scripts/backfill_authored_provenance.py --env $(ENV) $(if $(filter 1,$(GO)),--go)

# 1.1.146 M3: restore the class binding of join codes an old Revoke hard-deleted,
# as tombstones (still revoked, reviewable again). Dry-run unless GO=1; ENV=prod
# without CLASS= is refused unless FORCE=1. Idempotent. Never deletes anything.
#   make repair-revoked-codes ENV=prod CLASS=0be138dda057
#   make repair-revoked-codes ENV=prod CLASS=0be138dda057 GO=1
.PHONY: repair-revoked-codes
repair-revoked-codes:
	@test -n "$(ENV)" || { echo "usage: make repair-revoked-codes ENV=dev|test|prod [CLASS=<id>] [GO=1] [FORCE=1]"; exit 2; }
	@cd backend && uv run python -m scripts.repair_revoked_group_codes --env $(ENV) \
		$(if $(CLASS),--class $(CLASS)) $(if $(filter 1,$(GO)),--go) $(if $(filter 1,$(FORCE)),--force)

# Backfill 1.1.139 M0 structured concepts for one class's past sessions, so
# the lesson overview can read lessons summarised before M0. Dry run by
# default (lists the model calls it would make); GO=1 runs them.
#   make backfill-lesson-concepts ENV=prod CLASS=<id> [DATE=2026-09-29] [GO=1]
.PHONY: backfill-lesson-concepts
backfill-lesson-concepts:
	@test -n "$(ENV)" -a -n "$(CLASS)" || { echo "usage: make backfill-lesson-concepts ENV=dev|test|prod CLASS=<id> [DATE=YYYY-MM-DD] [GO=1] [REDO=1]"; exit 2; }
	@cd backend && uv run python -m scripts.backfill_lesson_concepts --env $(ENV) --class $(CLASS) \
		$(if $(DATE),--date $(DATE)) $(if $(filter 1,$(GO)),--go) $(if $(filter 1,$(REDO)),--redo)

# What screen sizes are people using? Read-only distribution of the
# `aipla_client_env` beacons (viewport width bucket x surface, DPR, pointer).
#   make screen-sizes ENV=prod            # last 30 days
#   make screen-sizes ENV=prod DAYS=7
#   make screen-sizes ENV=prod DRY_RUN=1  # print the gcloud command only
.PHONY: screen-sizes
DAYS ?= 30
screen-sizes:
	@./scripts/screen-sizes.sh $(if $(filter 1,$(DRY_RUN)),--dry-run) $(ENV) $(DAYS)

# What happened to the photos students picked? Read-only summary of the
# `aipla_client_upload` beacons: staged, or refused in the browser (person
# screen, cap, not an image, unreadable), by device type, MIME and version.
#   make upload-outcomes ENV=prod [DAYS=14] [DRY_RUN=1]
.PHONY: upload-outcomes
upload-outcomes:
	@./scripts/upload-outcomes.sh $(if $(filter 1,$(DRY_RUN)),--dry-run) $(ENV) $(DAYS)

# Teacher-readable release notes from conventional-commit subjects, grouped by
# audience, one section per tag in the range. Markdown for Teams. No AI.
#   make release-notes FROM=v0.1.69 TO=v0.1.74
#   make release-notes FROM=v0.1.74            # TO defaults to HEAD
#   make release-notes FROM=v0.1.69 ALL=1      # keep docs/test/chore commits
.PHONY: release-notes test-release-notes
release-notes:
	@test -n "$(FROM)" || { echo "FROM is required, e.g. make release-notes FROM=v0.1.69 TO=v0.1.74"; exit 1; }
	@python3 scripts/release_notes.py $(FROM) $(or $(TO),HEAD) $(if $(filter 1,$(ALL)),--all)

test-release-notes:
	@python3 -m unittest discover -s scripts/tests -p 'test_release_notes.py'

# Time and tokens one stretch of a Claude Code session spent (e.g. building a
# sim), read from its transcript. Log results in
# docs/design/aipla/v2.1.0-extension/sim-build-cost-log.md.
#   make session-cost SESSION=~/.claude/projects/<proj>/<id>.jsonl START="text" END="commit subject"
.PHONY: session-cost
session-cost:
	@test -n "$(SESSION)" -a -n "$(START)" -a -n "$(END)" || { echo "SESSION, START and END are required"; exit 1; }
	@python3 scripts/session_cost.py "$(SESSION)" --start "$(START)" --end "$(END)"

tf-local:
	@test -n "$(ENV)" || { echo "ENV is required, e.g. make tf-local ENV=prod ACTION=plan"; exit 1; }
	@./scripts/tf.sh $(ENV) $(or $(ACTION),plan)

# --- CLI lifecycle ---

# Install the `aiplatform` CLI as a global uv tool. Idempotent: --force
# overwrites any prior install (e.g. the legacy `aitana` / `aitana-cli`
# binary). After this completes, `aiplatform --help` works from anywhere.
cli-install:
	@uv tool install --force --no-cache ./cli  # --no-cache: --force alone reuses a stale build, so new commands are missing
	@echo "Installed: $$(which aiplatform 2>/dev/null || echo '(not on PATH — check ~/.local/bin)')"

# Remove any prior install of this CLI under any historical name.
# Useful when migrating from the pre-2026-04-28 `aitana` binary.
cli-uninstall:
	@-uv tool uninstall aitana-cli 2>/dev/null
	@-uv tool uninstall aitana     2>/dev/null
	@-uv tool uninstall aiplatform 2>/dev/null
	@echo "Removed any previously installed aitana/aiplatform CLI tool."

# Clean reinstall: remove all historical names then install fresh.
cli-reinstall: cli-uninstall cli-install

# Verify the installed CLI matches the source. Catches the symptom that
# led to the 2026-04-28 rename (broken global binary pointing at a stale
# package layout).
cli-doctor:
	@if ! command -v aiplatform >/dev/null 2>&1; then \
	  echo "aiplatform not on PATH. Run: make cli-install"; exit 1; \
	fi
	@aiplatform --version || { echo "aiplatform installed but broken — run: make cli-reinstall"; exit 1; }

# --- CLI self-test ---

# Mock-backend smoke: boots a tiny SSE server on 127.0.0.1:0, runs the
# real `aiplatform skill probe` binary as a subprocess against it, and
# asserts the printed table. No GCP credentials, no network, no live
# backend. The transport-level safety net respx-mocked tests can't be.
cli-selftest-mock:
	@chmod +x scripts/cli-selftest-mock.sh
	@scripts/cli-selftest-mock.sh

# Live-backend smoke. Requires `make dev` running on :1956 + AIPLATFORM_ID_TOKEN
# + AIPLATFORM_SELFTEST_SKILL_ID (or pass the skill id as the first arg).
# Skips cleanly with exit 0 when any prereq is missing — safe for CI.
cli-selftest-live:
	@chmod +x scripts/cli-selftest-live.sh
	@scripts/cli-selftest-live.sh

# Combined self-test: mock smoke (always runs), then live smoke (skipped
# cleanly if backend or auth missing). Single command for "is the CLI
# wired up correctly" — the entry point future agents/teammates use.
cli-selftest:
	@echo "▶ mock smoke …"
	@$(MAKE) --no-print-directory cli-selftest-mock
	@echo
	@echo "▶ live smoke …"
	@$(MAKE) --no-print-directory cli-selftest-live
	@echo
	@echo "✓ aiplatform CLI self-test complete."

# Run the same dep-security audit the CI gate runs (.github/workflows/ci.yml
# security-audit job → scripts/security-check.sh). Use this before pushing
# anything that touches package.json / package-lock.json / pyproject.toml /
# uv.lock to confirm the gate will pass. See:
#   docs/design/aipla/v1.1.0-feedback/security-monitoring-pipeline.md
security-check:
	@scripts/security-check.sh

check-skills: ## Verify CLAUDE.md skill catalogue matches .claude/skills/ (CI-gated)
	@bash scripts/check-skill-catalogue.sh

check-routes-tracked: ## Verify every Next.js route is tracked by git (CI-gated)
	@bash scripts/check-app-routes-tracked.sh

check-literature-isolation: ## Verify the literature RAG corpus is unreachable from student turns (CI-gated)
	@bash scripts/check-literature-corpus-isolation.sh

# 1.1.137 §Guard: ADR-001 keeps no server-side map from a group code to a
# person. Fails if a backend model grows a student_name / names / roster /
# pupil / elev field without a DPIA-citing entry in
# scripts/student-identity-allowlist.txt. The fixture test proves it fails.
check-student-identity: ## Fail if a backend model gains a student-identity field without a DPIA allowlist entry (CI-gated)
	@python3 scripts/check-student-identity-fields.py
	@python3 -m unittest discover -s scripts/tests -p 'test_check_student_identity.py'

# 2026-10-26: one-shot model calls go through llm.generate(purpose=...), so the
# provider for each purpose is a models.yaml edit. Fails on a genai.Client or
# litellm call outside backend/llm/ (+ voice/, scripts/, tests/).
.PHONY: check-model-calls
check-model-calls: ## Fail on a direct model-provider call outside backend/llm/ (CI-gated)
	@python3 scripts/check-direct-model-calls.py
	@python3 -m unittest discover -s scripts/tests -p 'test_check_direct_model_calls.py'

# Trust-card footgun gate (P1.4). Flags any workspace element that pushes state
# to the tutor (useSimSnapshotPush) without dispatching the visible "shared with
# the AI" card (useHumanToolEvents) — the calculator+table bug. Same script the
# CI local-mode-safety job runs as a blocking check. See the
# workbench-element-builder skill + docs/design/aipla/v1.1.0-feedback/activity-elements-palette.md.
audit-trust-cards: ## Fail if a workspace element pushes to the tutor without a trust card (CI-gated)
	@bash scripts/audit-trust-cards.sh

check-auth-dispatcher: ## Fail if a student-facing route uses the Firebase-only get_current_user (CI-gated)
	@bash scripts/check-auth-dispatcher.sh

check-cloudbuild: ## Fail on $$-unescaped shell vars, or a shipping step not behind both CI gates (CI-gated)
	@python3 scripts/check-cloudbuild-substitutions.py
	@python3 scripts/check-cloudbuild-gates.py

# Laptop-bound documentation links (P4.2). Design docs cited the scoping site,
# agent memory and two other local trees through file:///Users/<someone>/...
# paths — 138 of them, each a dead link for anyone but its author. Fixed
# 2026-09-01; this stops it coming back. See CLAUDE.md "How to cite the scoping
# site from a doc in this repo".
check-local-path-links: ## Fail if a doc links to a file:///Users/ path (CI-gated)
	@bash scripts/check-local-path-links.sh

# Status-header drift (2026-09-02 sweep). A doc saying "Planned" for something
# that shipped is an invitation to rebuild it, and the header is what a newcomer
# or an agent reads first. The sweep found 14 of 94 numbered docs stale (~15%).
# ADVISORY — prints, never fails; the signal has real false positives (numbering
# collisions: 1.1.14 and 1.1.60 are each used twice).
check-doc-status: ## Advisory: design docs claiming 'not shipped' that have shipping commits
	@bash scripts/check-doc-status-drift.sh

# Brand-drift gate (1.1.74). The app shipped TWO brand primaries for months:
# --primary was the inherited Sunholo orange while /project hardcoded KU red in
# 24 red-* utilities, so the homepage CTA and /project's CTA were different
# colours under the same KU coat-of-arms. Literals are what let them drift.
check-brand-literals: ## Fail if a brand surface hardcodes a red-* utility instead of the brand token (CI-gated)
	@bash scripts/check-brand-literals.sh

eval-lesson-opening: ## Live synthetic checks for default, teacher-authored and classroom openings (needs model credentials)
	@bash scripts/eval-lesson-opening.sh

check-i18n: ## Fail if a localised (student) surface has Danish text in code instead of frontend/messages/ (CI-gated, 1.1.108)
	@bash scripts/check-i18n-literals.sh

.PHONY: tutor-docs check-tutor-docs
tutor-docs: ## Regenerate the per-tutor design docs + public /project/tutors pages from backend/frameworks/*.yaml
	@cd backend && uv run python scripts/generate_tutor_docs.py

check-tutor-docs: ## Fail if the tutor docs have drifted from the framework YAML (CI-gated)
	@cd backend && uv run python scripts/generate_tutor_docs.py --check

# BENCH-1 (2026-09-30): do the seven tutors teach differently? Scripted students x
# seven approach tutors x tutor models, each transcript judged blind against all
# seven. ARGS=--dry-run prints the plan, call count and cost with ZERO model
# calls; without --go it refuses to call anything. Reads the env's Firestore
# (skill + approach instructions) and calls Vertex as your ADC.
.PHONY: smoke-sim-verify
smoke-sim-verify: ## Authenticated end-to-end check of the private sim-verify service (ENV=dev; FILE=<index.html> ID=<id> to check any page)
	@scripts/smoke-sim-verify.sh $(or $(ENV),dev)

# UCloud AI (SDU, Denmark): checks the key, the served model names against
# models.yaml, a raw streamed completion and one ADK turn with a tool call.
# Reads UCLOUD_AI_BASE_URL / UCLOUD_AI_API_KEY from the env or backend/.env.
.PHONY: ucloud-smoke
ucloud-smoke: ## Check UCloud AI end to end from this laptop before any deploy uses it (MODEL=ucloud/<name> for one; costs a few thousand tokens)
	@cd backend && uv run python scripts/ucloud_ai_smoke.py $(if $(MODEL),--model $(MODEL))

.PHONY: sim-author-local
sim-author-local: ## Local backend for iterating on the Sim workshop: LOCAL_MODE store, real Gemini (Vertex eu), local browser check; then SIM_TOKEN=local-mode-stub-token SIM_API=http://localhost:1966 scripts/smoke-sim-author.sh (PORT=1966; 1956 is often another project)
	@cd backend && env -u GOOGLE_API_KEY -u GEMINI_API_KEY LOCAL_MODE=1 LOCAL_MODE_RESEARCHER=1 GOOGLE_GENAI_USE_VERTEXAI=True GOOGLE_CLOUD_PROJECT=aipla-dev-2026 GOOGLE_CLOUD_LOCATION=eu PLATFORM_OWNER_UID=aipla-platform uv run uvicorn fast_api_app:app --port $(or $(PORT),1966)

.PHONY: sim-import-replay
sim-import-replay: ## Replay a sim made outside AIPLA against `make sim-author-local`: import + the workshop's check turn; prints wait times and token use (COSTS money; LABEL=cache-on to tag a run)
	@cd backend && uv run python scripts/sim_import_replay.py --label $(or $(LABEL),run) $(ARGS)

.PHONY: smoke-sim-author
smoke-sim-author: ## End-to-end Sim workshop check on a deployed env: one real build as the test teacher (COSTS ~EUR 0.5)
	@scripts/smoke-sim-author.sh $(URL)

.PHONY: bench-sims
bench-sims: ## Sim authoring benchmark (ARGS=--dry-run | ARGS=--go …; ENV=dev by default)
	@cd backend && GOOGLE_CLOUD_PROJECT=aipla-$(or $(ENV),dev)-2026 uv run python ../scripts/bench-sims.py $(ARGS)

.PHONY: bench-tutors
bench-tutors: ## Tutor discrimination benchmark (ARGS=--dry-run | ARGS=--go; ENV=dev by default)
	@# PLATFORM_OWNER_UID: the deployed services set aipla-platform; a laptop falls back to the
	@# template's aitana-platform and finds no platform skills (first --go run, 2026-09-30).
	@cd backend && GOOGLE_CLOUD_PROJECT=aipla-$(ENV)-2026 PLATFORM_OWNER_UID=aipla-platform uv run python ../scripts/bench-tutor-discrimination.py $(ARGS)

# 1.1.140 M3: the same judge on REAL classroom sessions (chat_turns, teaching_source=tutor,
# previews excluded). Reads PROD by default (read-only; pass --env in ARGS to change).
# ARGS="--dry-run --since 2026-09-26 --until 2026-09-30" runs the selection query only.
.PHONY: bench-tutor-sessions
bench-tutor-sessions: ## Tutor discrimination on real sessions (ARGS="--dry-run --since YYYY-MM-DD" | add --go)
	@cd backend && uv run python ../scripts/bench-tutor-discrimination.py --from-sessions $(ARGS)

# 1.1.141 M0 — which real sessions ran on an activity whose teaching goal
# carries pedagogy (tone / hints / character / answer-giving)? Read-only BigQuery
# selection + Firestore goal reads. --dry-run makes ZERO model calls; --go runs
# the M2 lint (costs money; M's go-ahead) and writes a per-session label file.
.PHONY: goal-lint-sessions
goal-lint-sessions: ## 1.1.141 M0 goal-pedagogy labels for real sessions (ARGS="--dry-run --since YYYY-MM-DD" | add --go)
	@cd backend && uv run python ../scripts/goal-lint-sessions.py $(ARGS)

# Home-screen icon gate (2026-08-14). The PWA shipped in v0.1.18 with icons cut
# from the ROUNDED aipla-mark.svg, so their corners were transparent. iOS rounds
# apple-touch-icon itself and, given transparency, shows a blank tile — reported
# from a real iPhone the morning after. Nothing in lint/typecheck/tests can see
# inside a PNG, so this reads the corner pixels.
# The sim authoring prompt (2026-09-14). The prompt physics staff paste into an
# AI chat lives in .claude/skills/mcp-app-artefact/resources/authoring-prompt.md,
# which nothing public serves — so R2 said "ask M or AD to send it to you".
# Two public copies (/project/build-a-simulation and /sim-authoring-prompt.txt)
# are generated from it; edit the source, regenerate, commit all three.
.PHONY: sim-screenshots
sim-screenshots: ## Screenshot the built-in sims for thumbnails + the activity co-pilot (ID=<id> for one)
	@scripts/sim-screenshots.sh $(ID)

sim-prompt: ## Regenerate the public sim authoring prompt page + txt from the skill source
	@scripts/sync-sim-authoring-prompt.sh

check-sim-prompt: ## Fail if the public sim authoring prompt has drifted from the skill source (CI-gated)
	@scripts/sync-sim-authoring-prompt.sh --check

check-pwa-icons: ## Fail if a home-screen icon has transparent corners (CI-gated)
	@node scripts/check-pwa-icons.mjs

pwa-icons: ## Regenerate the PWA icon PNGs from the single SVG source
	@bash scripts/generate-pwa-icons.sh

# Guide content gate. 1.1.74 asserted a nav band in the published Quarto HTML,
# because a guide was otherwise a one-way trip out of the product; 1.1.116 made
# the guides app pages, so what is left to check is the content itself.
check-guides: ## Fail if a how-to guide has bad front matter, a stranded translation or a missing screenshot (CI-gated)
	@cd frontend && node scripts/check-guides-content.mjs

# Upstream porting (2026-09-08). This fork ran four months with no route back to
# the template, so every guard it wrote because a bug shipped once exists only
# here — and the next engagement forks from a template that has none of them.
# Upstream is platform-source, NOT ai-protocol-platform: the public template is
# regenerated by force-push, so a PR against it dies at the next refresh.
# See .template-fork-target and docs/upstream-feedback.md.
# 1.1.101. The SSE filter redacts unless a tool is declared renderable, so any
# tool the client parses BY NAME must be allow-listed or its card silently stops
# rendering for students. mark_checklist_item was missed and caught by hand on
# the way to prod; this is the mechanical version.
check-stream-allowlist: ## Fail if the client renders a tool result the SSE filter redacts (CI-gated)
	@bash scripts/check-stream-render-allowlist.sh

# 1.1.135 / TUTOR-2 M6. CLAUDE.md's "a whole stack ships with the control
# unmounted" row was marked MANUAL, and manual produced four instances plus a
# hand audit that got this exact question wrong in both directions. An exported
# API-client function with no caller is an endpoint the user cannot reach.
check-client-api: ## Fail if an exported API-client function has no call site (CI-gated)
	@bash scripts/check-client-api-mounted.sh

# TUTOR-2 M4. The avatar set a teacher chooses from — generated from the
# directory so "we will upload more so there is more choice" does not mean a
# code change each time. Writes BOTH sides (the picker's TS manifest and the
# backend's allow-list JSON) from one source: the directory listing.
# 2026-09-30. The laptop runs Node 26, CI runs Node 22, and Node >= 25 ships a
# global localStorage that SHADOWS jsdom's — so storage never persists between
# tests locally and does on CI. Five dev builds died on that before anyone
# reproduced it, and the first "fix" blamed a fetch race. CLAUDE.md carries the
# row; this is the command, because a remembered incantation is not a check.
test-frontend-ci-node: ## Run the frontend suite on CI's Node (catches localStorage leaks that pass on Node 26)
	@NODE_BIN=$$(ls -d /opt/homebrew/opt/node@20/bin /opt/homebrew/opt/node@22/bin 2>/dev/null | head -1); \
	if [ -z "$$NODE_BIN" ]; then \
	  echo "SKIP: no node@20 or node@22 found (brew install node@20). CI runs Node 22; your default is $$(node --version)."; \
	  exit 0; \
	fi; \
	echo "Running the frontend suite on $$($$NODE_BIN/node --version) — CI parity for storage behaviour."; \
	cd frontend && CI=true PATH="$$NODE_BIN:$$PATH" npx vitest run

avatars: ## Regenerate the avatar manifest after adding an image
	@node scripts/generate-avatar-manifest.mjs

check-avatars: ## Fail if the avatar manifest and frontend/public/personas disagree (CI-gated)
	@node scripts/generate-avatar-manifest.mjs --check

check-upstream-routing: ## Advisory: which changed paths belong upstream, not here (RANGE=... or --all)
	@bash scripts/check-upstream-routing.sh $(RANGE)

upstream-reconcile: ## Full divergence report against the template (every shared path)
	@bash scripts/check-upstream-routing.sh --all

port-up: ## Copy platform improvements up to the template (dry run; GO=1 to push + open a PR)
	@bash scripts/port-up.sh "$(RANGE)" $(if $(GO),GO=1,)

# Inline the canonical MCP App guest bridge into every artefact index.html from
# the single source of truth (infrastructure/mcp-sandbox/bridge/aipla-mcp-bridge.js).
# Run after editing the bridge. `sim-build-check` is the CI drift guard.
# See docs/design/aipla/v1.1.0-feedback/shared-mcp-app-bridge.md.
sim-build:
	@node scripts/build-artefact-bridge.mjs

# Is a sim REALLY in the library on a deployed env? Sandbox HTML + /vendor libs
# + the teacher catalogue SimPicker reads, signed in as the test teacher.
#   make smoke-sim ENV=test ID=sol-jord-maane
smoke-sim:
	@scripts/smoke-sim-catalogue.sh $(ENV) $(ID)

# Does the teacher's student view (2026-11-09) reach a student on a deployed
# env? Test teacher creates an activity per view, a joined group reads it back
# from /active. No model call; deletes what it creates.
#   make smoke-student-view ENV=dev
.PHONY: smoke-student-view
smoke-student-view:
	@scripts/smoke-student-view.sh $(or $(ENV),dev)

# group-talk-to-tutor (2026-11-30): a spoken segment goes through the real
# recording upload + STT, and an Accountable Talk tutor must build on it.
# One STT call + one tutor turn; macOS only (`say`).
smoke-group-talk:
	@scripts/smoke-group-talk.sh $(or $(ENV),dev)

# Does what a student TYPED into a sim survive closing and reopening it, on a
# deployed env, in a real (headless) Chromium? 1.1.160 M1 — the 23 Nov 2026 bug.
# Test teacher makes a throwaway activity with the sim, a joined group types,
# closes, reopens, reads back; the activity is deleted. One tutor greeting per run.
#   make smoke-sim-reopen ENV=prod
#   make smoke-sim-reopen ENV=dev SIM=<built-in id> FIELD='<css selector>'
.PHONY: smoke-sim-reopen
smoke-sim-reopen:
	@SIM="$(SIM)" FIELD="$(FIELD)" scripts/smoke-sim-reopen.sh $(or $(ENV),dev)

sim-build-check:
	@node scripts/build-artefact-bridge.mjs --check
	@node scripts/build-anatomy-kit-vendor.mjs --check
	@node scripts/check-artefact-broadcast.mjs

help:
	@echo "make dev                — start backend (1956) + frontend (3456) — cloud mode (real GCP/Vertex)"
	@echo "make dev-local          — start backend + frontend + MCP sandbox in LOCAL_MODE (pre-seeded group code: local-demo). Auto-clears .next on launch."
	@echo "make dev-recompile      — soft frontend restart (clears .next, leaves backend/sandbox/browser alive). For mid-session HMR wedges."
	@echo "make dev-status         — probe local dev stack — exit 0 if all healthy"
	@echo "make dev-stop           — kill anything on the dev ports (1956 / 3456 / 3457)"
	@echo "make logs               — stream LOCAL backend logs (OTEL noise filtered out)"
	@echo "make cloud-logs         — tail Cloud Run logs from deployed AIPLA frontend"
	@echo "make cloud-errors       — last 50 errors across deployed services"
	@echo "make cloud-build        — recent Cloud Build runs + last build log tail"
	@echo "  scripts/cloud-logs.sh tail backend|sandbox|all — per-target tail"
	@echo "  scripts/cloud-logs.sh session <id>             — filter by group/session id"
	@echo "  scripts/cloud-logs.sh trace <id>               — open Cloud Trace UI"
	@echo "  scripts/cloud-logs.sh save errors|all          — dump to .dev-logs/"
	@echo "make proxy-check        — smoke-test the proxy bridge (CI helper)"
	@echo "make verify-chat-logs            — e2e smoke: join a group, drive a turn, confirm it reached BigQuery (GROUP=… ENV=…)"
	@echo "make smoke-session-persistence   — 1.F smoke: join→bootstrap→rejoin→restore→reset (requires make dev)"
	@echo "make smoke-chat-resume           — DEMO GATE: join→real turn→read history→reload-read (deployed dev; GROUP=…)"
	@echo "make smoke-teacher-cli           — 1.G-Ph3 smoke: class new/list/get/lessons/groups/delete (requires make dev)"
	@echo
	@echo "make cli-install        — install the aiplatform CLI as a global uv tool"
	@echo "make cli-reinstall      — clean reinstall (uninstalls historical aitana names first)"
	@echo "make cli-doctor         — verify the installed aiplatform CLI is wired correctly"
	@echo "make cli-selftest       — run mock + live smokes (live skips cleanly if no backend)"
	@echo "make cli-selftest-mock  — offline end-to-end (real binary, mock SSE backend)"
	@echo "make cli-selftest-live  — diagnostic against running \`make dev\` backend"
	@echo
	@echo "make security-check     — run the CI dep-security gate locally (frontend + sandbox + backend audits)"
	@echo "make audit-trust-cards  — trust-card footgun gate: fail if a workspace element pushes to the tutor without a card (CI-gated)"
	@echo "make seed-job           — P1.3: seed SKILL.md->Firestore via the aipla-seed-skills Cloud Run job (ENV=dev; same path Cloud Build runs post-deploy)"
	@echo "make check-skills       — verify CLAUDE.md skill catalogue matches .claude/skills/ (CI-gated)"
	@echo "make check-brand-literals — brand-drift gate: fail if a brand surface hardcodes red-* instead of the KU-red token (CI-gated)"
	@echo "make check-i18n — localisation gate: fail if a student surface has Danish text in code instead of frontend/messages/ (CI-gated)"
	@echo "make check-local-path-links — fail if a doc links to a file:///Users/ path that resolves on one machine only (CI-gated)"
	@echo "make check-doc-status — advisory: design docs whose Status header disagrees with the commit history"
	@echo "make check-guides       — fail if a how-to guide has bad front matter, a stranded translation or a missing screenshot (CI-gated)"
	@echo "make check-stream-allowlist — fail if the client renders a tool result the SSE filter redacts (CI-gated)"
	@echo "make check-client-api        — fail if an exported API-client function has no call site (CI-gated)"
	@echo "make avatars                 — regenerate the avatar manifest after adding an image"
	@echo "make test-frontend-ci-node   — run the frontend suite on CI's Node (localStorage leaks pass on Node 26)"
	@echo
	@echo "make check-upstream-routing — advisory: which changed paths are platform code and belong upstream (RANGE=...)"
	@echo "make upstream-reconcile — full divergence report against the template (every shared path)"
	@echo "make port-up            — copy platform improvements up to platform-source (dry run; GO=1 to push + PR)"
	@echo
	@echo "make sim-build          — inline the canonical MCP App guest bridge into every artefact (edit bridge/aipla-mcp-bridge.js, then run this)"
	@echo "make sim-build-check    — CI drift guard: fail if any artefact's inlined bridge != the canonical source"
	@echo "make guides             — render user guides (docs/guides/*.qmd) to PDF in docs/guides/_output/"
	@echo "make guide-screens      — capture real teacher-guide screenshots via Playwright (logs into deployed dev as the test teacher)"
	@echo "make seed-guide-corpus  — ingest the guide PDFs into the shared corpus + onboarding tutors (ENV=dev|test|prod, idempotent, dry run unless GO=1)"
	@echo "make guide-staleness    — flag guides whose documented UI changed after the guide (heuristic staleness check)"
