# AIPLA Roadmap & Project Plan (2026-12-10)

Synthesized from the 2026-12-10 feedback session and codebase/production investigation (`wide-seal-54`). Organised into four phases — from immediate classroom bug fixes and quick wins to architectural milestones.

## Phase 1 — Immediate Fixes & Classroom Quick Wins (1–3 days)

High-impact fixes that directly remove pain teachers and students hit in live lessons.

### 1.1 Fix `wide-seal-54` Voice Issues (TTS + STT)
Root causes verified in `aipla-prod-2026` (class `ff11a4711c72`, 2026-12-03):

- **TTS reading LaTeX aloud & Norwegian fallback** (`frontend/src/components/chat/ReadAloudButton.tsx`, `frontend/src/lib/voice-pronunciation/units.da.ts`)
  - Strip/normalise LaTeX macros inside `$...$` in `plainTextForSpeech()` (`\,` → space, `{,}` → `,`, `\text{...}`/`\mathrm{...}` → inner text, `\cdot` → `·`, `\frac{a}{b}` → `a / b`, remove remaining `{}` and `\cmd`).
  - Normalise `"da"` → `"da-DK"` and select an explicit Danish voice from `speechSynthesis.getVoices()` for browser TTS; evaluate defaulting classes to Cloud TTS when browser voices are unreliable.
  - Add unit tests for Frida's real failing strings (`$100\,000$`, `$0\,\text{s}$`, `$-0{,}005x$`).
- **STT repetition loops & quiet-room hallucinations** (`backend/voice/providers/gemini_stt.py`, `backend/config/models.yaml`, `backend/protocols/recording_routes.py`)
  - Route background recording transcription (`transcribe_long`) to `gemini-3.8-flash` (dedicated `stt_recording` purpose in `models.yaml`) instead of `gemini-3.5-flash-lite`.
  - Pass `GenerateContentConfig(temperature=0, max_output_tokens=2048)` to prevent 28k-char loops like `seq=31`.
  - Update `_PROMPT` to return empty string on silence/unintelligible room noise (fixes `seq=44` hallucination) and include `AIPLA` in vocabulary.
  - Add a repetition-loop detector + single retry, and derive `duration_ms` from WAV length when available (fixes sleep-inflated `durationMs` on `seq=51`).
  - **Re-transcribe `wide-seal-54`** (all 52 raw `.wav` files are intact in GCS) and any looped segments in `ff11a4711c72`.
    ⚠️ **Export the current transcripts first** (added 2026-12-10). Since v0.1.118 the Accountable Talk tutor reads the live transcript: on 3 Dec, 26 tutor turns in `ff11a4711c72` had these exact transcripts in their prompt (`group_talk_injected=true` in `chat_turns`). Re-transcribing overwrites `recordings.transcript`, the only record of what the tutor saw, which [group-talk-to-tutor](design/aipla/v2.1.0-extension/group-talk-to-tutor.md) M2b needs. Keep a copy of the old transcript fields beside the new ones.
    Follow-up (M2b): once the loop detector exists, `pick_segments` in `backend/adk/group_talk_context.py` should drop a flagged segment so a loop never reaches the tutor.

### 1.2 One-Click Simulation Trial & Claude Code Import Flow
Teachers find in-app sim authoring slow and prefer building in Claude Code and importing — then hit a 5-step wall before they can test the sim with a tutor.

- **One-click "Try with tutor"** (`frontend/src/app/teacher/sims/_PublishPanel.tsx`, `backend/protocols/teacher_sim_routes.py`)
  - Add `POST /api/teacher-sims/{sim_id}/try-with-tutor`: lazily creates/reuses one draft wrapper `Activity` pre-filled from `teacher_sims.meta` (`displayName`, `description`, `language`, `artefactId`), mints a `preview-` group without exposing the draft to real students, and opens the live student + tutor tab in 1 click.
  - Re-publishing v2/v3 automatically tests the new version through the same wrapper.
- **Pre-filled activity creation** (`frontend/src/app/teacher/activities/new/page.tsx`)
  - Support `?simId=` to pre-attach the sim and pre-fill title, goal, and language so teachers skip Step 1 boilerplate.
- **First-class Claude Code → Import workflow** (`frontend/src/app/teacher/sims/page.tsx`)
  - Make external import prominent, fast, and paired directly with **Publish → Try with tutor**.

---

## Phase 2 — Visibility, Feedback & Closing Pedagogical Loops (1–2 weeks)

### 2.1 Narrated Progress for "Back-Office" AI Fetches
- Shared backend progress-stage stream (SSE or structured status milestones) + reusable frontend progress component for slow teacher/researcher operations (reports, rubric runs, uploads/imports, after-lesson syntheses).
- Narrate concrete steps: *"Reading transcript (22 turns) → Comparing against teaching approach (Accountable Talk) → Scoring rubric → Writing report"*.

### 2.2 Class Concept Map: More Links & Per-Group Progress
(`frontend/src/components/teacher/ClassConceptGraph.tsx`)
- Surface the already-loaded `byGroup`, `activityIds`, and `flags` data from `GET /api/classes/{id}/concept-rollup`:
  - Direct drill-down links to each group's report/transcript and to the linked activity.
  - Per-group highlight/filter across the class graph + compact **group × concept** progress matrix.
  - Richer cross-activity links across the class.

### 2.3 Close the Teaching Approach Improvement Loop
(`frontend/src/components/teacher/research/FrameworkStructureEditor.tsx`, `frontend/src/components/teacher/research/TutorApproachPanel.tsx`)
- One-click **"Improve teaching approach with this →"** handoff from any flagged transcript turn or rubric finding.
- Pre-loads the Teacher/Researcher AI Helper with the flagged example + rubric evidence and proposes a reviewable diff to the teaching approach.

---

## Phase 3 — UI Simplification & Alternate UI Experiments (2–3 weeks)

### 3.1 "ChatGPT / Gemini-like" Daily Surface
- Keep student and teacher daily surfaces minimal (chat + workspace for students; active lessons + reports for teachers); move secondary knobs behind sensible defaults and an optional **Setup / Advanced** drawer.
- Elevate the **Teacher AI Helper** as the primary conversational setup interface.

### 3.2 Experiment with Multiple UIs
- Build a lightweight, feature-flagged alternate UI shell on top of the decoupled REST/SSE backend so teachers/researchers can test radically simpler layouts alongside the current UI without disrupting live classes.

---

## Phase 4 — Individual Student Auth, Internal Organisations & New Data Model (3–4+ weeks)

### 4.1 Identity & Organisation Model
- Move students from shared anonymous join codes (`anon_groups`) to authenticated individual logins.
- Repurpose `groupIds` into internal groupings (organisations / schools / classes / lab groups) rather than auth credentials.
- Clean entity separation: `Organisation → Class → Group (optional) → User` + `Session`.

### 4.2 Datastamping & Migration
- Standardise immutable datastamping across core entities (`createdAt`, `updatedAt`, `actorUid`, `schemaVersion`, `consent/policyVersion`, model/approach versions) for GDPR & longitudinal research reproducibility.
- Dual-read / backfill migration preserving existing BigQuery analytics and active pilot classes.
