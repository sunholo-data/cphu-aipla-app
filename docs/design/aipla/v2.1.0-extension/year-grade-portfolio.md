# Year grade and portfolio: students collect, select and argue, and AIPLA hands them the pieces

**Status**: **PROPOSED 2026-12-08 — for discussion with JB** — **1.1.170**. Nothing here is decided or scheduled. M asked on 2026-12-08 for *"the year grade and portfolio ideas — all ideas"* in one design doc
**Priority**: **P2 to build, P1 to discuss.** The platform part is small. The questions are JB's, and the spring trials are the cheap place to answer them
**Estimated**: **~3d of platform work for the first step** (M1 a "practice, not graded" label ~0.5d · M2 "Take my work", a student export of one activity ~2–2.5d). M0, a trial with one teacher, is practice and needs no code. M3 (a year-level goals list) needs its own design first. M4 is [1.1.78](../v1.1.0-feedback/question-set-element.md), with its own estimate (~4–5d). M5 (year-long codes) and M6 (per-student identity) are gated on JB and a DPIA and are not costed here
**Scope**: M1: `backend/db/models/activity_config.py` (one optional field), the activity editor, the student chat header, `frontend/messages/{da,en}/`. M2: frontend only for the first cut. A new `lib/exportWork.ts` beside `lib/exportDocument.ts`, a button in the student chat header beside the activity sheet button (`components/chat/ActivitySheetButton.tsx`), copy in `messages/{da,en}/`. **No new collection. No identity field. No grade stored anywhere**
**Dependencies**: [1.1.73 student-writing-element](../v1.1.0-feedback/student-writing-element.md) (**shipped**: writing store and export; the drawing download) · [1.1.165 activity-sheet](activity-sheet.md) (**shipped**: a student-facing download on the group token, and a Word path) · [1.1.137 class list on the teacher's device](../v1.1.0-feedback/class-list-on-the-teacher-device.md) (**shipped**: names stay in the browser) · [1.1.78 question-set-element](../v1.1.0-feedback/question-set-element.md) (**designed, not built**) · [1.1.10 teacher-choice-ttl](../v1.1.0-feedback/teacher-choice-ttl.md) (**planned, not built**) · [1.1.144 concept-assessment](concept-assessment.md) (**designed, not built**) · [longitudinal-concept-evidence](../v1.1.0-feedback/longitudinal-concept-evidence.md) (the identity options, open since August) · ADR-001 (anonymous group codes, the binding constraint)
**Source**: JB's note of 2026-11-11, recorded with M's reading in [notes-2026-11-11-jb-year-grade-portfolio.md](../../../notes-2026-11-11-jb-year-grade-portfolio.md). Related: [notes-2026-11-19.md](../../../notes-2026-11-19.md) (*"strong assessment / weak self-assessment"*, a survey with hidden scoring, groups discussing survey results on audio), [notes-2026-11-05.md](../../../notes-2026-11-05.md) (classroom dynamics: *"Is the teacher being replaced?"*, *"AI on behalf of the student? AI on behalf of the teacher?"*), [plan §D](plan-2026-09-to-2027-04.md) (*"Rubric-scored logs as assessment evidence"*)
**Created**: 2026-12-08
**Last Updated**: 2026-12-08

## In short

- JB's problem: the Danish year grade (*årskarakter*) counts for at least half
  of a subject grade. AI can now do most written homework, so a year grade built
  on homework is not valid. Teachers respond with control (video homework, tests
  without help, taking devices away), which turns lessons into test situations.
- JB's proposal: students **collect** evidence all year, **select** from it at
  checkpoints, and **argue** where they stand against the physics learning goals.
  The **teacher grades the argument**.
- The hard part is identity. A year grade is per **student**, over a **year**.
  AIPLA holds anonymous **group** codes that live **30 days** by default, and the
  server knows no names (ADR-001).
- **Recommendation:** the student holds the portfolio. AIPLA hands over the
  pieces at the end of each activity and stores nothing new. That works under
  ADR-001 and the current consent, today.
- **Smallest first step:** a spring trial with one teacher, using an "argument"
  activity that needs no code (M0). Then two small builds if the trial says so:
  a "practice, not graded" label (M1) and a "Take my work" export (M2), ~3d
  together.
- **Most of this is research and school practice, not software.** Who grades
  what, against which goals, and whether the practice changes help-seeking are
  JB's questions. They come before any build.

## The constraint first

A year grade is one student, judged over one school year. Here is what AIPLA
holds instead, checked in the code on 2026-12-08:

| Fact | Where |
|---|---|
| Students join with an anonymous **group code**. The server keeps no map from a code to a person | ADR-001, [`_scoping-snapshot/architecture.qmd`](../_scoping-snapshot/architecture.qmd) |
| Names against codes live **only in the teacher's browser** (localStorage and the teacher's own Excel file). A test fails if a name reaches any request | `frontend/src/app/teacher/classes/[id]/_ClassListSheet.tsx:3-25` |
| A model field that looks like a student identity fails CI unless an allowlist line **cites a DPIA decision**. The allowlist is empty on purpose | `scripts/check-student-identity-fields.py`, `scripts/student-identity-allowlist.txt` |
| Default code lifetime is **30 days** | `backend/auth/group_id_auth.py:53` |
| Codes minted from the **class page** never pass a lifetime, so they always get 30 days | `backend/db/classes.py:381-385` |
| Only the older `POST /api/auth/group/create` accepts `ttl_days`, up to 365 | `backend/auth/group_routes.py:71` |
| An expired code refuses entry | `backend/auth/group_id_auth.py:384` |
| Student work is stored **per group and activity**, never per student, on purpose | `backend/db/writing_progress.py:1-11` (`writing_progress/{group_id}:{activity_id}`) |
| No choice was made on pseudonymous linkage before the pilot, so this year's data cannot be linked per student afterwards | [longitudinal-concept-evidence](../v1.1.0-feedback/longitudinal-concept-evidence.md) §"The decision that cannot wait"; [notes-2026-09-16](../../../notes-2026-09-16.md) |

