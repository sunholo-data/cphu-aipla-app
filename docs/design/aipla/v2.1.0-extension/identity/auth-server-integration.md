# AIPLA ↔ `auth-server` Integration Design (ID-5 / ID-6)

**Status:** **IMPLEMENTED on `dev` (`83d117ec`) & RELEASED to `test` (`v0.1.121`, `aipla-test.auth.sunholo.com`); NOT yet on `prod` (`v0.1.120`)** (updated 2026-12-10). Coexistence mode (BFF routes, userinfo fallback, role parity, Scaleway TEM mail hooks, teacher migration script, OIDC JWT acceptance on staff routes, full logout) is live on dev + test; OIDC-only cutover flag and promote wiring are on `dev`. Institutional federation (Entra, WAYF, Unilogin) and prod cutover remain open.
**Scope:** Connect `cphu-aipla-app` (Next.js BFF + FastAPI backend) to the standalone Sunholo OIDC service (`sunholo-data/auth-server`) in coexistence with Firebase Auth, starting on dev and preparing for test/prod and institutional federation (Entra, WAYF, Unilogin).
**Related:**
- [protocol-first-identity.md](protocol-first-identity.md) — umbrella identity architecture (ID-5 BFF, ID-6 Firebase coexistence, ID-8 auth runtime)
- [identity-provider-decision.md](identity-provider-decision.md) — Better Auth decision and movability rules P1–P6
- `sunholo-data/auth-server/docs/onboarding.md` — reusable `@sunholo/auth-server/client` contract

---

## 1. What Is Already Provisioned (`sunholo-auth-dev`)

The `aipla` dev realm is live and verified on `sunholo-auth-dev` (`europe-north1`):

| Setting | Value |
|---|---|
| **Issuer / hosted sign-in** | `https://aipla.auth-dev.sunholo.com` |
| **Client ID** | `aipla-web` |
| **Admin scopes** | `invites:write`, `users:read`, `users:deactivate` |
| **Callback URI** | `https://aipla-v01-frontend-wgwhd7mspa-lz.a.run.app/api/oidc/callback` |
| **Back-channel logout URI** | `https://aipla-v01-frontend-wgwhd7mspa-lz.a.run.app/api/oidc/logout` |
| **Signed mail hook** | `https://aipla-v01-frontend-wgwhd7mspa-lz.a.run.app/api/oidc/mail` |
| **Signed invite hook** | `https://aipla-v01-frontend-wgwhd7mspa-lz.a.run.app/api/oidc/invite` |
| **Cross-project secrets** | `projects/sunholo-auth-dev/secrets/aipla-client` and `aipla-hook` (accessible by `aipla-v6@aipla-dev-2026.iam.gserviceaccount.com`) |
| **Seeded dev smoke user** | `teacher@example.test` (`aipla-dev-smoke`, password in `sunholo-auth-dev` secret `aipla-login`) |

---

## 2. Coexistence Model (No Forced User Migration)

1. **Student anonymous group codes stay unchanged.** `backend/auth/group_id_auth.py` and `frontend/src/contexts/AnonymousGroupAuthProvider.tsx` do not use `auth-server`.
2. **Firebase Auth and `auth-server` OIDC run side-by-side (ID-6).**
   - Existing Firebase teachers on dev/test continue signing in via Firebase while OIDC is enabled behind `AUTH_ISSUER` / `NEXT_PUBLIC_OIDC_ENABLED`.
   - No Firebase password hashes are migrated. Teachers move over either via invite on `aipla.auth-dev.sunholo.com` or via institutional SSO (Entra / WAYF / Unilogin).
3. **Actor mapping uses `(iss, sub)`, never email.**
   - Store a Firestore mapping collection `identity_links/{sha256(iss + "\0" + sub)}` → `{ actorUid, iss, sub, provider, linkedAt }`.
   - Existing teacher roles (`programmeAdmin`, `researcher`, `admin`, class ownership, spend tier) stay in Firestore keyed by `actorUid`. Linking an OIDC `(iss, sub)` to an existing teacher's `actorUid` preserves all their classes and roles without touching Firebase Auth.

