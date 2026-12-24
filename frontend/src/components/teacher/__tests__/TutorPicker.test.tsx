import { render as rtlRender, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import * as teacherApi from "@/lib/teacherApi";
import type { TutorPayload } from "@/lib/teacherApi";
import { TutorPicker } from "@/components/teacher/TutorPicker";
import { LocaleProvider } from "@/i18n";

// 1.1.108 M2 — these tests assert the English copy; the teacher UI defaults to
// Danish (the teacher's own DA | EN choice), so render inside an English locale.
function EnglishLocale({ children }: { children: React.ReactNode }) {
  return <LocaleProvider locale="en">{children}</LocaleProvider>;
}
const render = ((ui: React.ReactElement, options?: Parameters<typeof rtlRender>[1]) =>
  rtlRender(ui, { wrapper: EnglishLocale, ...options })) as typeof rtlRender;


function tutor(over: Partial<TutorPayload> = {}): TutorPayload {
  return {
    id: "sofie",
    displayName: "Sofie — Allround fysiklærer",
    summary: null,
    personaId: "sofie",
    frameworkId: null,
    interactionStyle: "warm",
    status: "ready",
    version: 1,
    isVariant: false,
    lineage: { kind: "original", parentTutorId: null },
    persona: { id: "sofie", name: "Sofie", title: "Allround fysiklærer", avatar: "/personas/sofie.webp" },
    frameworkName: null,
    frameworkSummary: null,
    ...over,
  };
}

const withFramework = tutor({
  id: "sofie-esru",
  displayName: "Sofie — lab coach",
  frameworkId: "esru",
  frameworkName: "Question-and-use cycle (ESRU)",
  frameworkSummary: "A turn-level assessment conversation…",
  isVariant: true,
  lineage: { kind: "variant-of", parentTutorId: "sofie" },
});

function mockCatalogue(tutors: TutorPayload[]) {
  vi.spyOn(teacherApi, "fetchTutorCatalogue").mockResolvedValue({
    tutors,
    frameworks: [{ id: "esru", name: "Question-and-use cycle (ESRU)", summary: "", isPlaceholder: false }],
  });
  vi.spyOn(teacherApi, "fetchPersonaCatalogue").mockResolvedValue({
    personas: [],
    defaultId: "sofie",
    interactionStyles: [
      { id: "warm", prompt: "## Interaction style: warm\nBe encouraging.", injected: true },
    ],
  });
}

beforeEach(() => vi.restoreAllMocks());
afterEach(() => vi.restoreAllMocks());

describe("TutorPicker (1.1.91 M1 — one choice)", () => {
  it("shows the teaching approach on the card, and no longer a separate tone", async () => {
    mockCatalogue([tutor(), withFramework]);
    render(<TutorPicker classId="c-1" selectedTutorId={null} />);

    await screen.findByText("Sofie — Allround fysiklærer");
    // The approach is what a teacher is actually choosing, and stays legible at
    // a glance.
    expect(screen.getByText(/no set teaching approach/i)).toBeInTheDocument();
    expect(screen.getByText(/Question-and-use cycle \(ESRU\)/i)).toBeInTheDocument();

    // 1.1.111: the card used to read "<tone> · <approach>". Naming a tone
    // separately advertised a choice a teacher cannot make, and implied it
    // might disagree with the approach beside it — which in production it did.
    expect(screen.queryByText(/warm ·/i)).not.toBeInTheDocument();
  });

  it("never shows a framework as a bare acronym", async () => {
    mockCatalogue([withFramework]);
    render(<TutorPicker classId="c-1" selectedTutorId={null} />);
    await screen.findByText(/Question-and-use cycle \(ESRU\)/);
    // "ESRU" only ever appears inside the plain-language phrase.
    for (const node of screen.queryAllByText(/ESRU/)) {
      expect(node.textContent).toMatch(/Question-and-use cycle/);
    }
  });

  it("lets a teacher read what the approach does before choosing it", async () => {
    mockCatalogue([withFramework]);
    render(<TutorPicker classId="c-1" selectedTutorId={null} />);
    await screen.findByText(/What does this teaching approach do\?/i);
    expect(screen.getByText(/A turn-level assessment conversation/)).toBeInTheDocument();
  });

  it("saves the choice to the class", async () => {
    const user = userEvent.setup();
    mockCatalogue([tutor(), withFramework]);
    const save = vi.spyOn(teacherApi, "setClassTutor").mockResolvedValue(undefined);

    render(<TutorPicker classId="c-1" selectedTutorId={null} />);
    await user.click(await screen.findByRole("button", { name: /Sofie — lab coach/ }));

    await waitFor(() => expect(save).toHaveBeenCalledWith("c-1", "sofie-esru"));
  });

  it("clicking the selected tutor clears it back to the default", async () => {
    const user = userEvent.setup();
    mockCatalogue([tutor()]);
    const save = vi.spyOn(teacherApi, "setClassTutor").mockResolvedValue(undefined);

    render(<TutorPicker classId="c-1" selectedTutorId="sofie" />);
    await user.click(await screen.findByRole("button", { name: /Sofie/ }));

    await waitFor(() => expect(save).toHaveBeenCalledWith("c-1", null));
  });

  it("rolls the choice back and says so when saving fails", async () => {
    const user = userEvent.setup();
    mockCatalogue([tutor(), withFramework]);
    vi.spyOn(teacherApi, "setClassTutor").mockRejectedValue(new Error("boom"));

    render(<TutorPicker classId="c-1" selectedTutorId="sofie" />);
    await user.click(await screen.findByRole("button", { name: /Sofie — lab coach/ }));

    await screen.findByText(/Nothing has changed/i);
    // The original selection is restored, not left showing a lie.
    expect(screen.getByRole("button", { name: /Sofie — Allround/ })).toHaveAttribute("aria-pressed", "true");
  });

  it("keeps transparency about what the tutor is told, on the approach", async () => {
    // 1.1.32's standalone "how teaching styles are enforced" disclosure is gone
    // with the axis it explained (1.1.111). The NEED it served is not: a teacher
    // must still be able to see what the tutor is actually told, without
    // opening a design doc. It now hangs off the approach, where the voice is
    // part of the same text as the moves.
    mockCatalogue([withFramework]);
    render(<TutorPicker classId="c-1" selectedTutorId={null} />);
    await screen.findByText(/What does this teaching approach do\?/i);
  });

  it("says plainly when no tutor is chosen", async () => {
    mockCatalogue([tutor()]);
    render(<TutorPicker classId="c-1" selectedTutorId={null} />);
    // Plain words: who the students meet, and that no approach applies.
    await screen.findByText(/students meet the default tutor, Sofie, with no particular teaching approach/i);
  });

  it("offers no variant authoring on a class page", async () => {
    // Removed 2026-09-11. A class is where you CHOOSE a tutor; authoring a
    // research instrument is a different job at a different moment, and this
    // sat inside a <details> at the bottom of class settings — hard to find and
    // easy to trigger by accident. The API and the dialog component both
    // survive; only this placement is gone, and it must not creep back.
    mockCatalogue([tutor()]);
    render(<TutorPicker classId="c-1" selectedTutorId={null} />);
    // "Sofie" is both the fixture tutor and the default named in the
    // none-chosen line, so wait on the line itself.
    await screen.findByText(/no particular teaching approach/i);

    expect(screen.queryByText(/create a variant/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/^Researcher:/i)).not.toBeInTheDocument();
  });
});

describe("TutorPicker — a group-talk approach needs lesson recording (2026-09-21)", () => {
  const accountable = tutor({
    id: "frida-at",
    displayName: "Frida — Accountable Talk",
    frameworkId: "accountable-talk",
    frameworkName: "Accountable Talk",
    frameworkSummary: "Talk that does academic work…",
    requiresGroupTalk: true,
  });

  it("greys the tutor out and says why when the class is not recording", async () => {
    mockCatalogue([tutor(), accountable]);
    const save = vi.spyOn(teacherApi, "setClassTutor").mockResolvedValue();
    render(<TutorPicker classId="c-1" selectedTutorId={null} recordingEnabled={false} />);
    const card = await screen.findByRole("button", { name: /Frida — Accountable Talk/ });
    expect(card).toBeDisabled();
    expect(screen.getAllByText(/needs the class's lesson recording/i).length).toBeGreaterThan(0);
    await userEvent.click(card);
    expect(save).not.toHaveBeenCalled();
  });

  it("is pickable once the class records, and still labelled", async () => {
    mockCatalogue([tutor(), accountable]);
    const save = vi.spyOn(teacherApi, "setClassTutor").mockResolvedValue();
    render(<TutorPicker classId="c-1" selectedTutorId={null} recordingEnabled />);
    const card = await screen.findByRole("button", { name: /Frida — Accountable Talk/ });
    expect(card).toBeEnabled();
    expect(screen.getByText("Needs lesson recording")).toBeInTheDocument();
    await userEvent.click(card);
    await waitFor(() => expect(save).toHaveBeenCalledWith("c-1", "frida-at"));
  });

  it("shows the backend's 409 reason verbatim rather than a generic failure", async () => {
    mockCatalogue([tutor(), accountable]);
    vi.spyOn(teacherApi, "setClassTutor").mockRejectedValue(
      new teacherApi.ConflictError("Accountable Talk builds on several students' statements, so it needs the class's lesson recording."),
    );
    render(<TutorPicker classId="c-1" selectedTutorId={null} recordingEnabled />);
    await userEvent.click(await screen.findByRole("button", { name: /Frida — Accountable Talk/ }));
    expect(await screen.findByText(/builds on several students' statements/)).toBeInTheDocument();
  });
});

describe("TutorPicker — compact, on the class page's Setup view (UI sweep 2026-11)", () => {
  it("shows the chosen tutor and its approach, with the grid one click away", async () => {
    mockCatalogue([tutor(), withFramework]);
    render(<TutorPicker classId="c-1" selectedTutorId="sofie-esru" compact />);
    const chosen = await screen.findByTestId("tutor-chosen");
    expect(chosen).toHaveTextContent("Sofie — lab coach");
    expect(chosen).toHaveTextContent("Question-and-use cycle (ESRU)");
    // What the approach does stays one disclosure away.
    expect(screen.getByText(/What does this teaching approach do\?/)).toBeInTheDocument();
    // The other tutors are not laid out until asked for.
    expect(screen.queryByRole("button", { name: /Sofie — Allround/ })).toBeNull();

    await userEvent.click(screen.getByRole("button", { name: "Change tutor" }));
    expect(screen.getByRole("button", { name: /Sofie — Allround/ })).toBeInTheDocument();
  });

  it("saves a new choice and closes the grid", async () => {
    mockCatalogue([tutor(), withFramework]);
    const save = vi.spyOn(teacherApi, "setClassTutor").mockResolvedValue(undefined);
    render(<TutorPicker classId="c-1" selectedTutorId="sofie" compact />);
    await userEvent.click(await screen.findByRole("button", { name: "Change tutor" }));
    await userEvent.click(screen.getByRole("button", { name: /Sofie — lab coach/ }));
    await waitFor(() => expect(save).toHaveBeenCalledWith("c-1", "sofie-esru"));
    expect(await screen.findByTestId("tutor-chosen")).toHaveTextContent("Sofie — lab coach");
  });

  it("names the class and prevents overlapping changes until the save finishes", async () => {
    mockCatalogue([tutor(), withFramework]);
    let finish!: () => void;
    const pending = new Promise<void>((resolve) => { finish = resolve; });
    const save = vi.spyOn(teacherApi, "setClassTutor").mockReturnValue(pending);
    render(<TutorPicker classId="c-1" className="7B" selectedTutorId="sofie" compact />);
    await userEvent.click(await screen.findByRole("button", { name: "Change tutor" }));
    expect(screen.getByText(/saves immediately for every activity in 7B/)).toBeVisible();

    await userEvent.click(screen.getByRole("button", { name: /Sofie — lab coach/ }));
    expect(screen.getByRole("status")).toHaveTextContent("Saving tutor");
    const other = screen.getByRole("button", { pressed: false });
    expect(other).toBeDisabled();
    expect(screen.getByRole("button", { name: "Use the default tutor" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Close" })).toBeDisabled();
    await userEvent.click(other);
    expect(save).toHaveBeenCalledTimes(1);

    finish();
    expect(await screen.findByTestId("tutor-chosen")).toHaveTextContent("Sofie — lab coach");
  });

  it("can still clear the tutor — now with a control that says so", async () => {
    mockCatalogue([tutor()]);
    const save = vi.spyOn(teacherApi, "setClassTutor").mockResolvedValue(undefined);
    render(<TutorPicker classId="c-1" selectedTutorId="sofie" compact />);
    await userEvent.click(await screen.findByRole("button", { name: "Change tutor" }));
    await userEvent.click(screen.getByRole("button", { name: "Use the default tutor" }));
    await waitFor(() => expect(save).toHaveBeenCalledWith("c-1", null));
    expect(await screen.findByTestId("tutor-chosen")).toHaveTextContent(/no particular teaching approach/);
  });

  it("offers 'Choose a tutor' when none is chosen", async () => {
    mockCatalogue([tutor()]);
    render(<TutorPicker classId="c-1" selectedTutorId={null} compact />);
    expect(await screen.findByRole("button", { name: "Choose a tutor" })).toBeInTheDocument();
  });

  it("a failed catalogue read offers Retry instead of 'reload the page'", async () => {
    const fetchCat = vi
      .spyOn(teacherApi, "fetchTutorCatalogue")
      .mockRejectedValueOnce(new Error("offline"))
      .mockResolvedValue({ tutors: [tutor()], frameworks: [] });
    render(<TutorPicker classId="c-1" selectedTutorId="sofie" compact />);
    expect(await screen.findByRole("alert")).toHaveTextContent("The tutor list could not be loaded");
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByTestId("tutor-chosen")).toHaveTextContent("Sofie");
    expect(fetchCat).toHaveBeenCalledTimes(2);
  });
});