So, today:

- A student's work in AIPLA is **group work**, under a code shared by 2–4
  students (often; some work alone).
- After 30 days the group cannot get back in to its own work.
- The chat and work logs stay in BigQuery for research, but they are not
  reachable by the student, and are not tied to a person.

**This is ADR-001 working as designed, not a gap to engineer around.** Any
portfolio design either fits inside it or changes it on purpose, with JB and a
DPIA.

## Where a portfolio could live: five options

| | Option | What it makes possible | What it makes impossible | Cost | Who decides |
|---|---|---|---|---|---|
| **A** | **Student-held.** At the end of each activity the student downloads their work and keeps it where the school keeps student work (Lectio, the school's Microsoft 365 or Google drive, a folder) | Collect, select and argue across the whole year and across tools, not only AIPLA. Video stays where it is. Fits JB's framing and the expert group's: the student collects and presents. Nothing new in AIPLA's research store | Nothing in AIPLA knows what a student selected, so no research on the selections unless the school or student shares them. If the student forgets to download before the code expires, it is gone. Group work stays group work | ~2.5d (M2) | **M**, within ADR-001 |
| **B** | **Teacher-assembled.** The teacher exports a group's report (CSV/JSON with the work timeline, `app/teacher/reports/groups/[groupId]/page.tsx:483-495`) and keeps it with the names on their own device | Works today, with no build | **Breaks the key rule below**: the teacher sees the full log, not what the student chose. The practice space becomes a test space. Recommended only as a way to **hand a group its work**, not as grading evidence | 0d | JB (practice) |
| **C** | **Group-held, year-long.** A class keeps the same group codes all year (1.1.10, plus a lifetime on the class-page mint) | The group can come back to its own work all year. Group-level longitudinal research | Breaks when groups change, which they do. A year grade is still per student. Longer retention on every code changes what is consented to | ~1d build (1.1.10 + the class route) | **JB** (consent, retention) |
| **D** | **One code per student, year-long.** Each student has a code of their own for the year. The teacher keeps the names in the browser, as today | Per-student evidence and per-student research over a year. A year-grade portfolio inside AIPLA becomes possible | This is the pseudonymous linkage option from August under another name. **A pseudonym is not anonymity**: the school holds the key. Teachers manage ~30 codes for a year. Group work needs a second, shared code | ~1–2d build, the rest is consent | **JB + DPIA**, ADR-001 revision, UCPH IT informed |
| **E** | **Named student accounts.** | Everything | Undoes ADR-001. It is identity work ([protocol-first-identity](identity/protocol-first-identity.md), estimated at 15–25 days for the teacher slice alone) and shell work the extension does not fund | Not affordable | Out of scope |

A note on **A**: nothing in the code requires two or more students on a code (I
found no minimum; inference). A student who works alone, or writes their
argument alone under a code of their own, already produces individual work with
no identity on the server. What makes that individual is the school's record,
not AIPLA's.

## Recommendation

**Design around A. Try it before building it.**

1. It is the only option that can start without a legal gate.
2. It matches how JB and the expert group describe a portfolio: the **student**
   collects and presents.
3. The year grade's evidence stays out of AIPLA's research store. For a research
   platform, that is the cleaner position.
4. The build is small and useful even if the portfolio idea goes no further:
   students can take their work with them.

**Smallest first step:** M0, a trial with one teacher in the spring, with no
code. Build M1 and M2 only if JB wants the trial and the trial shows the export
is the friction.

## Rules the design keeps, whatever option is chosen

1. **Nothing is evidence until the student selects it.** The teacher sees what
   the student submits for the argument, never the full log. This is what keeps
   AIPLA a practice space. JB's sharpest point is that students hide struggle
   when they think it is graded. If raw logs fed the grade, the logs would start
   measuring strategy rather than learning, which damages the research data too.
2. **The tutor's hidden judgement never reaches a grade.** Today that is
   `record_assessment`, dropped from the student stream
   (`backend/adk/stream_redaction.py:150`) and kept out of the teacher's work
   list (`backend/reports/session_summary.py:38`). 1.1.144's `assess_concept`
   would join it. **An export must never contain either.** M2's tests assert it.
3. **AIPLA stores no grade.** The teacher grades in Lectio or wherever grades
   live today. AIPLA has no grade field, and this design does not add one.
4. **The AI works on behalf of the student, never the teacher, in grading.** In
   the argument activity the tutor is a coach. It asks *"what shows that?"* and
   *"where were you before?"*. It does not grade and does not write the argument.
   This is also the design's answer to the November question *"Is the teacher
   being replaced?"*: not in grading.
5. **The argument itself must not become the new homework.** JB's premise is that
   AI can write graded homework. A written argument, done at home, is graded
   homework. So the argument should be **written or presented in class**, ideally
   with a short conversation with the teacher (an oral defence). This is school
   practice, not software, and it is the part of the proposal most likely to fail
   if it is skipped.
6. **Struggle shown and overcome counts in the student's favour.** That is JB's
   rubric call. The platform can make a "before and after" easy to show (an early
   wrong prediction beside a later correct one).

## Every idea in JB's note

Platform = what AIPLA could offer. Practice/research = what belongs to teachers,
JB and the programme. Cost = platform days.

| # | Idea | Platform | Practice / research | Cost |
|---|---|---|---|---|
| 1 | **The year grade counts for at least half the grade, and transfers when a subject is not examined** | Nothing. This is the Danish rules | Context for the research. It is why the problem matters | 0 |
| 2 | **AI makes graded homework invalid as year-grade evidence** | AIPLA records *process* (questions, sim runs, drafts), not only the product. That is evidence of a different kind, but only if the student selects it (rule 1) | Is process evidence valid for a grade? A research question | 0 |
| 3 | **Video homework** | **Do not build video.** It belongs where the student keeps it (option A). The nearest thing AIPLA has is the group-talk recording with a transcript the group can read (`GET /api/voice/recording/me/transcript`, `backend/protocols/recording_routes.py:195`), which is gated on JB's audio consent | Whether "explain it on video" is a valid control at all | 0 |
| 4 | **Tests in class without help** | I found no "tutor off" setting for an activity (not searched exhaustively). One could be built, but JB argues against removing the tools (idea 8), so it is not proposed | Whether a no-AI test is fair | 0 (not proposed) |
| 5 | **Confiscating phones and laptops** | Nothing, deliberately. AIPLA runs in a browser and cannot lock a device down. **No proctoring** is a non-goal | — | 0 |
| 6 | **Control turns the classroom into a test situation and costs learning time** | The "argument" practice (M0) moves grading to a few checkpoints, so ordinary lessons can stay practice | The core research claim: does it give learning time back? | 0 |
| 7 | **Students game the year grade and hide struggle** | Rules 1, 2 and 6. The logs already hold help requests, turn counts and raised hands at group level, which is enough to study help-seeking under option A | **Does an explicitly unassessed practice space, with student-selected evidence, change help-seeking?** | 0 |
| 8 | **Practice spaces vs test spaces** | **M1**: the teacher marks an activity "practice, not graded", and the student sees that in plain words. Only true if the teacher means it, so it is the teacher's choice per activity, never a platform default. Two versions can run side by side by revision for comparison ([deploy.md](../../../ops/runbooks/deploy.md), A/B section) | Does the label change behaviour? | ~0.5d |
| 9 | **Removing AI from tests makes them less valid for real life** | The argument activity keeps the AI in the room as a coach. How a student used the tutor can itself be evidence they select | What "valid for life" means for physics with AI. A research question | 0 |
| 10 | **The expert group's possible portfolio exam** | Option A exports are files the student owns, so they fit whatever format the exam takes | Whether a spring trial is useful input to that discussion. Who would carry it there | 0 |
| 11 | **JB's proposal: collect, select, argue, teacher grades** | Collect: M2. Select: the student, outside AIPLA. Argue: M0 (the argument activity). Against which goals: M3. Teacher grades: outside AIPLA (rule 3) | The checkpoint design, the rubric for the argument, which goals | M2 ~2–2.5d, M3 needs a design |
| 12 | **"Whether this even belongs in our project"** | Our read: yes. The A in AIPLA is assessment, and plan §D's candidate *"Rubric-scored logs as assessment evidence"* was not chosen (D7 chose the tutors, `plan-2026-09-to-2027-04.md:214,263`), so it is **unfunded, not cancelled**. JB's version sends the evidence to the student, not to a scorer | JB decides | — |

## Related ideas from other notes and docs

| Idea | Where | How it bears on the portfolio |
|---|---|---|
| **"Strong assessment / weak self-assessment"** | notes-2026-11-19 | **Meaning not recorded** (that note lists it as inferred). If it means self-assessment is weak evidence, JB's design agrees: the argument is not a self-rating, it is a claim the teacher checks against evidence. Self-assessment at checkpoints (M4) stays formative. Ask JB what was meant |
| **A survey with scoring hidden from students** | notes-2026-11-19 | Same principle as the tutor's hidden judgement: a hidden score must never reach a grade. If the survey lands in AIPLA it is a 1.1.78 question set, and its scores go to researchers only |
| **Groups discuss their survey results, recorded on audio** | notes-2026-11-19 | A spoken, collective version of the argument. Uses the group-talk recording, so it is gated on JB's audio consent. Could be a checkpoint format in its own right |
| **"Is the teacher being replaced?" / AI on behalf of the student or the teacher** | notes-2026-11-05 | Rule 4 answers it for grading: the AI coaches the student, the teacher judges. Worth asking teachers directly in the school-visit interviews |
| **Post-activity confirmation: "this is what it was, do you agree?"** | [longitudinal-concept-evidence](../v1.1.0-feedback/longitudinal-concept-evidence.md) §2 | A natural portfolio piece: the AI's plain-language read, plus the student's agreement or dispute. **Tension**: 1.1.144 says the student never sees a level. The confirmation shows a plain-language read, never a level, so the two can coexist. Not built |
| **The authority question: "does AI move the authority of the teacher?"** | same, §5 | JB's design keeps authority with the teacher. The R1 gate on rubric vocabulary for teachers ([1.1.57](../v1.1.0-feedback/competency-rubrics.md)) stays meaningful instead of eroding |
| **Rubric runs and researcher review** | [1.1.57](../v1.1.0-feedback/competency-rubrics.md), [1.1.148](../v1.1.0-feedback/assessment-transparency-and-override.md) | Research instruments. They score the **tutor's** fidelity or a group's competency for researchers. They never feed a grade (rule 2). 1.1.148's principle carries over if a human ever records a judgement in AIPLA: append-only, model judgement kept |
| **Concept assessment** | [1.1.144](concept-assessment.md) | One hidden judgement per concept. **Designed, not built**: no `assess_concept` exists in `backend/`. If built, it is excluded from exports like `record_assessment` |
| **Concept map levels** | `backend/db/models/activity_config.py:397` | `ConceptNode.level` is the stx A/B/C tag of a concept, not a student's level. It is the nearest thing to "learning goals" today, and it is per activity |
| **Activity sheet** | [1.1.165](activity-sheet.md) | Precedent for M2: a student-facing download on the group token (`backend/protocols/activity_sheet_routes.py:151`), and a Word path (`backend/handouts/activity_sheet.py:271`) if a `.docx` export is wanted later |
| **Group report export** | 1.1.136 | The teacher's export (option B). M2 is the student's filtered counterpart |
| **Portfolio download** | [SEQUENCE](../v1.1.0-feedback/SEQUENCE.md) deferred list, since June | The original ask (*"students can download a session summary at the end of the year"*). M2 revives it per activity instead of per year, because codes do not live a year |

## What already exists against each kind of evidence

| Evidence | What exists | Gap |
|---|---|---|
| Reports, reflection notes | Writing element with student export as txt, md or rtf, stamped with activity, group code and date (`frontend/src/lib/exportDocument.ts:22,46-50`). *"Gem som noter"* saves a tutor reply into the writing (`components/workspace/tutorNotes.tsx`, 1.1.151 F6) | Per activity, per element. No bundle |
| Drawings | Solution whiteboard with **its own download** (*"Hent tegning"*, `components/workspace/SolutionWhiteboard.tsx:163-166`). Photo upload of paper work | One file per drawing. Photos are not downloadable back as a set |
| Sim work | Sim events in BigQuery. Sims that declare a `record:` keep labelled readings (`backend/db/models/artefact.py:136-183`; only `kettle-efficiency` so far) | Research data. Not available to the student |
| Tutor conversations | Full transcripts in BigQuery. Teacher's group report export | **No student-side chat transcript download.** (The student can read the group's *audio* transcript, if recording is on.) |
| Video | — | Not supported, not proposed |
| Learning goals | Concept map per activity; class-level concept graph (`components/teacher/ClassConceptGraph.tsx`) | **No year-level goals list** |
| Self-assessment | 1.1.78 designed | **Not built.** `ElementKind` has no `questionSet` (`backend/db/models/activity_config.py:500-502`) |

