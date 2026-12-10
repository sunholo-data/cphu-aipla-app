# The research survey and consent instrument

**Status**: **BLOCKED 2026-12-10, waiting for the instrument** — **1.1.178**. Nothing here is buildable until M has the consent form and survey and D1 below is decided. **Not for the mission loop yet**
**Last Updated**: 2026-12-10
**Priority**: P2, research-gated
**Estimated**: unknown until the instrument arrives. Hosting it outside AIPLA (D1 = b) costs about nothing in code
**Scope**: to be decided by D1. If AIPLA hosts it: a survey element or page, its storage, the class's consent record, the researcher export
**Dependencies**: [1.1.166 tutor-comparison-view](tutor-comparison-view.md) (its *Data access, consent and the master's student* section: the platform records no per-class consent for research use, and it plans a per-class study tag, M4b) · ADR-001 anonymous groups (in the [scoping snapshot](../_scoping-snapshot/architecture.qmd)) · the student-identity guard (`make check-student-identity`) · [group-talk-to-tutor](group-talk-to-tutor.md) (recording, if groups discuss the results aloud)
**Source**: [notes-2026-11-19.md](../../../notes-2026-11-19.md), *Survey, consent and assessment*, actions 7–9.

## What was asked (19 Nov 2026)

- A **consent form and survey questions** are coming, built on OpenStax material
  (not Danish STX A). One example item: *"how often do you use AI for
  homework?"*. **We will get a copy.**
- The researchers want to use **the provided source's own rules for how answers
  are scored**, and **students must not see how the score is calculated**.
- **Groups could discuss their survey results**, with an audio recording.
- Form questions are practical and quick to process, but **we worry about
  bias**: run the questions through the framework to check them.
- Two remarks not yet understood: *"we represent not just teachers and
  students"* and *"strong assessment / weak self-assessment"*. Ask before
  designing anything that depends on them.

## Decisions needed before any design

- **D1. Does AIPLA host the survey?** (a) in AIPLA, so results can be joined to a
  class's sessions and tutor arm (this is what makes it an *outcome* for the
  tutor comparison, 1.1.166) · (b) an external form tool, joined later by class
  or group code. (b) costs nothing to build; (a) needs consent and storage
  decided first.
- **D2. Who consents, and is it per class?** The platform records only the
  teacher's recording attestation today. JB, with the data agreement and DPIA.
- **D3. Is a response linked to a group code?** Anything that links answers to a
  person reopens ADR-001. A group code may be enough; a student's name never is
  (the student-identity guard fails the build on one).
- **D4. Is the bias check a one-off review or a tool?** "Run the questions
  through the framework" could mean M runs them once through a model with the
  survey's own guidance, or a researcher tool that does it for any instrument.

## Unblock by

1. M receives the consent form, survey and scoring source, and files them as
   private material (not in this repo).
2. JB answers D2 and D3.
3. M decides D1 and D4, and asks what the two unclear remarks meant.
4. Then: replace this doc's status with PROPOSED and write milestones.
