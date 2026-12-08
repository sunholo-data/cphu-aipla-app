# Meeting prep: week 44 (written 2026-10-29)

**Covers 2026-10-19 → 2026-10-28.** Since the 22 Oct meeting
([notes-2026-10-22.md](notes-2026-10-22.md)). Sources: `git log` (59 commits,
tags v0.1.97 → v0.1.105), `make deploy-status`, and prod BigQuery
`chat_logs.chat_turns` plus Cloud Logging, all read on 2026-10-29. Student
text is paraphrased here, not quoted.

## The short version

1. **Most of what was asked for on 22 Oct is built, but none of it is on prod.**
   Prod is still on **v0.1.99** (22 Oct). Test is on **v0.1.105**, and dev is about
   30 commits further on. Prod is deliberately held while the security review runs
   (see [Decisions](#decisions-needed)).
2. **Two real class uses are in the logs**, on 20 and 26 Oct. The 20 Oct one
   reproduces the maths error that motivated the calculator tool. The 26 Oct one
   (the neutron diagnostic) mostly worked, but a student who asked for clarification
   got stuck in a deflection loop.
3. **Off-Google has started for real:** UCloud AI (SDU, Denmark) is wired in as a
   model provider, and the identity/auth plan is written (auth first). The legal
   questions for the DPA are still the critical path.

## What's live where

| Env | Version | What's in it that the env below doesn't have |
|---|---|---|
| **prod** | v0.1.99 (22 Oct) | Tutor variants and avatars (v0.1.97), Danish copy from SCP's language review (v0.1.98), security patch (v0.1.99) |
| **test** | v0.1.105 (26 Oct) | Lesson openings (1.1.153), the ADK 2 upgrade, the calculator tool M1–M3 (1.1.152), the kettle/sim de-flooding (1.1.155), a Spend-per-lesson-day panel, guide corpus seeding |
| **dev** | `dev` HEAD | The lesson overview for teachers (1.1.139), compare one element across groups (1.1.99 M1), smart-tier escalation (1.1.142), teaching-precedence (1.1.141), the UCloud AI provider, the LLM router, per-tool-call log rows, the `show_calculation` card, four new base tutors |

## What we worked on

### A. The 22 Oct classroom feedback: 7 design docs, 3 built

| Asked on 22 Oct | Doc | State |
|---|---|---|
| Maths errors / prose instead of equations / which tools get called | 1.1.152 verifiable maths tool | **Built.** Has a units-aware `calculate` tool, equation-first replies, a `show_calculation` card that holds back the final value on a "hold" tutor, and one log row per tool call. Verified on dev. Up to M3 is on test; M1b and the card are on dev. Prod needs a `tf-apply` for the logging columns |
| "What do I do?": the tutor introducing itself, teacher agency, a customisable prompt drop-down | 1.1.153 lesson opening | **Built (M1–M5), on test.** The teacher writes the opening text and starter prompts, and a default is built from the activity when they don't. The tutor introduces itself in one line. The teacher guide is drafted |
| The kettle sending too many settings / the report missing time / "parameters explored" incomplete | 1.1.155 sim context and class report | **M1–M3 built, on test.** Trust cards only appear for labelled events. The kettle declares what it records, and the tutor keeps every reading |
| The stream arriving as one blob / too many notifications / sims too fast | 1.1.154 pacing | Designed, not started |
| The tutor "pointing a finger" | 1.1.156 | Designed, not started |
| Pedagogy gates in the sim guide | 1.1.157 | Proposed |
| Google DPA blocking / running off Google | 1.1.158 hosting decision doc | **Open.** Eight legal questions are drafted. The first concrete step is built: **UCloud AI (SDU, Denmark)** as an OpenAI-compatible provider, plus **one router for every non-agent model call**, so the provider for each purpose is chosen in config. A CI guard stops new calls that bypass it |

### B. Identity: 1.1.159 (written 27 Oct)

Protocol-first identity umbrella. M365 schools can't sign in with Google, and the
password fallback lands in spam. Decided by M on 27 Oct: **auth first**, as the
first step off Google. The plan is Better Auth (if a ~2–3 day spike passes) on
serverless Postgres (Scaleway, EU), with the issuer at `auth.aipla.ku.dk`. Students
stay on anonymous codes. A Firebase Microsoft-provider stopgap would take ~1–2 days.
**The critical path is non-engineering: STIL registration and the KU DNS request.**
Auth-first does **not** unblock the student-data DPA.

### C. Teachers

- **Lesson overview (1.1.139 M0–M3).** "Lessons" is now the first Insights tab. The
  class page leads with its latest lesson, and there is an after-lesson review and a
  before-lesson concept nudge. Answers "reports per group are too much" (29 Sep).
- **Compare one element across all groups (1.1.99 M1):** for example, every group's
  table side by side.
- **Spend per lesson day** on the class Spend panel.
- **Sim workshop:** a big "New simulation" button, and the feature can now be
  switched on per teacher from the CLI.

### D. Tutors and teaching approaches

- Three framework variants for researchers to choose between, and eight new avatars,
  with base tutors for four of them.
- **1.1.141:** the prompt now states which instruction decides *how to teach*
  (activity vs approach). There is an authoring-time lint for conflicts, and session
  selection for re-measuring is dry-run ready.
- **1.1.129 M0:** the explain-on-second-ask policy now belongs to the approach.
  **The values still need JB/AR**, and the 26 Oct logs below show why it matters.
- **1.1.142 M3/M4:** image turns and opted-in activities escalate to the smarter
  model. The cost view shows the smart-tier share, and each log row says why it
  escalated.
- Every approach controls sims at "restrict" level (1.1.133).

### E. Platform and maintenance

- **ADK 2 migration** (v0.1.102–104), with three regressions found and fixed on test:
  browser writes, null state patches, and the sim tool schema.
- **Security:** patched runtime dependencies (v0.1.99). After that: filelock CVEs,
  body-parser, undici, Zod, and a CA trust-store fix covering gRPC's bundled roots.
  **A security-only prod candidate based on v0.1.99 (still ADK 1.x) is prepared and
  held for review.**
- CI guard: no backend model may store a student's name (1.1.137).
- Service-worker fix: a failed page load shows the offline page, never a stale app
  page (1.1.138).
- Bug: the insights 60 s cache only hit within one wall-clock second. Fixed.
- The guide corpus is now seeded as the platform, not as a test teacher, and the
  guide PDFs were reprinted from prod.

## What the logs show (prod, 19–28 Oct)

The volume was small: **308 chat rows**, 142 of them student turns. Every turn ran on
`gemini-3.5-flash-lite`, with a median first-response latency of about 1 s.
Test had only smoke traffic.

### 20 Oct: "Fysik C – Energi", two sim activities (v0.1.98)

- **Activities:** *Effekt og nyttevirkning med simulering* (Elkedel/kettle) and
  *Termisk og kemisk energi med simulering* (Faseovergange).
- **Who used it:** two groups worked properly, from 17:33 to 18:04, with 22 and 36
  turns. Two more groups opened the activity and never wrote. The timing (after
  school) and the tutor switching from *henrik* (authentic-dialogue) to *amina*
  (Toulmin) at ~17:34 suggest **teachers or researchers trying it, not a lesson.
  Please confirm.** This is probably the session behind the 22 Oct notes.
- **The maths error, in the wild.** In the phase-change activity, the tutor
  invented a per-degree figure of ~1 542 J. The student's own numbers give ~417 J.
  It then steered the student to a ratio of 22, praised it as fitting "much better",
  and only conceded when the student corrected it themselves. The tutor then called
  it "a quick mental calculation". This is exactly the case the `calculate` tool
  (1.1.152) is for, and **that tool is not on prod yet.**
- In the kettle activity the tutor was good. It used the student's actual sim
  readings, wrote equations in LaTeX, caught a unit error, and worked out an
  efficiency of 86 %. That figure is correct, but it did the arithmetic itself when
  the student asked it to.
- **Sycophancy at the end.** Rough guesses (a 10 % share, 85 % of bonds remaining)
  were called "fully correct". The tutor also quietly swapped the student's measured
  210 kJ for the textbook 226 kJ.
- A student who said they couldn't be bothered got the summary written for them.
  Worth a word with JB about whether that is right.

### 26 Oct: "De Empirisk Eksperimentelle Videnskaber (E2026)" (v0.1.99)

- **Activity:** *Hvad ved du om neutroner*, a diagnostic run with the custom
  diSessa approach. The participants appear to be teacher students: the tutor asks
  them to explain a neutron to "an 8th grade, or a class you teach", and asks about
  their subjects.
- **Who used it:** seven groups over the whole day (08:29–19:21), so it was
  asynchronous or homework, not one lesson. **Five finished** all three areas plus
  the 1–4 self-rating. The two 08:30 sessions open with the same sentence and stop
  at question 3, so they are **probably the teacher testing**. The teacher also used
  "Try as student" 4 times (`preview-` codes), and another class
  (*Fysik C – 1.x 2026*) previewed the same activity.
- **Worked:** the tutor followed the three-area structure consistently, stayed
  neutral, and wrote a fair summary of each student's ideas.
- **Didn't work: the deflection loop.** One student asked whether their answer was
  nonsense, then said they didn't understand the tutor's question. The tutor
  answered **"Det kommer vi ind på i forløbet" five times**. It repeated a question
  it would not rephrase, which wasn't a clear question in the first place. It ended
  with the student asking whether the tutor itself knew the answers. Withholding
  answers is right for a diagnostic. **Refusing to rephrase its own question is not.**
  This is input for the 1.1.129 values.
- **Self-rating data quality.** Several students gave one number for three areas,
  and the tutor accepted it. One needed four turns to get the three numbers. If
  these ratings are research data, they need a fixed format, perhaps a small form
  element rather than chat.
- **Danish quality.** There are recurring typos in tutor output
  (*sikkerheid* ×3, *partikkel*, *laverinde*, *kerneklasser*). This is flash-lite's
  Danish, and is relevant to the smarter-model and UCloud decisions.
- **27 Oct:** the teacher asked the analytics chat for an overview of the groups'
  answers. It reported **7 groups / 114 messages**, which counts the teacher's own two
  test sessions. Test sessions on real codes pollute class analytics. "Try as
  student" avoids that, and teachers should be told so.

### Errors (prod, since 19 Oct)

Nothing affected a student turn. There was **one model stall on 23 Oct**: a
3.8-flash turn produced nothing for 600 s before failing. It was in an authoring/sim
session, not a student one, but 600 s is a long wait for anyone. The 504s are
scanners hitting the bare IP (`/socket.io`, `/ws`). About 130
`NoFallbackError` lines on `/project/[...slug]` on 21 Oct are probably a crawler
hitting unknown paths. That is unverified; worth checking they return 404, not 500.

## Decisions needed

1. **Prod release.** There are two options:
   - **(a)** Ship the held **security-only candidate** (v0.1.99 + patches, ADK 1.x)
     now.
   - **(b)** Promote **v0.1.105+**, which brings ADK 2, lesson openings, the
     calculator and the sim de-flooding.

   Whichever we choose, prod also needs `make tf-apply ENV=prod` for the tool-call
   logging, and the promote must happen **outside school hours** (the week 42
   exception ended 19 Oct). **When is the next real lesson?** That is the deadline
   for the calculator.
2. **1.1.129 explain policy values (JB/AR).** After 26 Oct, at minimum: the tutor
   may always rephrase **its own** question, and must not answer "we'll cover that
   later" twice in a row.
3. **Self-rating as research data:** keep it in chat, or add a structured element?
4. **Legal / DPA (1.1.158).** Have the eight questions gone to legal? Who owns them,
   and by when?
5. **Identity (1.1.159).** Who files the **STIL registration** and the **KU DNS
   request** for `auth.aipla.ku.dk`? Do we do the ~1–2 day Microsoft stopgap for M365
   teachers now?
6. **Next build priority**, given ~2.5 days a week: 1.1.154 pacing, 1.1.156 pointing,
   1.1.143 local-model test (now unblocked by the UCloud provider), or 1.1.144
   concept assessment.

## Still open from 22 Oct

- Which class, env and version the 22 Oct feedback session was on (probably prod,
  20 Oct, v0.1.98; see above).
- The November school visit: date, school, and whether the epistemic-orientation
  questions are asked in the platform or separately.
- The teacher training date (Christmas or January), and whether "100 hrs afterwards"
  is per teacher or in total.
- A written manual: ask the teachers what the guides don't give them.
- Who mentioned steering vectors, and who presented the Infomap cluster map.
