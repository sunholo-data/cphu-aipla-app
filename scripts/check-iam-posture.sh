#!/usr/bin/env bash
# check-iam-posture.sh — assert an env's IAM posture is what the repo claims.
#
# WHY THIS EXISTS (2026-08-03): `google_project_default_service_accounts` was
# applied with action=DISABLE, reported success, recorded `service_accounts = {}`
# — and did nothing. The compute default SA kept roles/editor. From then on
# `terraform plan` said "No changes" forever: the state asserted a hardening the
# project did not have, and nothing would ever have contradicted it.
#
# That is the same shape as the sign-in outage check-auth-config.sh was written
# for: a setting that looks configured, isn't, and is invisible because every
# green signal is measuring the wrong thing. The fix in both cases is the same —
# compare what is DEPLOYED against what the posture requires, rather than
# trusting the layer that claims to own it.
#
# Usage:
#   ./scripts/check-iam-posture.sh            # test + prod
#   ./scripts/check-iam-posture.sh prod
#
# Requires gcloud auth. Read-only.
set -uo pipefail

ENVS=("$@")
[ $# -eq 0 ] && ENVS=(test prod)

fail=0

for ENV in "${ENVS[@]}"; do
  case "${ENV}" in
    test) PROJECT="aipla-test-2026" ;;
    prod) PROJECT="aipla-prod-2026" ;;
    dev)
      echo "== ${ENV}: skipped (dev keeps the permissive local-dev posture by design)"
      continue
      ;;
    *) echo "Unknown env: ${ENV} (use test|prod)" >&2; exit 2 ;;
  esac

  echo "== IAM posture: ${ENV} (${PROJECT}) =="

  NUM="$(gcloud projects describe "${PROJECT}" --format='value(projectNumber)' 2>/dev/null)"
  if [ -z "${NUM}" ]; then
    echo "  ERROR: cannot read project ${PROJECT} (auth?)" >&2
    fail=1
    continue
  fi
  COMPUTE_SA="${NUM}-compute@developer.gserviceaccount.com"

  # 1. Nobody holds roles/editor. Terraform reasserts this via the authoritative
  #    empty binding (iam.tf google_project_iam_binding.no_editor).
  EDITORS="$(gcloud projects get-iam-policy "${PROJECT}" \
    --flatten='bindings[].members' --filter='bindings.role=roles/editor' \
    --format='value(bindings.members)' 2>/dev/null)"
  if [ -n "${EDITORS}" ]; then
    echo "  FAIL roles/editor is held by:"
    echo "${EDITORS}" | sed 's/^/         /'
    fail=1
  else
    echo "  ok   roles/editor held by nobody"
  fi

  # 2. The compute default SA is disabled. Terraform cannot express this (it
  #    only creates <project>.iam.gserviceaccount.com accounts), so this check
  #    IS the control, not a duplicate of one.
  DISABLED="$(gcloud iam service-accounts describe "${COMPUTE_SA}" \
    --project="${PROJECT}" --format='value(disabled)' 2>/dev/null)"
  if [ "${DISABLED}" = "True" ]; then
    echo "  ok   ${COMPUTE_SA} disabled"
  elif [ -z "${DISABLED}" ] && ! gcloud iam service-accounts describe "${COMPUTE_SA}" \
      --project="${PROJECT}" >/dev/null 2>&1; then
    echo "  ok   ${COMPUTE_SA} does not exist (deleted)"
  else
    echo "  FAIL ${COMPUTE_SA} is ENABLED — disable it:"
    echo "         gcloud iam service-accounts disable ${COMPUTE_SA} --project=${PROJECT}"
    fail=1
  fi

  # 3. Break-glass exists. The projects have NO parent organisation, so
  #    project-level owner is the only escape hatch: degrading the everyday
  #    account without a second owner is unrecoverable. Checked BEFORE (4)
  #    because (4) is only safe if this passes.
  OWNERS="$(gcloud projects get-iam-policy "${PROJECT}" \
    --flatten='bindings[].members' --filter='bindings.role=roles/owner' \
    --format='value(bindings.members)' 2>/dev/null)"
  BREAKGLASS="$(echo "${OWNERS}" | grep -c 'mark.edmondson@ind.ku.dk' || true)"
  if [ "${BREAKGLASS}" -ge 1 ]; then
    echo "  ok   break-glass owner present (mark.edmondson@ind.ku.dk)"
  else
    echo "  FAIL no break-glass owner — do NOT degrade any account until one exists"
    fail=1
  fi

  # 4/5. The everyday account: not an owner, but still able to DRIVE the
  #      pipelines it can no longer bypass.
  #
  # WHETHER THIS IS ENFORCED DEPENDS ON WHETHER IT HAS BEEN ADOPTED. `project_owners`
  # is deliberately held back until someone has authenticated as the break-glass
  # account (see the tfvars), so on an un-adopted env "m@sunholo.com is an owner"
  # is the intended state, not drift. Failing on it would red every `make
  # tf-apply` build for a condition nobody is allowed to fix yet — and a check
  # that cries wolf is a check people learn to skip.
  #
  # Adoption is detected from the ground truth: operator_baseline grants an
  # EXPLICIT roles/viewer, which an owner would never otherwise hold. Its
  # presence means the degrade was applied, so from then on both halves are hard
  # requirements.
  OPERATOR_ROLES="$(gcloud projects get-iam-policy "${PROJECT}" \
    --flatten='bindings[].members' --filter='bindings.members:m@sunholo.com' \
    --format='value(bindings.role)' 2>/dev/null)"

  if echo "${OPERATOR_ROLES}" | grep -q 'roles/viewer'; then
    if echo "${OWNERS}" | grep -q 'm@sunholo.com'; then
      echo "  FAIL m@sunholo.com holds roles/owner despite the baseline being applied"
      fail=1
    else
      echo "  ok   m@sunholo.com is not an owner"
    fi
    # Degrading to PURE viewer removes cloudbuild.builds.create, which is what
    # `gcloud builds triggers run` needs — it would take away make tf-apply and
    # make promote along with the danger. Checked so nobody later "tidies up"
    # the baseline grants and silently severs the CI path.
    if echo "${OPERATOR_ROLES}" | grep -q 'roles/cloudbuild.builds.editor'; then
      echo "  ok   m@sunholo.com can still run build triggers"
    else
      echo "  FAIL m@sunholo.com lacks roles/cloudbuild.builds.editor — make tf-apply / make promote will 403"
      fail=1
    fi
  else
    echo "  INFO ownership degrade not yet adopted — project_owners held back in tfvars"
    echo "         pending: authenticate as mark.edmondson@ind.ku.dk to prove break-glass"
  fi

  # 6. The runtime SA can actually READ chat sessions — asked of the API AS that
  #    SA, not inferred from its role list.
  #
  #    2026-12-05: Google moved sessions.list/get/create + sessionEvents.* out of
  #    roles/aiplatform.user and began enforcing that on prod. The role list was
  #    unchanged, so every role-presence check stayed green while every tutor
  #    chat 403'd for two days. Test and dev, with the identical binding, still
  #    answered 200 — the enforcement rolled out per project. Only a real call
  #    witnesses it.
  #
  #    6a (anywhere, incl. CI): the binding exists. Cheap; catches an env cut or
  #    a "tidy-up" that drops it. Not sufficient on its own — see above.
  #    6b (where the caller may impersonate the runtime SA — an operator laptop):
  #    the real call. In Cloud Build the caller is aipla-terraform@, which cannot
  #    and should not act as the runtime SA, so 6b reports SKIP there — named,
  #    never "ok". A 403 fails; any other answer fails as CANNOT CHECK.
  RUNTIME_SA="aipla-v6@${PROJECT}.iam.gserviceaccount.com"
  RUNTIME_ROLES="$(gcloud projects get-iam-policy "${PROJECT}" \
    --flatten='bindings[].members' --filter="bindings.members:serviceAccount:${RUNTIME_SA}" \
    --format='value(bindings.role)' 2>/dev/null)"
  if [ -z "${RUNTIME_ROLES}" ]; then
    echo "  FAIL CANNOT CHECK ${RUNTIME_SA}'s roles (policy unreadable, or it holds none)"
    fail=1
  elif echo "${RUNTIME_ROLES}" | grep -qx 'roles/aiplatform.sessionUser'; then
    echo "  ok   runtime SA holds roles/aiplatform.sessionUser"
  else
    echo "  FAIL runtime SA lacks roles/aiplatform.sessionUser — every tutor chat will 403. Fix:"
    echo "         gcloud projects add-iam-policy-binding ${PROJECT} --member=serviceAccount:${RUNTIME_SA} --role=roles/aiplatform.sessionUser --condition=None"
    fail=1
  fi

  ENGINE="$(gcloud secrets versions access latest --secret=AGENT_ENGINE_ID \
    --project="${PROJECT}" 2>/dev/null | grep -oE '[0-9]+$')"
  SA_TOKEN="$(gcloud auth print-access-token \
    --impersonate-service-account="${RUNTIME_SA}" 2>/dev/null)"
  if [ -z "${SA_TOKEN}" ]; then
    echo "  SKIP live sessions.list as the runtime SA — this caller cannot impersonate it"
    echo "         (expected in Cloud Build; run 'make check-iam-posture' from an operator laptop)"
  elif [ -z "${ENGINE}" ]; then
    echo "  FAIL CANNOT CHECK session access — AGENT_ENGINE_ID secret unreadable"
    fail=1
  else
    CODE="$(curl -s -o /dev/null -w '%{http_code}' --max-time 20 \
      -H "Authorization: Bearer ${SA_TOKEN}" \
      "https://europe-west1-aiplatform.googleapis.com/v1beta1/projects/${PROJECT}/locations/europe-west1/reasoningEngines/${ENGINE}/sessions?pageSize=1")"
    case "${CODE}" in
      200) echo "  ok   runtime SA can list Agent Engine sessions (live call)" ;;
      403)
        echo "  FAIL runtime SA gets 403 on sessions.list — every tutor chat is failing. Fix:"
        echo "         gcloud projects add-iam-policy-binding ${PROJECT} --member=serviceAccount:${RUNTIME_SA} --role=roles/aiplatform.sessionUser --condition=None"
        fail=1
        ;;
      *)
        echo "  FAIL CANNOT CHECK session access — sessions.list answered HTTP ${CODE}"
        fail=1
        ;;
    esac
  fi
done

echo
if [ "${fail}" -ne 0 ]; then
  echo "IAM posture: FAIL"
  exit 1
fi
echo "IAM posture: OK"
