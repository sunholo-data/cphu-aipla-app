# A readability hint for the text students read in an activity

**Status**: **PROPOSED 2026-12-08** — **1.1.169**. Nothing built
**Priority**: **P3**. Small and deterministic. Teachers in the 5 Nov workshop found the Bohr activity's instructions "a bit confusing" and asked for help making instructions clearer. It is advice for the author, not a fix for a broken feature
**Estimated**: **~0.75–0.9d** (M0 read-only, M runs ~0.1d, optional · M1 the scorer + tests ~0.4d · M2 the hint in the editor and wizard + copy ~0.3d · M3 browser check ~0.1d)
**Scope**: Frontend only. A new `frontend/src/lib/readability.ts` (pure functions), `frontend/src/lib/builderHints.ts` (two new hint kinds, one shared collector), `components/teacher/BuilderHints.tsx`, `components/teacher/ActivityBuilderBody.tsx`, `components/teacher/activity-wizard/ReviewStep.tsx`, `messages/{da,en}/teacher-hints.json`. No backend, no model call, no route, no stored field
**Dependencies**: [1.1.151 seminar-log-follow-ups](../v1.1.0-feedback/seminar-log-follow-ups.md) (**shipped**, in `v0.1.118`: the builder-hint box this adds to) · [1.1.153 lesson-opening](../v1.1.0-feedback/lesson-opening-what-do-i-do.md) (**shipped**: `studentOpening` and starter prompts, two of the scored fields) · [1.1.108 content-localisation](../v1.1.0-feedback/content-localisation.md) (copy in `messages/`, language from `activity.language`) · [1.1.157 sim-guide-pedagogy-gates](../v1.1.0-feedback/sim-guide-pedagogy-gates.md) (proposed; owns text *inside* a sim, which this cannot see)
**Source**: [notes-2026-11-05.md](../../../notes-2026-11-05.md): *"The instructions were a bit confusing. Shall we have suggestions for making instructions clearer (reading level etc.)?"*, and its priorities table item 6: *"Instruction readability hint (LIX) in the activity builder ~0.5–1d — small, deterministic"*
**Created**: 2026-12-08 · **Last Updated**: 2026-12-08

## The problem

Nothing in the builder looks at how hard the students' text is to read. A
teacher writes the opening, a note with the procedure, checklist steps and
writing tasks. Students read them while working a sim, in a second language for
some, at 16–19. Long sentences and stacked compound words are the usual cause of
"what do I do?".

## What already exists, and the pattern to follow

- **The 1.1.151 builder hints are the pattern.** `lib/builderHints.ts` holds
  pure, deterministic checks: no model call, never blocking
  (`frontend/src/lib/builderHints.ts:1-5`). `BuilderHints` renders them in one
  amber "Worth checking" box (`components/teacher/BuilderHints.tsx:12-48`). It
  is mounted in the editor (`ActivityBuilderBody.tsx:182`) and in the wizard's
  last step (`activity-wizard/ReviewStep.tsx:299`). Copy lives in
  `messages/{da,en}/teacher-hints.json` (`BuilderHints`). Tests in
  `frontend/src/lib/__tests__/builderHints.test.ts`.
- **The teaching-goal lint is not the pattern.** The brief named it, but it is a
  server-side **model** call (`backend/analytics/teaching_goal_lint.py`; the
  client only calls the route, `frontend/src/lib/teachingGoalLint.ts:64-80`).
  It also reads the teaching goal, which students never see. Its UI shape (a
  non-blocking amber warning) is the same as the builder hints, so nothing is
  lost by following 1.1.151 instead.
- ⚠️ **The two hint collectors are copies.** `collectBuilderHints`
  (`ActivityBuilderBody.tsx:359-371`) and `draftHints` (`ReviewStep.tsx:51-62`)
  are line-for-line the same. A hint added to one and not the other reaches
  only one surface. M2 moves them into one exported function first.
- **1.1.86 activity-builder ergonomics** (Planned) has no readability item. Its
  item 11 (an equation editor in the note) means notes will carry more LaTeX,
  which the scorer must strip (below). No other overlap.

## Which fields are scored

Only text a **student reads**. Each was checked where it is rendered:

| Field (builder state) | Where the student sees it |
|---|---|
| `studentOpening` | the "How to get started" panel, as Markdown (`components/chat/PinnedWelcome.tsx:134-137`) |
| `starterPrompts` | buttons in the same panel (`PinnedWelcome.tsx:52-53`) |
| `checklist[].label` | the checklist (`components/workspace/ProgressChecklist.tsx:260`) |
| `note.body` | the note, as Markdown (`components/workspace/WorkbenchNote.tsx:38`) |
| `writing[].prompt`, `writing[].placeholder` | the writing task (`components/workspace/WorkbenchWriting.tsx:387`, `:401`) |
| `solution.prompt` | the solution task (`components/workspace/SolutionElementMount.tsx:56`) |
| `document.prompt` | the document task (`components/workspace/DocumentElementMount.tsx:37`) |