---

## 3. Next.js BFF Routes (`frontend/src/app/api/oidc/`)

Use `@sunholo/auth-server/client` (`createRealmClient`, `verifyAndParseHook`) so PKCE, JWKS verification, back-channel logout validation, and HMAC webhook verification stay consistent across Sunholo products.

| Route | Method | Responsibility |
|---|---|---|
| `/api/oidc/login` | `GET` | Calls `auth.createAuthorizationRequest({ uiLocales: "da" })`, seals `{ codeVerifier, state, nonce }` in a 10-min encrypted `HttpOnly` cookie (`__Host-oidc-flow`), redirects (`303`) to `auth-server`. |
| `/api/oidc/callback` | `GET` | Verifies flow cookie + `state`, calls `auth.exchangeCode(...)`, resolves/creates `identity_links` for `(iss, sub)`, stores server-side session in Firestore `oidc_sessions/{sid}` (`sub`, `iss`, `actorUid`, `refreshToken`, `refreshedAt`), sets `__Host-aipla-oidc` cookie, redirects to `/teacher`. |
| `/api/oidc/session` | `GET` / `DELETE` | `GET`: returns current OIDC actor profile (refreshing via `auth.refreshTokens()` if `refreshedAt` > 5 min old; deletes session and returns `401` if refresh is refused). `DELETE`: deletes local `oidc_sessions/{sid}` and optionally returns `auth.buildEndSessionUrl(...)` for "sign out everywhere". |
| `/api/oidc/logout` | `POST` | Reads `logout_token` form field, verifies via `auth.verifyBackchannelLogout(token)` (`typ: "logout+jwt"` + JWKS), deletes matching `oidc_sessions` by `sid` (or `sub`) idempotently, returns `204`. |
| `/api/oidc/mail` | `POST` | Verifies HMAC-SHA256 signature + 5-min window via `verifyAndParseHook` backed by atomic Firestore create on `oidc_hook_replays/{sig}`. In **dev**, writes the payload to `oidc_dev_mail_outbox` (admin-readable); in **test/prod**, sends via transactional email (§5). |
| `/api/oidc/invite` | `POST` | Verifies signed `InviteAccepted` payload (`verifyAndParseHook`), idempotently creates/links `identity_links` + teacher role/access tier keyed by `inviteId`, returns `200` (or `422 { "code": "..." }` to reject). |

### Frontend & Backend Auth Wiring
- **`frontend/src/contexts/AuthContext.tsx`**: On load, check `/api/oidc/session` (when `NEXT_PUBLIC_OIDC_ENABLED=true`) before/alongside Firebase Auth; expose a unified `user` shape and a **"Log ind med AIPLA / KU"** button on the teacher sign-in screen that navigates to `/api/oidc/login`.
- **`frontend/src/lib/backendProxy.ts`**: When forwarding authenticated requests to the FastAPI sidecar (`127.0.0.1:1956`), if an `__Host-aipla-oidc` cookie is present, attach the realm's short-lived access token (refreshing if > 5 min old) as `Authorization: Bearer <token>`.
- **`backend/auth/firebase_auth.py` (or `backend/auth/oidc_auth.py`)**: If `OIDC_ISSUER` is configured and the bearer token's `iss` matches `OIDC_ISSUER`, verify its signature against `${OIDC_ISSUER}/api/auth/jwks` (cached), resolve `(iss, sub)` via `identity_links`, and return the same `AuthenticatedUser` object that `firebase_auth.py` returns today. Keep Firebase verification for Firebase tokens so coexistence is seamless.

---

## 4. Environment & Secret Configuration

### Dev (`aipla-dev-2026` — `cloudbuild.yaml`, no Terraform)
Add to the `gcloud run deploy aipla-v01-frontend` step in `cloudbuild.yaml`:
- **Env vars:**
  - `AUTH_ISSUER=https://aipla.auth-dev.sunholo.com`
  - `AUTH_CLIENT_ID=aipla-web`
  - `NEXT_PUBLIC_OIDC_ENABLED=true`
  - `OIDC_ISSUER=https://aipla.auth-dev.sunholo.com` (backend sidecar)
