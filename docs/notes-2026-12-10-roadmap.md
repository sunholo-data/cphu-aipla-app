# AIPLA Roadmap & Project Plan (2026-12-10)

Synthesized from the 2026-12-10 feedback session and codebase/production investigation. Organised into four phases — from immediate classroom bug fixes and quick wins to architectural milestones.

## Phase 1 — Immediate Fixes & Classroom Quick Wins — **DONE (`15a1c5bb`, 2026-12-10/11)**

> Implemented on `dev` (`15a1c5bb`) and `ff11a4711c72` re-transcribed in `aipla-prod-2026` (261/263 segments updated, 0 repetition loops remaining, 3 sleep-inflated `durationMs` fixed). Note: needs rebase/merge onto `origin/dev` (`3d7c8cb8`) before push.

High-impact fixes that directly remove pain teachers and students hit in live lessons.

### 1.1 Fix Classroom Voice Issues (TTS + STT)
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
  - **Re-transcribe the affected recording** (all 52 raw `.wav` files are intact in GCS) and any looped segments in `ff11a4711c72`.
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

## Phase 2 — Visibility, Feedback & Closing Pedagogical Loops — **DONE (PRs #9, #10, #11)**

> All three Phase 2 items landed on `dev`: 2.1 in `59d045e9` (#10), 2.2 in `2c9198a7` (#9), and 2.3 in `7470c3e0` (#11).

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

## Phase 3 — UI Simplification (2–3 weeks)

### 3.1 "ChatGPT / Gemini-like" Daily Surface
- Keep student and teacher daily surfaces minimal (chat + workspace for students; active lessons + reports for teachers); move secondary knobs behind sensible defaults and an optional **Setup / Advanced** drawer.
- Elevate the **Teacher AI Helper** as the primary conversational setup interface.

### 3.2 Deployment scope

Ship activity-authoring improvements through the ordinary teacher routes in dev and test. Use one editor for everyone in each environment. Collect feedback on the tasks teachers and researchers actually complete.

### 3.3 Rolling UX task for the existing `aipla-ux` mission (updated 11 December)

**Activity authoring.** The default canvas on dev and test opens from New activity and Edit. The conversation panel controls the tutor, student layout and opening. Workbench settings use the shared tool catalogue and editors for simulations, checklists, tables, charts, calculators, notes, writing, solutions, file submissions and concept maps where enabled. Lesson details and materials open beside the same draft. New activities go through review and explicit class assignment. Saved activities keep their existing Save and Try as student controls.

**How to review.** Start on a demo class. Add a table and a chart that reads from it, change the opening, add a student-visible material and save. Reopen the activity and check it as a student. Verify an existing activity with several tools retains its configuration, and that keyboard and phone users can complete the same task. Record the task, build, observed friction and resulting change. Keep Danish and English copy together.

**Follow-up coverage.**

- Teacher setup and class management. Make the current class and tutor scope explicit whenever a change affects other lessons.
- Contextual assistance. Give the teacher a concrete example of what the helper can do for the current lesson and keep proposed changes reviewable.
- Student work. Follow a group from the opening question into the assigned tools and back to the conversation, including on phones.
- Researcher work. Give eligible accounts a dedicated route to evidence, comparisons and calibration with clear class/programme scope and a return to the same lesson. Preserve access controls and deep links.
- Walk through the remaining features role by role. Prioritise the first point where a person misses an action, needs assistance or changes the wrong item. Publish one usable improvement to dev and test per iteration.

**Prior work.** Aitana incorporated the simplification in [platform PR 59](https://github.com/Aitana-Labs/platform/pull/59). Reuse the [local interface guidelines skill](../.claude/skills/ui-guidelines-check/SKILL.md) for focus, navigation, copy and failure states. For visual load and first-run wording, use [ui-simplify](../.claude/skills/ui-simplify/SKILL.md) and its four Impeccable references (distill, clarify, onboard and critique). Compare the proposals with the [teacher/researcher audit and its linked mockups](design/aipla/v2.1.0-extension/ui-sweep-teacher-researcher-audit.md): list what the person came to do, what they see first, where each secondary action moves and how to find it again.


### 3.3 Rolling UX task for the existing `aipla-ux` mission (proposed 11 December)

Start with one teacher preparing one activity. After each observed session, pick the next change from the first point where a participant hesitated, asked for help or did the wrong thing. Keep an episode small enough to review from a before/after screenshot and a reproducible task. Link the flag, build, task, observations and keep/revise/revert decision from the experiment PR. Track merged, available on test, and tried by people separately.

**First experiment — configure the student view.** Give the teacher a saved starting activity and a separate empty draft for the creation task. In variant B the draft opens on the student layout. Show teacher-only, keyboard-accessible buttons in the empty regions: “Choose tutor” beside the conversation and “Add to workbench” where the students' tools will appear. Selecting either opens a panel beside the preview (a sheet on phones). Show the inherited class tutor by name and say whether a change applies to this activity or the class. Put detailed settings one level down. Closing the panel returns focus to the selected region. Provide a visible saved/draft state and an explicit assignment action.

Use the existing [ActivityPreview](../frontend/src/components/teacher/ActivityPreview.tsx), shared student workspace and builder state. Keep extra teacher controls outside the student renderer. “Student view” hides editing controls. “Try as student” opens the existing isolated session for a saved activity so a teacher can actually talk to the tutor. Distinguish the saved version from unsaved edits. Verify a round trip through both editors with an existing activity containing settings the new canvas cannot yet edit. Assignment, the student's workspace and those saved settings must survive the round trip.

| Test in order | A and B | Task and evidence |
|---|---|---|
| 1. Teacher authoring | A = current builder. B = editable student view. Keep the same tutor, tools and helper availability. | From a blank draft, use the class tutor, add a table and check the student's view. Reopen an existing activity and change only its table. Count correct unaided completions, time, wrong-scope edits and requests for help. Ask “What will the group see when it opens this?” |
| 2. Contextual AI help | A = on-demand helper. B = same helper plus one dismissible suggestion beside the selected empty region. | After the teacher adds a table, offer “Draft a first question about this table”. Show the proposed text in place with Apply and Undo. Observe whether teachers discover the help, can decline it and can explain what changed. Keep the teacher's helper visually distinct from the tutor students talk to. |
| 3. Researcher workspace | A = existing research entry points. B = a dedicated Research entry for eligible accounts, with explicit class/programme scope and a return to the same teaching page. | Ask a researcher to find a group's evidence, compare two classes and return to preparing their own lesson. Ask a teacher to find their class report. Measure wrong-scope visits and unaided completion in both roles. Retain existing permissions and deep links. |
| 4. Student first minute | A = current student opening. B = the same assigned task with a single visible first action and optional tools available in the workbench. | Use the existing student variants as baselines where applicable. Ask a group to start the task, put a measurement in the table and return to the tutor on a phone. Record first-action time, missed tools and whether their work survives switching views. |

**Pilot and decision.** Start on test with demo classes. For an initial round, recruit 4–6 teachers across new and experienced users. Give each two equivalent activities, alternate which interface and activity they see first, and use the same short facilitator script. Record task outcomes and one optional answer to “Where did you expect to do that?” using anonymous participant labels. Review individual attempts and counts with denominators. A small round can identify recurring problems. A broader A/B rollout needs stable assignment per teacher, comparable tasks, and a sample target based on baseline completion and the improvement worth detecting. The existing compact-shell build flag can expose a test build, but cannot assign teachers to arms by itself.

Advance a variant to a wider trial if unaided completion improves, or stays level while typical task time falls and observations explain the gain. Revise if people need coaching to discover a control. Roll back the variant for lost work, unintended assignment, incorrect visibility or a blocked keyboard path. Keep Danish and English copy in sync. Check keyboard, phone and student-view fidelity on the same fixture before each trial. The first mission-sized deliverable is a test-only editable workbench region for one table, with a way back to the current editor. Add tutor editing and contextual help in subsequent iterations.

**Prior work.** Aitana incorporated the simplification in [platform PR 59](https://github.com/Aitana-Labs/platform/pull/59). Reuse the [local interface guidelines skill](../.claude/skills/ui-guidelines-check/SKILL.md) for focus, navigation, copy and failure states. For visual load, reuse the [teacher/researcher audit and its linked mockups](design/aipla/v2.1.0-extension/ui-sweep-teacher-researcher-audit.md): list what the person came to do, what they see first, where each secondary action moves and how to find it again.

---

## Phase 4 — Individual Student Auth, Internal Organisations & New Data Model (3–4+ weeks)

> **Full mission-loop design doc (`1.1.185`):** [student-accounts-orgs-and-datastamping.md](design/aipla/v2.1.0-extension/identity/student-accounts-orgs-and-datastamping.md) — defines the target schema (`Organisation`, `OrgMembership`, `StudyGroup`, `DataStamp`), invariants, milestones `M0`–`M4` (`M0` and `M1` buildable now), and open decisions `D1`–`D4`.

### 4.1 Identity & Organisation Model
- Move students from shared anonymous join codes (`anon_groups`) to authenticated individual logins.
- Repurpose `groupIds` into internal groupings (organisations / schools / classes / lab groups) rather than auth credentials.
- Clean entity separation: `Organisation → Class → Group (optional) → User` + `Session`.

### 4.2 Datastamping & Migration
- Standardise immutable datastamping across core entities (`createdAt`, `updatedAt`, `actorUid`, `schemaVersion`, `consent/policyVersion`, model/approach versions) for GDPR & longitudinal research reproducibility.
- Dual-read / backfill migration preserving existing BigQuery analytics and active pilot classes.
