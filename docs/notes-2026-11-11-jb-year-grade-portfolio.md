# JB's note on the year grade and a portfolio practice — 11th November 2026

**Raw capture, then a comparison with the roadmap.** JB's note is reproduced
verbatim below (spelling as written). Everything after it is M's/Claude's reading
against the roadmap, written the same day, and is **for discussion with JB, not
decided**.

**Source:** a note from JB, pasted into a Claude Code session on 2026-11-11.
**Context:** JB is about to give talks to upper-secondary physics teachers over
the next few weeks, overlapping the five school visits (Wednesdays 8–12; Sct. Knud
26 Nov — see [notes-2026-11-05.md](notes-2026-11-05.md)). The teachers' pre-talk
written concerns keep returning to the *årskarakter* (the year grade).

**Status:** recorded and compared with
[plan-2026-09-to-2027-04.md](design/aipla/v2.1.0-extension/plan-2026-09-to-2027-04.md).
JB asks for a discussion "at some point", including *whether this belongs in the
project at all*. No design doc has been written yet, and nothing is scheduled.

> **Update 2026-12-08.** M asked for every idea here to be designed:
> [year-grade-portfolio.md](design/aipla/v2.1.0-extension/year-grade-portfolio.md)
> (1.1.170, PROPOSED, for discussion with JB). Whether it belongs in the project
> is still JB's call.

## JB's note (verbatim)

> So, AIPLA is both learning and assessment, and I have been giving the thought of
> assessment a great deal of thought these last copule of days. The reason is that
> I am going to do a lot of talks to high school teachers these next couple of
> weeks.
>
> One of the things I see in my communications (pre-communications, actually, I
> have them write about their concerns as prep) is that they can't see how they
> will be able to do a particular kind of assessment weu se in Denmark:
> Årskarakter (the "year grade").
>
> **How I remember the year grade and exam grades function**
>
> The Year Grade counts for at least half of your grade in a subject, and it is
> given by the teacher based on the teacher's feeling about how good the student
> is. On the exam-papers, it would appear, for example, like this:
>
> | Subject | Year Grade | Exam Grade |
> |---|---|---|
> | Physics A - written | 10 | 7 |
> | Physics A – oral exam | 12 | 10 |
>
> In this case, all grades count with the weight of 0,5 towards to total grade
> average.
>
> However, not all subjects are selected for each student as an examination
> subject. In that case, the Year Grade transfers to the Exam Grade.
>
> | Subject | Year Grade | Exam Grade (transferred) |
> |---|---|---|
> | Physics A - written | 10 | 10 |
> | Physics A – oral exam | 12 | 12 |
>
> So, as you can see the Year Grade has a massive impact on the total grade
> average.
>
> **The problems**
>
> Well, one problem is obvious now that we know that AI can solve most of the
> written homework given: IF the teacher relies mostly on homework for the Year
> Grade, it is not a valid grade.
>
> Some solutions that teachers have tried to use:
>
> - Video homework
> - Test in class without help
> - Confiscating phones and laptops, so they know that it is the students doing
>   the thinking not AI
>
> These are usually control mechanisms, so that teachers can use what happens in
> the classroom as evidence for a grade. One could argue that these strategies
> turn what happens in the classroom in to test situations – the teacher collects
> data from these situations for ultimately summative purposes. I would also argue
> that it is a change for the worse – whee some testing was previosly done via
> graded homework, all grading must now be done in-class. This removes quality
> time spent on learning (as the emphasis is on showing what you have learned in a
> test, not on learning as such).
>
> Also, there is a fundamental problem with the year grade that has been around
> for a long time: Students modify their behaviour to get the best year grade
> possible – and not necessarily by learning more. They tend to develop strategies
> that they believe will give them a higher year grade (cheating off of others –
> or now using AI, sitting with the right people, raising their hands
> strategically, etc. etc.), but that will not lead to them learning very much
> physics. They tend to not want to show when they struggle with something as they
> think (rightfully so, in many cases) that this will lower their grade.
>
> Some teachers use a division in "practice spaces" and "test spaces", and in the
> practice space, students' work is NOT assessed, while it is in the test space.
> But, if we remove technology that the students would normally use to engage with
> e.g. physics, then we are not testing their abilities in a fair manner (albeit
> depending on our view of learning) and, also, AI will be part of their further
> studies and ultimately work-life, so removing these tools in testing situations
> makes the test less valid for "real life" (which is a hallmark of the Danish
> school system – it should prepare students for life).
>
> **A possible solution**
>
> I think we are doing something really good with our platform, but i was
> thinking that in our project, we should somehow also address the Year Grade
> problem. A socalled expert group recently gave some recommendations for the
> Danish examination system, and the term portfolio exam has been mentioned as one
> of the possible future examination forms. Here, students would be required to
> collect and save evidence of their own progress and then present it in some way
> and form at an exam. The precise ways that this would work are not decided at
> all. But I think that we are in a position to do something here.
>
> So, my proposal for a year grade practice is for students to collect evidence
> throughout the year about their own progress. The evidence could be (in our
> case) their work on simulaitons, reports, conversations with a tutor, drawings,
> reflection notes, videos, etc. Then, at selected points during the year,
> teachers have their students select from their work to make an argument for
> where they are in terms of physcis learning goals. And then the teacher's
> assessment of that argument determines the grade.
>
> There are many questions from this. One of them is whether this even belongs in
> our project. But I would like to take some time to discuss this at some point.
>
> Jesper

