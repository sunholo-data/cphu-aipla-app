import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { NarratedProgress } from "@/components/ui/NarratedProgress";
import { LocaleProvider } from "@/i18n";

describe("NarratedProgress", () => {
  it.each([
    ["en", "Starting request…", "Reading transcript", "Preparing rubric evidence (22 turns)"],
    ["da", "Starter forespørgslen…", "Læser samtaleudskriften", "Forbereder grundlaget for rubrikvurderingen (22 samtaleture)"],
  ] as const)("narrates reached milestones in %s", (locale, starting, reading, preparing) => {
    const { rerender } = render(
      <LocaleProvider locale={locale}><NarratedProgress stages={[]} /></LocaleProvider>,
    );
    expect(screen.getByRole("status")).toHaveTextContent(starting);

    rerender(
      <LocaleProvider locale={locale}>
        <NarratedProgress stages={[
          { stage: "readingTranscript", params: {} },
          { stage: "preparingRubricEvidence", params: { turns: 22 } },
          { stage: "unknownStage", params: {} },
        ]} />
      </LocaleProvider>,
    );
    const steps = screen.getAllByRole("listitem");
    expect(steps.map((step) => step.textContent)).toEqual([reading, preparing]);
    expect(steps[0]).not.toHaveAttribute("aria-current");
    expect(steps[1]).toHaveAttribute("aria-current", "step");
    expect(screen.getByRole("status")).toHaveTextContent(preparing);
  });
});
