# Student Individual Logins, Internal Organisations & Datastamping (Phase 4)

**Status:** **PROPOSED (2026-12-11) — M0 and M1 buildable now; M2–M3 follow `sunholo-auth` student role wiring; M4 gated on D1–D3 (institutional SSO / DPA).** — **1.1.185**.
**Priority:** **P2 (architectural foundation)** — sequenced after Phase 1–2 (shipped) and alongside Phase 3 (`aipla-ux`).
**Estimated:** ~9–12 days across M0–M3 (2–3 days per milestone); M4 cutover depends on school pilot timing.
**Scope:**
- Backend: `backend/db/models/data_stamp.py` (new), `backend/db/models/organisation.py` (new), `backend/db/models/study_group.py` (new), `backend/db/models/class_.py`, `backend/db/models/activity.py`, `backend/db/activities.py`, `backend/db/classes.py`, `backend/auth/` (`oidc_auth.py`, `group_id_auth.py`), `backend/protocols/` (`classes_routes.py`, `org_routes.py`, `sessions_route.py`), `backend/observability/chat_log.py`.
- Frontend: student sign-in / join flow (`frontend/src/app/(site)/group/`, `frontend/src/contexts/AuthContext.tsx`), teacher class settings (`authMode`, internal lab groups).
- Infra/Analytics: BigQuery log views (`chat_logs.aipla_chat_turn`, `aipla_voice_cost`, `aipla_workbench_event`) additive columns only.
**Source:** [notes-2026-12-10-roadmap.md](../../../../notes-2026-12-10-roadmap.md) (§4, 2026-12-10 meeting notes: *"students moving to individual logins now we have auth; groupIds move to internal organisations; make a new data model; datastamping"*).
**Related:**
- [protocol-first-identity.md](protocol-first-identity.md) (`1.1.159` — umbrella OIDC identity architecture)
- [auth-server-integration.md](auth-server-integration.md) (`ID-5 / ID-6` — live `sunholo-auth` BFF + `identity_links` on `dev`/`test`)
- [hosting-off-google-options.md](../hosting-off-google-options.md) (`1.1.158` — student-data DPA & EU hosting)
- [anonymous-group-id-auth.md](../../../v6.2.0/implemented/anonymous-group-id-auth.md) (legacy group-code auth being decoupled)
- [year-grade-portfolio.md](../year-grade-portfolio.md) (longitudinal student evidence)
**Created:** 2026-12-11

---

## 1. Problem & Goal

Today, student access uses anonymous group join codes (`anon_groups`, e.g. `wide-seal-54`). That single code currently plays **three different roles at once**:
1. **Authentication credential** (who can enter the session),
2. **Classroom lab-group identity** (which 2–3 students share a table/workbench/recording), and
3. **Analytics / consent boundary** (how sessions and recordings are attributed in Firestore and BigQuery).

Now that standalone OIDC authentication (`sunholo-auth` / Better Auth, `ID-5`/`ID-6`) is live on `dev` and `test`:
- **Students** should be able to sign in with **individual accounts** (enabling longitudinal progress, personal portfolios, and clean access control).
- **`groupId`** should be repurposed into an **internal organisation / lab-group structure** (decoupled from authentication), so a class can still run pair/group work without using the group code as a shared password.
- **Core entities and AI-generated records** should carry a uniform, model-enforced **datastamp** (`createdAt`/`createdBy`, `updatedAt`/`updatedBy`, `schemaVersion`, `consentVersion`, and AI provenance) for GDPR auditability and reproducible research.

---

## 2. Non-Negotiable Invariants

Every milestone below must preserve these four invariants:

1. **Coexistence — zero breakage for active pilot classes.** Anonymous join codes (`anon_groups`) remain supported per class via `Class.authMode` (`"group_code"` default, `"hybrid"`, `"individual"`). Existing classes continue working unchanged until explicitly opted in.
2. **Provider-neutral actor identity.** Authenticated students resolve through the exact same `identity_links/{sha256(iss + "\0" + sub)} → actorUid` mapping established by `ID-5`/`ID-6` ([auth-server-integration.md](auth-server-integration.md)). No collection is ever keyed on email.
3. **Zero PII in BigQuery and research exports (ADR-001).** Research views and telemetry emit only opaque `actorUid` (or salted hash), `studyGroupId` / `groupId`, and `orgId` — never names, emails, or IdP subjects.
4. **Model-enforced datastamping.** Stamping lives on Pydantic models and repository write helpers (mirroring `Activity._canonicalise_facets` and `LastEdit`), never ad-hoc per-route dicts. All new fields are optional on read for backward compatibility with pre-existing Firestore documents.