State names from `useActivityBuilder.ts:102-103`, `:128`, `:144-150`.

**Not scored:** `teachingGoal` and `tutorNotes` (tutor-facing; 1.1.153 F1
verified the goal reaches no student surface); titles, table and column labels,
calculator inputs, concept-map labels (fragments and terms, not sentences; they
would drag the score down and say nothing); the default opening (platform copy);
text inside a sim. ⚠️ **The Bohr sim was most likely teacher-authored in the Sim
workshop** (notes, "Checked against the repo"). If its confusing instructions
lived inside the sim, this hint never sees them. That belongs to 1.1.157.

## The measure

### LIX for Danish

LIX = words ÷ sentences + 100 × long words ÷ words, where a long word has more
than six letters (Björnsson, 1968). It is the standard Danish readability index,
it needs no dictionary and no syllable counting, and its two parts are the two
things a teacher can change: **shorter sentences, fewer long words.**

The commonly quoted Danish scale (from memory, not checked against a source in
this repo; JB to confirm):

| LIX | Reads as |
|---|---|
| under 25 | very easy (children's books) |
| 25–34 | easy |
| 35–44 | medium (newspapers) |
| 45–54 | hard (non-fiction) |
| 55 and over | very hard (academic) |

### Is LIX valid for English? Partly, and here is the honest version

LIX was designed as language-neutral and has been used on English (Anderson's
1983 "Lix and Rix" adaptation; cited from memory). But its *bands* are Danish
and Swedish. Danish writes compounds as one word (*svingningstiden*, *energi­bevarelse*),
English writes them apart, so **the same difficulty scores lower in English**.
Danish bands applied to English text therefore **under-warn**. For an advisory
hint that is the safe direction: fewer false alarms, never a false "this is
fine" that blocks anything.

**A second measure.** Flesch–Kincaid is the usual English index, but it needs
syllable counts. Heuristic syllable counters are wrong often enough on physics
words and units, and it would be a second number meaning something different per
language. **Recommendation: do not build it in v1.** Use the measure that is
language-neutral and actionable on its own, **sentence length**: a sentence over
25 words is flagged in either language, with its first words quoted. That is the
hint a teacher acts on anyway.

### Thresholds for upper-secondary students

Instructions are read *while working*, so they should be easier than the
textbook. Physics text carries long terms students must learn, which pushes LIX
up by itself. So:

- **LIX hint at 45 or more** ("hard") on all scored text together, and only when
  that text has **at least 40 words**. Below 40 words LIX swings on one word, so
  no score is shown.
- **Long-sentence hint at more than 25 words**, per sentence, any length of text.
- At most **three** readability lines in the box: the LIX line and the two
  longest sentences. The box must not turn into an essay (ui-simplify).

All three numbers are constants in one place, for Open decision 1.

### Turning activity text into words and sentences

- Strip Markdown markers (headings, `*`, `_`, backticks, `>`, list bullets),
  keep link text, drop images and URLs.
- Drop LaTeX (`$…$`, `$$…$$`).
- A word is a whitespace token with at least one letter and no digit. Numbers
  are not words. `m/s` is one short word.
- A long word has more than six letters (`\p{L}`, so æ, ø, å count).
- A sentence ends at `.`, `!`, `?` or `:`, **except** a `.` between digits
  (`9.82`) or after a short list of abbreviations (`fx`, `f.eks`, `bl.a`, `dvs`,
  `osv`, `ca`, `e.g`, `i.e`, `etc`). Every checklist label, starter prompt and
  list item is its own sentence even without a full stop.
- Write any Danish letters in the abbreviation list as escapes, as
  `builderHints.ts:64` does. `lib/` is outside the `make check-i18n` gate
  (`scripts/check-i18n-literals.sh:25-28`), so this is for consistency, not
  to pass it.

The language comes from `activity.language` (`b.language`), the students'
language. The hint's copy follows the teacher's own DA | EN choice, via `useT`.

## Where the hint appears

One more kind in the existing box, in both places it already renders:
the editor (`ActivityBuilderBody.tsx:182`) and the wizard's "Check and start"
step (`ReviewStep.tsx:299`). It recomputes on every edit (it is cheap: string
work on a few thousand characters), so it also fires after a co-pilot draft is
applied. No new section, no always-on score row.

Two `BuilderHint` kinds in `lib/builderHints.ts`:

```ts
| { kind: "hardToRead"; lix: number; band: "hard" | "veryHard" }
| { kind: "longSentence"; where: ReadabilityField; words: number; start: string }
```

Copy, in `messages/{da,en}/teacher-hints.json`:

> en: *The text students read scores LIX {lix} (hard). Shorter sentences and fewer long words are easier to follow while they work.*
> da: *Den tekst, eleverne læser, har LIX {lix} (svær). Kortere sætninger og færre lange ord er lettere at følge, mens de arbejder.*
>
> en: *{where} has a sentence of {words} words: "{start}…". Could it be two?*
> da: *{where} har en sætning på {words} ord: "{start}…". Kan den deles i to?*

`{where}` names the field the way the builder does: *Students see first*, *the
note*, *checklist step 3*, *the writing task "{title}"*, *starter question 2*.

## Milestones

### M0 — read-only, for M (optional, ~0.1d)

Pull the Bohr activity's student-facing text to see where the confusing
instructions lived: `aiplatform activity list --class <class id>` as the owning
teacher (a GET, `cli/aiplatform/commands/activity.py:70-77`). Check whether the
text is in the activity's fields or inside the sim. If inside the sim, say so in
1.1.157 and keep this doc as is. If it is in the fields, paste a paraphrase (not
the teacher's text) as a test fixture with the score M1 gives it.

### M1 — the scorer (~0.4d)

`lib/readability.ts`: `studentText(builder)` returns the scored fields with
their `where`; `lix(text)` returns words, sentences, long words and LIX (or
`null` under 40 words); `readabilityHints(fields)` returns the hints, capped at
three.

### M2 — the hint (~0.3d)

Move `collectBuilderHints` / `draftHints` into one `builderHintsFor(b)` in
`lib/builderHints.ts`, add `readabilityHints`, add the two cases to
`BuilderHints.tsx` and the copy in both languages.

### M3 — check it in a browser (~0.1d)

Write a long note on dev, see the hint in the editor and the wizard, shorten it,
see it go. If a how-to guide describes the hint box, `make guide-staleness` will
say so.

## Tests

- `frontend/src/lib/__tests__/readability.test.ts`, hand-computed:
  *"Mål svingningstiden. Skriv resultatet i tabellen."* = 6 words, 2 sentences,
  3 long words → LIX 3 + 50 = **53**. Fixtures with Danish letters use `\u`
  escapes.
- Boundaries: `9.82` and `f.eks.` do not end a sentence; a Markdown list gives
  one sentence per item; `$E = hf$` and a URL add no words; a heading line is
  dropped.
- 39 words gives no LIX; 40 does. LIX 44 gives no hint; 45 does. A 25-word
  sentence passes; 26 is flagged. Three lines at most.
- English text is scored the same way.
- `builderHints.test.ts`: the shared collector returns the same hints for the
  editor and the wizard (the duplication this removes).
- Component: `ActivityBuilderBody.test.tsx` shows the hint for a hard note and
  not for an easy one; the same for `ReviewStep`.
- `make check-i18n`, `npm run quality:check`.

## Out of scope

- A model rewriting the text. The co-pilot can already rewrite on request.
- Scoring the tutor's replies.
- Text inside sims (1.1.157).
- A Python twin for the co-pilot to check its own drafts. The hint fires after
  any draft is applied, which covers the need.

## Part 2 — the tutor's own replies (added 2026-12-08)

M asked the same day whether a reading score could peg the tutor's replies,
which are too long. That is designed in
[1.1.171 tutor-prompt-coherence](tutor-prompt-coherence.md), §4 *Verbosity*.
Two lines in *Out of scope* above are now taken on there, and nothing in this
doc changes:

- **Scoring the tutor's replies** is 1.1.171 M4 (measure every reply) and M8
  (show it per approach in the comparison view).
- **A Python twin** of `lix()` is 1.1.171's `backend/analytics/readability.py`.
  It uses the same text rules as this doc. Both test suites read **one set of
  test vectors**; whichever doc ships first writes the file.

One difference to know: a single tutor reply is usually under the 40-word
floor here, so 1.1.171 computes LIX on a **pool** of replies (a session, an
arm), not per reply. It uses LIX as a measure, not as an instruction to the
model.

## Open decisions

| Question | Who decides | Options | Recommendation | What it blocks |
|---|---|---|---|---|
| 1. Thresholds | JB | LIX hint at (a) 40, (b) 45, (c) 50; long sentence at 20 / 25 / 30 words; minimum text 40 words | (b) 45 and 25 words. Physics terms push LIX up by themselves, so 40 would fire on almost every activity. Revisit after a month of use | nothing; constants can change after ship |
| 2. English measure | M + JB | (a) LIX with the Danish bands, knowing it under-warns; (b) add Flesch–Kincaid for English; (c) sentence length only for English | (a). The long-sentence hint does the real work in both languages; (b) adds a heuristic and a second meaning for "the score" | M1 |
| 3. Show a score all the time, or only a hint when there is something to say | M | (a) hint only; (b) a "Readability: LIX 38, medium" row in the summary block | (a). The builder was simplified on purpose (UI sweep 2026-11-12); a number with no action is noise | M2 |
| 4. Leave the activity's own physics terms (concept-map labels, column labels) out of the long-word count | JB | (a) no; (b) yes | (a) in v1. Students still have to read those words; and the threshold already allows for them | nothing |
| 5. Use the Bohr activity's text as a test fixture | M (with the author's consent) | (a) a paraphrase; (b) the real text; (c) neither | (a). It keeps the case without putting a teacher's work in the repo | M0 |