## Milestones

### M0 — A trial with one teacher, no code (practice, not platform)

At a checkpoint the teacher sets an activity with a writing element and photo
upload, and lists the relevant learning goals as the concept map's nodes. The
tutor is briefed, in the activity's tutor notes, as a **coach for the
argument**: it asks for evidence and for "before and after", and it never grades
or writes the argument. Students bring their evidence (writing exports, drawing
downloads, photos, screenshots). The argument is written in class, and the
teacher talks it through with each student.

M's part is setting it up with the teacher and reading the logs afterwards,
~0.5d. Everything it needs exists. **This is the cheapest way to learn whether
the practice works, and where the friction is.**

### M1 — "Practice, not graded" (~0.5d)

An optional per-activity flag the teacher sets in the editor. When on, the
student's header says, in plain words, that nothing in this activity is graded
unless they choose to use it. The copy lives in `messages/{da,en}/` and the text
comes from JB. One optional field on `ActivityConfig`, the editor toggle, the
banner, tests. Off by default.

### M2 — "Take my work" (~2–2.5d)

One button in the student chat header, beside the activity sheet. It produces
**one printable page** for this activity, which the student saves as PDF from the
browser or prints:

- the activity title, date and (see open decision 6) the group code;
- the group's writing, verbatim;
- the drawings staged in this session, as images;
- the chat with the tutor, as the student saw it;
- for a sim with a `record:`, the readings the tutor kept (only if cheap; else
  later).