## The proposal in one paragraph

Students **collect** evidence all year (sim work, reports, tutor conversations,
drawings, reflection notes, video). At checkpoints they **select** from it and
**argue** where they stand against the physics learning goals. The **teacher
grades the argument**. The AI is part of the evidence, not something taken away
during assessment, and the practice space stays a practice space.

## Does it belong in the project? Our read: yes, and it fits a slot we already had

- **The A in AIPLA is Assessment.** The extension plan's discipline-layer
  candidates included ***"Rubric-scored logs as assessment evidence"*** (plan §D,
  *"the thing a central platform cannot absorb"*). D7 chose the tutors on
  2026-09-09, so that candidate is **unfunded, not cancelled.** JB's proposal is
  a better-framed version of it. The evidence goes to the **student** to argue
  with, rather than to a scorer.
- **It answers a question M raised in August and left open.**
  [longitudinal-concept-evidence.md §5](design/aipla/v1.1.0-feedback/longitudinal-concept-evidence.md):
  *"does AI move the authority of the teacher, the teacher will give you the
  final grade."* In JB's design the AI never grades. The student argues and the
  teacher judges. That keeps the R1 gate on teacher-facing rubric vocabulary
  ([1.1.57](design/aipla/v1.1.0-feedback/competency-rubrics.md)) meaningful
  instead of eroding it.
- **It is mostly research and practice, not platform.** The year-grade practice,
  the checkpoint design and how it fits the portfolio exam are JB's and the
  programme's to design. The platform's part can be small (see below), which
  matters at 2.5 days/week with **~11 unallocated days**.

## What we already have against each part of it

| JB's piece | What exists | Gap |
|---|---|---|
| **Reports, reflection notes** | Writing element (`WorkbenchWriting`, `db/writing_progress.py`) with student **export** (`lib/exportDocument.ts`: txt/rtf). *"Gem som noter"* lets a student save a tutor reply into their own writing (1.1.151 F6) | Per activity. No year-level view |
| **Drawings** | Solution whiteboard (`SolutionWhiteboard.tsx`) and photo upload of paper work (1.1.7; what the browser does with each photo is recorded since 2026-11-09, `make upload-outcomes`) | Photo upload was hard on 2026-11-05. I found no student-side diagram bundle to download |
| **Work on simulations** | Sim events in the BQ workbench-event table; sims that **declare a record**, so the tutor keeps every reading (1.1.155, the kettle) | Sim state is research data, not something the student can take away |
| **Conversations with a tutor** | Full transcripts in BigQuery; teacher group report with CSV/JSON export **including the work timeline** (1.1.136) | **No student-side transcript download.** The export is the teacher's |
| **Video** | — | Not supported, and not worth building. Video belongs wherever the student keeps it |
| **Learning goals** | Teacher-authored concept map per activity. `ConceptNode.level` is the stx A/B/C tag. Class-level concept graph (1.1.121, shipped) | **Goals are per activity.** There is no year-level list of goals (e.g. the Fysik A/B læreplan) that evidence from many activities points at |
| **Judgement of where the student is** | [1.1.144 concept assessment](design/aipla/v2.1.0-extension/concept-assessment.md) (one judgement per concept, teacher override; student sees only the encouraging three-state map; **prod gated on JB**). [1.1.148](design/aipla/v1.1.0-feedback/assessment-transparency-and-override.md) append-only researcher review. MAPS/SAAR rubrics | All of it is the **tutor's** judgement. JB's design wants the **student's** argument plus the **teacher's** judgement |
| **Self-assessment / reflection prompts** | [1.1.78 question-set element](design/aipla/v1.1.0-feedback/question-set-element.md) is designed and carries self-assessment | **Not built**; pushed behind the data agreement |
| **"Portfolio download"** | A deferred SEQUENCE item since June (*"Portfolio download — small follow-up sprint after 1.1.6"*). [1.1.73](design/aipla/v1.1.0-feedback/student-writing-element.md) named itself as its *"first concrete content"* | **Never scheduled.** Today there would be little to put in it beyond writing |

