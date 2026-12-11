import { describe, expect, it } from "vitest";

import { scoreReadability } from "@/lib/readability";
import { readabilityHints } from "@/lib/builderHints";

describe("scoreReadability (1.1.169)", () => {
  it("returns null lix under 40 words", () => {
    const res = scoreReadability("Brug simulationen til at finde b\u00f8lgel\u00e6ngden.");
    expect(res.lix).toBeNull();
    expect(res.words).toBe(6);
    expect(res.sentences).toBe(1);
  });

  it("ignores decimals, abbreviations and LaTeX when counting words and sentences", () => {
    const res = scoreReadability(
      "Tyngdeaccelerationen er f.eks. 9.82 m/s\u00b2, og energien er $E = m g h$. Hvad sker der?",
    );
    expect(res.sentences).toBe(2);
    expect(res.words).toBeGreaterThan(8);
  });

  it("flags long sentences over 25 words", () => {
    const longSentence =
      "Eleverne skal f\u00f8rst observere hvordan temperaturkurven udvikler sig over tid mens de samtidig noterer alle v\u00e6sentlige skift i tilstandsform og derefter sammenligner deres m\u00e5linger med gruppens oprindelige hypotese om varmekapaciteten i systemet.";
    const hints = readabilityHints([longSentence]);
    expect(hints.some((h) => h.kind === "longInstructionSentence")).toBe(true);
  });
});
