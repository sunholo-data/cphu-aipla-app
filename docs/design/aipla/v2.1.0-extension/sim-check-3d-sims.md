# 3D (three.js) sims pass the server sim check

**Status**: **PROPOSED 2026-12-10** — **1.1.174**. Nothing built. The sweep change in the appendix was written and measured on 2026-11-23, then left out of the demo-week release
**Priority**: **P2**. 3D sims work for students today, because their browsers have a real GPU. Only the automatic check on the sim-verify service can't finish, so a teacher who builds one in the workshop is told the check "could not run". M asked on 2026-11-23 why 3D sims are prevented ("those are cool"), and this was agreed as after-the-demo work
**Estimated**: **~1.5–3d**, depending on the option chosen in M0. M0 measure and choose ~0.25d · Option 1 ~1–1.5d · Option 3 ~2–3d · Option 2 is a cost and availability question first
**Scope**: `.claude/skills/mcp-app-artefact/scripts/verify_sim.mjs` (the one checker: the laptop, the in-app authoring agent's verify tool and the sim-verify service all run it), `infrastructure/sim-verify/` (server timeout, instance shape), `backend/sim_authoring/` (how the workshop reads an unfinished check). No change to what students see
**Dependencies**: [in-app-sim-authoring](in-app-sim-authoring.md) M3 (the sim-verify service, shipped) · v0.1.111 (2026-11-23: software GPU only for WebGL pages, an unfinished check reports the step it stopped at, a busy checker retries for 30 s and then says so)
**Source**: the 2026-11-20 to 11-24 session on JB's "L2: the browser check could not run" report. JB's 2D battery sim was fixed in v0.1.111; this is the 3D half that was left
**Created**: 2026-12-10

## The problem

The built-in sim `sol-jord-maane` (sun, earth and moon in three.js) has never
passed the server check. Prod's code before v0.1.111 failed it the same way, after
about 120 s. Any teacher-built three.js sim will fail too.

Two causes, measured on 2026-11-23:

1. **No GPU on the sim-verify service.** Headless Chromium draws every WebGL frame
   in software (SwiftShader). v0.1.111 turned SwiftShader off for 2D pages, which
   made JB's battery sim about 50× cheaper (139 s of CPU down to 3 s, same
   verdict). A 3D page genuinely needs it, so it keeps the cost.
2. **The click-through is long for button-heavy sims.** `sol-jord-maane` has
   about 35 buttons, a dialog that blocks the first round, and redraws in 3D
   through all of it. The check takes 76 s on a laptop and about 3–4 minutes on
   the service's 2 vCPU, against the server's 120 s limit
   (`infrastructure/sim-verify/server.mjs` `TIMEOUT_MS`; Cloud Run's own request
   timeout is 180 s). Total CPU is about 900 s, so more CPU alone won't get it under the limit.

## What was tried (2026-11-23, local, not shipped)

| Change | Effect |
|---|---|
| Cap the animation at 10 fps during the check | CPU down about 2.3× on `sol-jord-maane`. Not enough alone |
| End the click-through once a round reveals nothing new (appendix) | Identical verdicts on all 12 built-in sims. `sol-jord-maane` still 81 s locally, because each round still reveals a new button or event kind |

Neither got the 3D sim under the limit. The sweep change is still worth taking,
because it shortens every toggle-heavy sim, but on its own it does not fix 3D sims.

## Options

1. **A lighter check for WebGL pages.** `needsWebGL` already exists in
   `verify_sim.mjs` (line ~175). When it is true: press each button once (a
   single non-destructive round, then the destructive round), skip the 1024 px
   screenshot, and cap `requestAnimationFrame` to ~10 fps through an init script.
   The checker gets a little weaker on 3D sims only, and the result should say
   so (`result.gl = true` is already written; add `lightSweep: true`). This is
   the recommended first step: no new infra and no new cost.
2. **A checker with a GPU.** Cloud Run offers NVIDIA L4 GPUs, but **availability
   in `europe-north1` is unconfirmed** (ADR-007 keeps data in Finland), and a GPU
   instance costs far more than this service's 2 vCPU. **Needs M's decision on cost**
   before anything is built.