---

## 3. Target Data Model

```mermaid
erDiagram
    ORGANISATION ||--o{ ORG_MEMBERSHIP : has
    ORGANISATION ||--o{ CLASS : owns
    CLASS ||--o{ STUDY_GROUP : contains
    CLASS ||--o{ CLASS_ENROLMENT : enrols
    USER ||--o{ ORG_MEMBERSHIP : holds
    USER ||--o{ CLASS_ENROLMENT : joins
    STUDY_GROUP ||--o{ SESSION : scopes
    USER ||--o{ SESSION : participates
```

### 3.1 Shared Datastamp (`backend/db/models/data_stamp.py`)

```python
class AiProvenance(BaseModel):
    model: str                          # e.g. "gemini-3.8-flash"
    approach_id: str | None = None      # teaching approach / framework id
    approach_version: str | None = None
    prompt_version: str | None = None   # skill/prompt hash or version
    generated_at: datetime

class DataStamp(BaseModel):
    schema_version: int = 1
    created_at: datetime
    created_by: str                     # actorUid (or "system")
    updated_at: datetime
    updated_by: str                     # actorUid (or "system")
    consent_version: str | None = None  # e.g. "ku-pilot-2026-v2" (student/recording docs)
    ai_provenance: AiProvenance | None = None
```

- Stored as camelCase `stamp` sub-object on core documents (`organisations`, `study_groups`, `classes`, `activities`, `chat_sessions`, `recordings`, `rubric_runs`, `lesson_syntheses`).
- Existing top-level `createdAt` / `updatedAt` fields remain populated in parallel during the dual-read window so no existing query or index breaks.

### 3.2 `Organisation` (`organisations/{orgId}`) & `OrgMembership` (`org_memberships/{orgId}__{actorUid}`)

- **`Organisation`**: `{ orgId, name, slug, idpHint, allowedDomains, retentionPolicyDays, status ("active"|"archived"), stamp }`.
- **`OrgMembership`**: `{ orgId, actorUid, role ("student"|"teacher"|"researcher"|"org_admin"), status ("active"|"suspended"), stamp }`.
- A teacher without an org still works (`Class.orgId = None`) so personal/demo classes continue uninterrupted.

### 3.3 `StudyGroup` (`study_groups/{groupId}`) — Repurposing `groupId`

- Replaces `anon_groups` as the **internal grouping entity** (a lab table, pair, or project group inside a class):
  `{ groupId, classId, orgId, label, memberUids: list[str], legacyAnonCode: str | None, archived: bool, stamp }`.
- Existing class reports, concept rollups, and recordings already aggregate by `groupId`. Keeping `StudyGroup.groupId` as the group identifier means downstream analytics and `ClassConceptGraph` work across both legacy `anon_groups` and new authenticated `StudyGroup`s.
- For solo authenticated students, `studyGroupId` is `None` (or an implicit single-member group — see Open Decision D2).

### 3.4 `Class` Extensions (`backend/db/models/class_.py`)

- `org_id: str | None = Field(default=None, alias="orgId")`
- `auth_mode: Literal["group_code", "individual", "hybrid"] = Field(default="group_code", alias="authMode")`
- `stamp: DataStamp | None = None`

---

## 4. Milestones (Mission-Loop Sized)

Each milestone is independently reviewable, test-gated, and safe to merge behind defaults without breaking live classes.

### M0 — Shared `DataStamp` Model & Repository Stamping *(Buildable now, ~2d)*
- **Deliverables:**
  - Create `backend/db/models/data_stamp.py` (`DataStamp`, `AiProvenance`, `touch_stamp(existing, actor_uid, ...)`).
  - Add optional `stamp: DataStamp | None = None` to `Activity`, `Class`, and recording/rubric write paths; populate automatically on create/update while keeping `createdAt`/`updatedAt` in sync.
  - Stamp `ai_provenance` on newly generated `rubric_runs` and `lesson_syntheses` (model, approach id/version, timestamp).
- **Acceptance / Tests:**
  - Unit tests verifying `DataStamp` immutability of `createdAt`/`createdBy` across updates, `schemaVersion` default, and round-trip deserialisation of legacy docs without `stamp`.
  - Existing activity/class/recording/rubric test suites pass unchanged.