## The hard part: a year grade is individual, and AIPLA students are anonymous groups

This is the constraint the whole proposal runs into, the same one that
[longitudinal-concept-evidence](design/aipla/v1.1.0-feedback/longitudinal-concept-evidence.md)
hit in August:

- **ADR-001: students are anonymous group codes**, often shared by 2–4 students.
  The evidence AIPLA holds is **group** evidence. A year grade is per student.
- **Codes do not live a year by default.** The default TTL is 30 days. The backend
  accepts up to 365 (`ttl_days`, `auth/group_routes.py`), but the teacher-facing
  choice ([1.1.10 teacher-choice-ttl](design/aipla/v1.1.0-feedback/teacher-choice-ttl.md))
  is **not built**. That was deliberate: longer-lived data should be a per-code
  decision, on privacy grounds.
- **Names stay in the teacher's browser** (1.1.137). Storing a code→student map
  server-side needs JB, a DPIA decision and an ADR-001 revision, and CI enforces
  it (`make check-student-identity`).
- **Option 1 (class-level only) is what the pilot actually runs on.** Nobody chose
  Option 2 (pseudonymous linkage) before 2026-08-14, so this year's data cannot be
  linked per student after the fact.

So there are three ways to build a portfolio, in increasing order of what they
cost:

1. **The student holds the portfolio; AIPLA hands over the pieces.** After each
   activity the student downloads their evidence (writing, diagrams, a transcript,
   a sim record) and keeps it where the school already keeps student work
   (Lectio, the school's M365/Google drive, or a folder). AIPLA stores nothing
   longer and learns no identity. **Compatible with ADR-001 and the current consent
   as-is.** Cost: the deferred portfolio-download item, plus a student transcript
   export. Weakness: friction, and group work is still group work.
2. **One code per student, with a school-year TTL.** Build 1.1.10. The teacher
   keeps the names in the browser as today. AIPLA holds a pseudonymous
   per-student record for a year. **This is Option 2 under another name:** it
   changes what is consented to and the retention, so it is JB's and a DPIA's to
   decide, not ours.
3. **Named student accounts.** This is the identity work
   ([1.1.159](design/aipla/v2.1.0-extension/identity/protocol-first-identity.md)).
   It is shell work, and the extension does not fund it.

**Recommendation: design around 1.** It is the only option that starts without a
legal gate. It matches JB's framing, since a portfolio exam would have the
*student* collect and present evidence. It also keeps the year grade's evidence
out of AIPLA's research store, which is a cleaner position for a research
platform to be in.

## A principle worth keeping: nothing is evidence until the student selects it

JB's sharpest point is that students hide struggle when they think it is graded.
AIPLA is a practice space today: the student sees an encouraging map, and the
tutor's graded judgement (1.1.144) is hidden from them. **If tutor judgements or
raw logs ever fed the year grade, the practice space would quietly become a test
space**, and the logs would start measuring strategic behaviour rather than
learning. That would damage the research data as well as the pedagogy.

Selection by the student is what keeps the two apart, so we suggest it as a
**hard rule**:

- The **tutor's hidden assessment never reaches a grade**. It stays a
  formative/research instrument, as 1.1.144 already intends.
- **The teacher sees only what the student chose to submit** for the argument,
  not the full log.
- Showing a struggle and how it was overcome **counts in the student's favour** in
  the argument. That is a rubric decision for JB, but the platform can make the
  "before → after" easy to show (e.g. an early wrong prediction next to a later
  correct one).

That makes the research question testable: **does an explicitly unassessed
practice space, with student-selected evidence, change help-seeking?** The logs
already carry what would be needed (turn counts, help requests, checkpoint
history), at group and class level, so Option 1 is enough.

## What the platform could do, smallest first

None of this is scheduled. The estimates are rough guesses to size the
conversation, not plans.

1. **Zero build: an "argument" activity.** At a checkpoint the teacher sets an
   activity with a writing element and photo upload, and puts the year's learning
   goals in the concept map. A tutor framed as a **coach for the argument** (it
   asks *"what shows that?"*, *"where were you before?"*, and never grades) helps
   the student build the case from evidence they paste or upload. Everything it
   needs exists today. **This is the cheapest way to find out whether the practice
   works**, and it could be tried with one teacher in the spring trials.
2. **Student-side export ("portfolio download"), ~2–3d.** One button at the end of
   an activity: writing, the student's diagrams, the transcript and the sim record,
   as one file (PDF or a zip) the student keeps. This revives the deferred item,
   and it is useful even if the portfolio idea goes no further: students can
   take their work with them.
3. **A year-level goals list, ~2–4d.** Learning goals the teacher sets once per
   class (seeded from the læreplan), which activity concept-map nodes point at. It
   is the missing piece for *"where am I against the goals"*. It overlaps with the
   cross-activity concept graph that has been asked for twice
   ([notes-2026-09-16](notes-2026-09-16.md)) and is parked as post-pilot.
4. **Self-assessment at checkpoints:** this is [1.1.78](design/aipla/v1.1.0-feedback/question-set-element.md),
   already designed. Portfolio checkpoints are a reason to build it.
5. **Per-student, year-long storage (options 2 and 3 above).** Only if JB and a
   DPIA decide it, and not this extension.

Items 1 and 4 are the discipline layer the extension funds. Item 2 is small and
has been waiting since June. Item 3 is the one that needs a design doc first.

## Use of the school visits

The five school visits and JB's teacher talks (from ~26 Nov) are the obvious
place to test this cheaply, **before anything is built**:

- Add one or two questions to the teacher interviews: *how do you give the year
  grade today, what counts as evidence, would you accept a student-selected
  portfolio as the basis, and where would it live (Lectio? something else)?*
- Ask whether students on AIPLA usually work **alone or in groups**. That decides
  how much the group-code constraint matters in practice.

## Questions for the discussion with JB

1. **In or out of scope for AIPLA?** Our read is in, as the unfunded "assessment
   evidence" candidate reframed. It needs a decision on how many of the ~11
   unallocated days it gets, or what it displaces in D.
2. **Where does the portfolio live?** With the student or the school (option 1), or
   in AIPLA (options 2/3, consent and DPIA)?
3. **Is the tutor's judgement allowed anywhere near the grade?** We suggest a firm
   no.
4. **Which learning goals?** Which læreplan list, at what granularity, and who
   maintains it?
5. **Individual or group?** If the evidence is group work, how does the student's
   argument handle it?
6. **Is it a research strand?** E.g. a paper on student-selected AI-era evidence
   for the year grade, with the practice/test-space help-seeking question above.
   Who on the programme would own it (JB? AR?)
7. **Timing.** Would a spring 2027 trial of the zero-build "argument activity"
   with one teacher be useful input to the expert group's portfolio-exam
   discussion?

## Related

- [plan-2026-09-to-2027-04.md §D](design/aipla/v2.1.0-extension/plan-2026-09-to-2027-04.md) — the unfunded "assessment evidence" candidate
- [longitudinal-concept-evidence.md](design/aipla/v1.1.0-feedback/longitudinal-concept-evidence.md) — the identity options and the authority question
- [concept-assessment.md](design/aipla/v2.1.0-extension/concept-assessment.md) — 1.1.144, the tutor's per-concept judgement (prod gated on JB)
- [question-set-element.md](design/aipla/v1.1.0-feedback/question-set-element.md) — 1.1.78, self-assessment
- [student-writing-element.md](design/aipla/v1.1.0-feedback/student-writing-element.md) — 1.1.73, export and the portfolio-download pointer
- [teacher-choice-ttl.md](design/aipla/v1.1.0-feedback/teacher-choice-ttl.md) — 1.1.10, year-long codes (not built)
- [notes-2026-11-05.md](notes-2026-11-05.md) — the school visits and the photo-upload problem