3. **Run the check in the background.** Give it several minutes, and tell the
   teacher in the workshop when it finishes instead of blocking a request on it.
   This is the robust answer for any slow sim, but it needs a job record, a poll
   or push to the workshop, and copy for "still checking".

## Milestones

| M | What | Est | Done when |
|---|---|---|---|
| **M0** | Measure `sol-jord-maane` on the deployed dev sim-verify service with the appendix sweep and a 10 fps cap, both separately and together. Record CPU seconds and wall time in [sim-build-cost-log.md](sim-build-cost-log.md). Check whether L4 GPUs exist in `europe-north1`. Choose 1 or 3 and write the choice here | ~0.25d | numbers and choice recorded in this doc |
| **M1** | Take the appendix sweep change, after re-running the 12-sim verdict comparison against the current `verify_sim.mjs` | ~0.25d | same verdicts on every built-in sim; shorter or equal wall time on each |
| **M2** | The chosen option (1 or 3) | ~1–2.5d | `sol-jord-maane` passes on **dev's** sim-verify service, 3 runs out of 3; a 2D sim's verdict and time are unchanged |
| **M3** | Workshop copy: a 3D sim checked with the lighter sweep says so in the verdict the teacher sees (via `messages/{da,en}`) | ~0.25d | browser check in the workshop |

**Not in scope:** raising `--max-instances=3`. The busy message (v0.1.111) is how
four simultaneous checks are handled; raising the cap was offered on 2026-11-23
and not taken.

## Appendix: the sweep change, recovered

Saved on 2026-11-23 as a scratch patch that has since been lost, and rebuilt here
from the session's edits. It replaces the "repeat while a round clicked anything"
rule in the generic sweep of `verify_sim.mjs` (today lines ~415–465:
`const rounds`, `clickedThisRound`). Toggle buttons always click, so every sim
with one ran all four rounds before.

```js
  // Non-destructive rounds repeat while a round REVEALED something: a click can
  // reveal or unblock buttons that were earlier in DOM order (closing a modal
  // makes the whole toolbar behind it clickable), and one pass would miss them;
  // a "Next" pressed again can reach a step that emits for the first time.
  // A round that only re-pressed toggles into event KINDS already seen ends it
  // (kinds, not labels: a label carries live values — a time, a reading number
  // — so it is "new" on every press and would keep every round alive).
  const rounds = [false, false, false, false, true];
  const pressed = new Set();
  const seen = new Set();
  const eventKeys = async () =>
    (await page.evaluate(() => window.__simEvents.map((e) => String(e && e.kind))).catch(() => []));
  let numericSeq = 0;
  let novel = true;
  for (let r = 0; r < rounds.length; r++) {
    const destructivePass = rounds[r];
    if (!destructivePass && r > 0 && !novel) { r = rounds.length - 2; continue; }
    novel = false;
    // Re-query each pass: clicking can replace nodes. A button's identity across
    // passes is its id if it has one, else its text, and its position among its
    // namesakes — not the node, and not text when there is an id: a clock button
    // shows the time and a play button flips to "Pause", so text-keyed they
    // were "new" every round.
    const buttons = await page.$$("button");
    const keys = await page.$$eval("button", (els) => {
      const n = new Map();
      return els.map((el) => {
        const base = el.id ? `#${el.id}` : `${el.getAttribute("aria-label") || ""}|${(el.textContent || "").trim()}`;
        n.set(base, (n.get(base) || 0) + 1);
        return `${base}|${n.get(base)}`;
      });
    });
    for (const [i, b] of buttons.entries()) {
      // ... existing per-button body unchanged, except the click line:
      if (await b.click({ timeout: 1000 }).then(() => true).catch(() => false)) {
        if (keys[i] !== undefined && !pressed.has(keys[i])) novel = true;
        if (keys[i] !== undefined) pressed.add(keys[i]);
      }
      await page.waitForTimeout(400);
    }
    for (const k of await eventKeys()) {
      if (!seen.has(k)) { seen.add(k); novel = true; }
    }
  }
```

The 12-sim comparison ran each built-in sim with `--drive --json` under the old
and new checker and compared verdicts, failure counts and wall time. Re-run it
the same way before taking the change.