### M1 — `Organisation` & `StudyGroup` Models, Repos & Class Fields *(Buildable now, ~2–3d)*
- **Deliverables:**
  - Add `backend/db/models/organisation.py`, `backend/db/models/study_group.py`, `backend/db/organisations.py`, `backend/db/study_groups.py`.
  - Add `orgId` and `authMode` (default `"group_code"`) to `Class`.
  - Add teacher/admin API routes (`backend/protocols/org_routes.py` + class study-group CRUD under `classes_routes.py`) with strict ownership/org-membership checks.
- **Acceptance / Tests:**
  - API tests for org creation, membership role checks (non-member 403/404), study-group CRUD scoped to class owner, and default `authMode="group_code"` preserving all existing class flows.

### M2 — Individual Student OIDC Login & Class Enrolment *(Depends on M1 + `sunholo-auth` student role, ~3–4d)*
- **Deliverables:**
  - Support `role="student"` in `identity_links` and `/api/oidc/callback` without granting teacher/researcher permissions.
  - Add class enrolment (`class_enrolments/{classId}__{actorUid}`) via teacher-generated class invite link (or org roster sync) and optional `StudyGroup` assignment.
  - Extend `backend/auth/` `User` context so an authenticated student carries `actor_uid`, `class_ids`, `org_id`, and active `study_group_id` (populated from `StudyGroup` membership rather than an `anon_groups` JWT).
  - Update student entry screen (`/group` or `/join`) to show OIDC sign-in when the target class has `authMode="individual"` (and both options for `"hybrid"`).
- **Acceptance / Tests:**
  - Auth negative tests: a student OIDC token is strictly rejected (`403`) on all `/api/teacher/*`, `/api/research/*`, and class-admin routes.
  - End-to-end API test: authenticated student enrols in a `"hybrid"`/`"individual"` class, starts a chat session, and cannot read another student's or another class's sessions.

### M3 — Dual-Read Sessions, Workbenches & BigQuery Telemetry *(Depends on M2, ~2–3d)*
- **Deliverables:**
  - Update `chat_sessions`, workbench progress (`checklist_progress`, `table_progress`, `writing_progress`, `concept_progress`), and `recordings` to store `actorUid` alongside `groupId` (`studyGroupId` or legacy `anon_groups` code) and `orgId`.
  - Update `backend/observability/chat_log.py` and BigQuery Terraform views (`infrastructure/modules/chat-logs/`) with additive columns: `org_id`, `actor_uid_hash` (no raw PII), `auth_mode`, `schema_version`.
  - Update teacher class reports and `ClassConceptGraph` rollup to handle both `StudyGroup` rows and solo authenticated students seamlessly.
- **Acceptance / Tests:**
  - Regression tests confirming legacy `anon_groups` sessions, reports, and concept rollups behave identically.
  - Telemetry test verifying zero email/name fields appear in emitted BigQuery log payloads.

### M4 — School Pilot Cutover & Institutional Federation *(Decision-gated — M / KU DPA)*
- **Deliverables:**
  - Enable `authMode="individual"` opt-in per pilot class on `test`, then `prod` once DPA + Unilogin/Entra federation are cleared.
  - Add retention/erasure job driven by `Organisation.retentionPolicyDays` + `DataStamp.createdAt`.
  - Deprecate `anon_groups` for new classes while keeping read-only access to historical pilot data.

---

## 5. Open Decisions (For M Before M2 / M4)

- **D1 — Student identity provider (gates M2/M4):** Will pilot students sign in via `sunholo-auth` email/invite first on `test`, or wait for institutional SSO (Unilogin / Microsoft Entra)?
- **D2 — Solo vs. implicit 1-person `StudyGroup` (gates M2/M3):** When an individual student works alone, should the backend create an implicit 1-member `StudyGroup` (so every existing group-shaped report/concept rollup works with zero special-casing) or allow `groupId=None`? *(Recommendation: implicit 1-member `StudyGroup` or `actorUid` fallback in rollups to avoid branching across 15+ report queries.)*
- **D3 — Student-data DPA gate (gates M4 prod):** Individual student accounts link sessions across lessons; confirm DPA sign-off (see `1.1.158`) before flipping any `prod` class to `authMode="individual"`.
- **D4 — Longitudinal anonymisation salt (gates M3):** Confirm per-organisation vs. per-programme salt for `actor_uid_hash` in BigQuery research exports.