- **Secrets** (already IAM-granted to `aipla-v6@aipla-dev-2026.iam.gserviceaccount.com`):
  - `AUTH_CLIENT_SECRET=projects/sunholo-auth-dev/secrets/aipla-client:latest`
  - `AUTH_HOOK_SECRET=projects/sunholo-auth-dev/secrets/aipla-hook:latest`

### Test & Prod (`aipla-test-2026`, `aipla-prod-2026` — Terraform in `infrastructure/env/`)
- **Dev** uses `auth-dev.sunholo.com` (`sunholo-auth-dev`), whereas **test and prod** both use **`auth.sunholo.com`** (`sunholo-auth-prod`) with dedicated realms (`aipla-test.auth.sunholo.com` with `https://aipla-test.ku.dk` callbacks, and `aipla.auth.sunholo.com` with `https://aipla.ku.dk` callbacks).
- Lock the final prod issuer hostname (`aipla.auth.sunholo.com` vs. `auth.aipla.ku.dk`) **before** registering WAYF, KU Entra, or STIL Unilogin (movability rule P1).
- Use `scripts/oidc-migrate-teacher.py --env <dev|test|prod> invite <email> --name "<Name>"` to invite existing Firebase teachers while automatically preserving their `actorUid`, classes, `isResearcher`, `isProgrammeAdmin`, and `teacher_access` tier via `identity_links`.

---

## 5. Email Domain for Login & Admin Invites

`auth-server` holds no mail keys or templates — it delivers signed JSON payloads to `/api/oidc/mail` and each product sends the email.

- **Current status of `mail.sunholo.com`:** **Not yet configured for transactional email.** DNS currently still has GoDaddy's default `pop.secureserver.net` placeholder with no SPF, DKIM, or DMARC records.
- **Dev (unblocked immediately):** `/api/oidc/mail` stores delivered links in Firestore `oidc_dev_mail_outbox` (matching NDTTL dev's pattern) so magic-link, password reset, and invite flows can be tested end-to-end before DNS is set up.
- **Before test/prod launch:**
  1. Decide sending domain: **`mail.sunholo.com`** (Sunholo-managed via Scaleway TEM, decided in `auth-server` D2) or a **KU-owned sender domain** if UCPH prefers.
  2. Register the domain in Scaleway Transactional Email (TEM), remove the GoDaddy `mail.sunholo.com` placeholder record, and publish the Scaleway SPF (`TXT`), DKIM (`TXT`), and DMARC (`TXT`) records.
  3. Create a scoped Scaleway TEM API key, store it in Secret Manager (`MAIL_API_KEY`), and wire it into `/api/oidc/mail`.

---

## 6. Phased Rollout Plan

1. **Phase 1 — Dev local accounts & invites (`aipla-dev-2026`):**
   - Implement `/api/oidc/*` BFF routes, Firestore `oidc_sessions` + `oidc_hook_replays` + `oidc_dev_mail_outbox`, and backend OIDC JWT verification alongside Firebase.
   - Smoke test: sign in with `teacher@example.test` (`aipla-login`), refresh after 5 min, deactivate via `auth.admin.deactivateUser`, confirm back-channel logout ends the AIPLA session immediately.
2. **Phase 2 — Institutional SSO (`@better-auth/sso` already built in `auth-server`):**
   - Register `https://<realm-host>/api/auth/sso/callback/<providerId>` with KU Entra, WAYF, and STIL Unilogin test broker (`et-broker.unilogin.dk`).
   - Add `upstreamProviders` to the `aipla` realm in `auth-server` and decide whether `resolveUser` enforces invite-binding / institution allowlist (especially for Unilogin, which sends no email).
3. **Phase 3 — Test & Prod (`aipla-test.ku.dk`, `aipla.ku.dk`):**
   - Complete `mail.sunholo.com` (or KU) email domain verification.
   - Stand up `sunholo-auth-prod`, complete DPA, link existing pilot teachers via `identity_links`, and retire Firebase teacher login once all teachers are on institutional SSO.