Built client-side from what the page already holds, so no new route and no
student text sent to another service (inference: the chat page holds the
visible conversation; to be confirmed at M2's start). A printable page rather
than `.docx` because it needs no conversion service and works on any school
laptop.

Tests: the export contains no `record_assessment` (and later no
`assess_concept`) call, no tutor-only fields (`tutorNotes`, `teachingGoal`,
answer keys), and no name from the teacher's class list. The button reminds the
student, in its tooltip, that a code stops working after its lifetime.

### M3 — A year-level goals list (needs its own design)

Learning goals the teacher sets once per class, seeded from the Fysik A/B
læreplan, which concept-map nodes from many activities point at. It is what
*"where am I against the goals"* needs. It overlaps the cross-activity concept
graph asked for in September ([1.1.121](../v1.1.0-feedback/class-level-concept-graph-aggregation.md)).
Rough guess ~2–4d, **not before JB answers which goals and at what grain**.

### M4 — Self-assessment at checkpoints

This is [1.1.78](../v1.1.0-feedback/question-set-element.md), already designed
(~4–5d). Portfolio checkpoints are a reason to build it, and the 5 November DPA
news removed the reason it was pushed back. Its scores never reach a grade.

### M5 and M6 — Year-long or per-student storage

Options C and D. **Only if JB and a DPIA decide it**, and not in this extension
unless JB says so. If C is chosen, note that 1.1.10 alone is not enough: the
class-page mint (`backend/db/classes.py:381`) must also pass a lifetime.

## Research questions JB must answer before any build

1. **Is the portfolio a research strand?** If so, who owns it (JB, AR, the
   master's student?) and what is the output (a paper, input to the expert group)?
2. **Does an explicitly unassessed practice space, with student-selected
   evidence, change help-seeking?** What would count as a change, measured how,
   against which comparison class?
3. **What is valid evidence for a year grade in an AI era?** Is process evidence
   (drafts, questions, sim runs) acceptable to teachers and to the rules?
4. **Which learning goals, at what grain, maintained by whom?**
5. **Individual or group?** When evidence is group work, how does one student's
   argument handle it? Do AIPLA students mostly work alone or in groups? (Ask at
   the school visits.)
6. **What is the rubric for the argument?** Does showing a struggle that was
   overcome count in the student's favour?
7. **How is the argument protected from being AI-written?** In class, oral, or
   both?
8. **What did "strong assessment / weak self-assessment" mean?**
9. **Is the trial covered by the current consent**, given the evidence leaves
   AIPLA with the student and nothing new is stored?

The school-visit interviews are the cheap place for 3, 5 and 7: *how do you give
the year grade today, what counts as evidence, would you accept a
student-selected portfolio, and where would it live?*

## Acceptance criteria (M1 and M2, if built)

- [ ] A teacher can mark one activity "practice, not graded", and its students
      see that in their language. Unmarked activities show nothing new.
- [ ] A student downloads one page holding their group's writing, drawings and
      tutor conversation for the activity, without a teacher.
- [ ] The export contains no hidden assessment, no tutor-only field, and no
      name. Tests plant each and assert it is absent.
- [ ] No new Firestore collection, no new model field that
      `make check-student-identity` would flag, no grade stored.
- [ ] All copy through `useT`; `make check-i18n` passes.

## What this doc deliberately does not do

- **No grades in AIPLA**, and no AI grading.
- **No proctoring**, device lock-down or "exam mode".
- **No video.**
- **No change to ADR-001**, the code lifetime, or the consent. Those are M5/M6,
  JB's.
- **No year-level analytics per student.** Class and group level only.

## Corrections to the 11 November note

Checked in the code on 2026-12-08:

1. *"I found no student-side diagram bundle to download."* True for a bundle,
   but each drawing **can** be downloaded (`SolutionWhiteboard.tsx:163-166`,
   1.1.73 M3).
2. Writing export is **txt, md or rtf**, not txt/rtf (`exportDocument.ts:22`).
3. *"The backend accepts up to 365 (`ttl_days`, `auth/group_routes.py`)."* Only on
   `POST /api/auth/group/create`. Codes minted from the class page, which is what
   teachers use, always get 30 days (`backend/db/classes.py:381-385`). A year-long
   class code needs a route change as well as the 1.1.10 UI.
4. The note's table reads as if 1.1.144 concept assessment exists. It is
   **designed, not built**: no `assess_concept` in `backend/`, and the hidden-tool
   list holds only `record_assessment` (`stream_redaction.py:150`).
5. *"No student-side transcript download"* holds for the chat. The student can
   read the group's **audio** lesson transcript (`recording_routes.py:195`).

## Open decisions

| # | Question | Who decides | Options | Recommendation | What it blocks |
|---|---|---|---|---|---|
| 1 | **Is the year-grade portfolio in scope for AIPLA?** | **JB** (with M) | (a) in, as plan §D's unfunded "assessment evidence" candidate reframed; (b) a research question only, no build; (c) out | (a), starting with M0 and research questions 1–2 | Everything below |
| 2 | **Where does the portfolio live?** | **JB** | A student-held · B teacher-assembled · C group-held, year-long · D one code per student · E named accounts | **A**. B only to hand work back, never as grading evidence. C/D only with a DPIA. E out | M2's shape; whether M5/M6 exist |
| 3 | **Is any tutor judgement allowed near a grade?** | **JB** | (a) never: hidden assessments and rubric runs stay research and formative; (b) as one piece the student may choose to include | **(a), as a hard rule** | M2's export filter; how 1.1.144 is framed to teachers |
| 4 | **A spring 2027 trial of the no-code argument activity (M0) with one teacher?** | **JB** + the teacher; M sets it up | yes, which school and when · not this year | Yes, after the school-visit interviews | Whether M1/M2 are worth building |
| 5 | **Days for the platform part** | **M** | (a) M1 + M2, ~3d, from the unallocated slack (~11d at the 30 Sep revision, not re-counted here); (b) M2 only; (c) nothing until after M0 | (c), then (a) if M0 shows the export is the friction | M1, M2 |
| 6 | **Does the student export carry the group code?** | **JB** (privacy) | (a) yes, as the writing export already does (`exportDocument.ts:48`): a teacher can tell it came from AIPLA, but a file in the school's records then links a name to a code; (b) no code, only activity and date | (a), matching today's writing export, unless JB prefers (b) | M2 |
| 7 | **Which learning goals, at what grain, and who maintains them?** | **JB** (+ AR) | the Fysik A/B læreplan goals · the teacher's own list · concept-map nodes only | Wait for M0 and research question 4 | M3 |
| 8 | **Build self-assessment (1.1.78) for portfolio checkpoints?** | **M**, with JB's question set | now · after M0 · not this extension | After M0, and only with JB's items | M4 |
| 9 | **Year-long or per-student codes (options C/D)?** | **JB + DPIA**, ADR-001 revision, UCPH IT informed | no · C for consenting classes · D | **No for this extension**, unless research question 1 needs per-student data | M5, M6 |

## Related

- [notes-2026-11-11-jb-year-grade-portfolio.md](../../../notes-2026-11-11-jb-year-grade-portfolio.md) — JB's note verbatim, the source of this doc
- [plan-2026-09-to-2027-04.md §D](plan-2026-09-to-2027-04.md) — the unfunded "assessment evidence" candidate
- [longitudinal-concept-evidence.md](../v1.1.0-feedback/longitudinal-concept-evidence.md) — the identity options and the authority question
- [concept-assessment.md](concept-assessment.md) — 1.1.144, the hidden per-concept judgement
- [assessment-transparency-and-override.md](../v1.1.0-feedback/assessment-transparency-and-override.md) — 1.1.148, append-only human review
- [competency-rubrics.md](../v1.1.0-feedback/competency-rubrics.md) — 1.1.57, the R1 gate
- [question-set-element.md](../v1.1.0-feedback/question-set-element.md) — 1.1.78, self-assessment
- [student-writing-element.md](../v1.1.0-feedback/student-writing-element.md) — 1.1.73, export and the portfolio-download pointer
- [teacher-choice-ttl.md](../v1.1.0-feedback/teacher-choice-ttl.md) — 1.1.10, year-long codes
- [activity-sheet.md](activity-sheet.md) — 1.1.165, the student-facing download precedent
