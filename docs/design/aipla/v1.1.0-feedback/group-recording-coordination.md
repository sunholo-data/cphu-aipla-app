# Group recording coordination — one lesson, one recording

**Status**: Planned — **not built**; Q1 and Q2 decided 2026-12-08 (one device per group is the rule; duplicates are never deleted). Seen on prod in two lessons running (23 and 25 November 2026); see [Addendum 2026-12-08](#addendum-2026-12-08--november-evidence-and-the-code-today)
**Priority**: P1 — raised in urgency: since v0.1.118 the live tutor reads this transcript too (group-talk-to-tutor)
**Estimated**: ~1.5–2d (was ~1d; the plan below now has a device id on every segment, the readers, and dictation to respect)
**Scope**: Backend (a device id on each segment, a group-level lock, three transcript readers) + a small student-UI state
**Dependencies**: None. The single-device half shipped 2026-08-25. Builds beside [group-talk-to-tutor](../v2.1.0-extension/group-talk-to-tutor.md) (shipped v0.1.118) and talk-to-type during a recording (`049192d3`, v0.1.114)
**Created**: 2026-08-25
**Last Updated**: 2026-12-08

## Problem Statement

From M's 17 August notes:

> *"if all students in a groupId- press record on audio - debounce"*

There are two halves to this and only one is fixed.

**Fixed (2026-08-25).** One student hammering **Record** on one device built a
new `SegmentedRecorder` per press and overwrote `segRef`, orphaning the previous
one — already started, no longer referenced, so nothing could stop it. It kept
capturing and uploading for the rest of the lesson. Four presses, four
concurrent recorders. Guarded, with a regression test.

**Not fixed, and it is the half M actually described.** Three students in one
group each pressing Record on their own device produce **three parallel
recordings of the same lesson**. `upload_recording` accepts segments from any
device in the group and stores them under `(class_id, group_id, rec_id)`, then
queues each for background transcription. There is no "someone in this group is
already recording" lock anywhere.

## Why it matters more than duplication

- **Cost, twice over.** Every segment is stored in `research_audio` *and*
  transcribed by Gemini. Three devices is 3× both, for one lesson. The
  per-teacher spend cap exists precisely to stop surprises like this.
- **The transcript is worse, not just bigger.** Three overlapping captures of
  the same room, at different distances from whoever is speaking, interleaved by
  arrival time. That is a harder transcript to read than any one of them alone.
- **Research data integrity.** This is retained study data
  ([1.1.80](group-erasure-cascade.md)). "How many recordings does this group
  have" currently has no principled answer.
- **Nobody can see it happening.** A student pressing Record has no idea a
  groupmate already did. The failure is invisible at the moment it is created
  and only discoverable in the transcript afterwards.

## Design sketch

**The lock.** A group-scoped "recording in progress" record — plausibly a field
on the existing `group_sessions` doc rather than a new collection — holding the
device that owns it and a heartbeat. `upload_recording` accepts segments only
from the owning device; a second device starting is told the group is already
recording.

**Two candidate policies, and the choice is a product one:**

- **(a) First device wins.** Others see "Jeres gruppe optager allerede" and the
  button reflects it. Simple, and the common case is one phone on the desk.
- **(b) Explicit takeover.** A second device may claim the recording, ending the
  first. Useful if the owning phone runs out of battery mid-lesson — which, in a
  Danish classroom with student phones, is not hypothetical.

Recommendation is **(a) plus a takeover affordance**, because the failure mode
of (a) alone — the owning device dies and the group cannot record at all — is
worse than the failure it prevents.

**Staleness.** A device that closes its tab mid-recording must not hold the lock
forever. The heartbeat should expire; the existing group-pulse endpoint already
runs on a timer and is the natural carrier.

**Visibility.** Whatever the policy, every device in the group should show the
same recording state. The group already has a live-state channel (signals,
turn-revision bumps for trust cards) — this rides that rather than inventing one.

## Open Questions

1. **Does a teacher ever want per-device recordings deliberately?** Group work
   spread across a lab bench might genuinely want two capture points. If so the
   lock becomes a default rather than a rule, and the transcript needs a device
   dimension.
2. **What happens to recordings already made this way?** Prod has real
   recordings from the pilot; some may already be duplicated. Worth counting
   before deciding whether to reconcile.
3. **Does the lock belong to the device or the student?** Anonymous-group
   students share one synthetic uid, so "device" is the only distinguishable
   unit — the same reason the pulse endpoint already carries a `device` param.

## Related Documents

- [group-erasure-cascade.md](group-erasure-cascade.md) — recordings' erasure path, and the open question about whether any UI exposes it
- [cost-dashboard.md](cost-dashboard.md) — where duplicate transcription cost would surface
- `docs/notes-2026-08-17.md` — the source ask

## Addendum 2026-12-08 — November evidence, and the code today

### What happened on prod

From [notes-2026-11-23-session-feedback.md](../../../notes-2026-11-23-session-feedback.md),
read-only from BigQuery and Firestore `recordings`:

- **23 November.** 3 of 5 groups recorded. One group had **two devices recording at
  once for about 44 minutes**: two runs that each started at `seq=0`.
- **25 November.** All 9 groups recorded nearly the whole lesson. Group
  `ivory-valley-81` had **two devices recording for the whole lesson**: 129 minutes
  of audio over a 65-minute lesson, with 74 segment numbers stored twice.
- **A stored `durationMs` can be far longer than its audio.** One group's last
  segment says 246 minutes, but holds 0.6 MB, about 19 seconds. The device's clock
  ran while the laptop slept. **Researchers should use `sizeBytes`, not
  `durationMs`.** Segments are WAV, 16-bit, 16 kHz, mono (`lib/audioCapture.ts`),
  so seconds = (`sizeBytes` − 44) / 32,000, near enough.

So open question 2 has its first answer: **duplicate recordings are in the prod
research data**, at least for these two lessons. Nobody has counted the rest.

### What the code does today

Re-read on 2026-12-08:

- **`upload_recording` (`backend/protocols/recording_routes.py`) is unchanged.** It
  takes a segment from any device in the group and stores no device id. There is
  still no lock.
- **Three readers put a group's segments together, and two of them double up.**
  - `_transcript_for_group` (the student panel and the teacher's transcript) sorts
    by `(seq, createdAt)`. Two runs therefore **interleave**: A's segment 0, B's
    segment 0, A's segment 1, and so on. The same talk appears twice, out of order.
  - `reports/session_summary._voice_transcript_for_group` does the same, and its
    "minutes of audio" **adds up `durationMs`**. That double-counts two devices and
    takes in a slept laptop's clock.
  - `adk/group_talk_context.pick_segments` (group-talk-to-tutor, v0.1.118) is the
    only one that copes. Segments carry no device id, so it rebuilds each run from
    `seq` and timing and keeps one of two overlapping runs. Its docstring says the
    real fix is this doc.
- **Since v0.1.118 the tutor hears this transcript while the lesson runs** (an
  Accountable Talk tutor on a recording class). That is why the duplication now
  matters during the lesson, not only afterwards.
- **The lock has a pattern to copy.** `db/group_sessions.acquire_turn_lock` is a
  holder token with a TTL, which a stale holder loses. The pulse
  (`auth/group_routes.py`, `GET /api/auth/group/pulse`) already carries each tab's
  `device` token, every ~2.5 s while the tab is visible. 1.1.161 added
  `group_work/{code}`, a backend-only doc with one row per group. That is a better
  home for a group-wide lock than the per-activity `group_sessions` doc, because a
  recording belongs to the group, not to one activity.
- **Talk-to-type (`049192d3`, v0.1.114) changed the microphone rules.** On a device
  that is recording, dictation now reads the recording's own audio
  (`SegmentedRecorder.tap()`), and Record waits while dictation holds the mic. That
  is still per device. A second device that is refused the recording must still be
  able to dictate with its own mic. The 25 November lesson had **0** dictation calls
  because the mic button was disabled during any recording. The lock must not bring
  that back.

### The plan, updated

The design sketch above still holds: first device wins, with a takeover. Four
changes:

1. **M1 — a device id on every segment (~0.5d).** `LessonRecordingPanel` sends the
   same per-tab `device` token the pulse uses. `upload_recording` stores it. The
   three readers group by device, not by guessing from `seq`, and the summary's
   minutes come from `sizeBytes`. This ships alone and is worth it even before the
   lock, because it makes new data reliable. Old segments have no id, so keep the
   `pick_segments` heuristic as the fallback.
2. **M2 — the lock (~0.5–0.75d).** It lives on `group_work/{code}` and holds
   `recording_device` and a heartbeat. The pulse refreshes the heartbeat for the
   holder. It expires after about 60 s with no pulse, which matches 1.1.161's
   *page open* window. `upload_recording` refuses a segment from a device that does
   not hold the lock (409), **except** for a segment that was already being recorded
   when a takeover happened. That segment is kept, because audio is the research
   record. A takeover is an explicit claim that ends the old holder's run at its
   next upload.
3. **M3 — the student sees it (~0.25–0.5d).** The pulse returns `recording: none |
   this device | another device`. Another device shows *"Your group is already
   recording"* and *Take over*. DA and EN copy in `messages/`. Talk-to-type stays
   on, and opens its own mic on a device that is not recording.
4. **M4 — tests (~0.25d).** A real group token through the real dispatcher (the
   footgun rule). Two devices, one lock. A stale holder loses it. A takeover keeps
   the in-flight segment. Dictation still works on the device without the lock.
   The readers do not double up on a seeded two-device group.

### Decisions this now carries

> **Decided by M, 2026-12-08:** Q1 — **one device per group is the rule**, not a
> default a teacher can switch off. Q2 — **never delete** a duplicate recording:
> the readers pick one run per overlap now (option a), and a `duplicate_of` mark
> comes only if a study needs a clean count. Q3 stands as recommended.

- **Q1 (M, with JB):** does any teacher want two capture points on purpose? Nothing
  in November suggests it. Both cases look accidental. **Recommendation:** make the
  lock the rule, and revisit only if a teacher asks.
- **Q2 (M and JB, because it is research data):** what to do with the duplicates
  already stored. Options: (a) leave the rows and have the readers pick one run per
  overlap; (b) mark the extra run (`duplicate_of`) without deleting it; (c) delete
  the extra audio. **Recommendation: (a) now, (b) if a study needs a clean count.
  Not (c):** the recording is retained study data, and the "extra" run may be the
  clearer one.
- **Q3:** the lock belongs to the device, as before. Group students share one
  synthetic uid, so the device token is the only thing that tells them apart.

