import { fireEvent, render as rtlRender, screen, waitFor, type RenderOptions } from "@testing-library/react";
import type { ReactElement, ReactNode } from "react";

import { LocaleProvider } from "@/i18n";
import { afterEach, describe, expect, it, vi } from "vitest";

const fetchMyTranscript = vi.fn();
vi.mock("@/lib/transcriptApi", () => ({
  fetchMyTranscript: (...a: unknown[]) => fetchMyTranscript(...a),
}));

const fetchMock = vi.fn();
vi.mock("@/lib/apiClient", () => ({ fetchWithAuth: (...a: unknown[]) => fetchMock(...a) }));

// SegmentedRecorder stub: stop() flushes one segment via onSegment (triggers upload).
// Counts how many recorders actually START. A second successful start means
// the first is orphaned — still capturing and still uploading, with nothing
// holding a reference that could ever stop it.
const recordersStarted = { n: 0 };

vi.mock("@/lib/audioCapture", () => ({
  isAudioCaptureSupported: () => true,
  SegmentedRecorder: class {
    onSegment: (r: unknown, seq: number) => void;
    constructor(onSegment: (r: unknown, seq: number) => void) {
      this.onSegment = onSegment;
    }
    start = vi.fn(async () => {
      recordersStarted.n += 1;
      // getUserMedia + MediaRecorder.start() are not instantaneous; that gap is
      // exactly where the extra presses land.
      await new Promise((r) => setTimeout(r, 0));
    });
    stop = vi.fn(async () => {
      this.onSegment(
        { blob: new Blob(["a"], { type: "audio/wav" }), mimeType: "audio/wav", durationMs: 1000 },
        0,
      );
    });
    cancel = vi.fn();
    getLevel = () => 0;
  },
}));

import { LessonRecordingPanel } from "../LessonRecordingPanel";

// 1.1.108: these assertions are about behaviour, written against the English
// labels — render under an English activity. The Danish default is covered by
// the component's own `da` assertions / i18n tests.
const EnglishActivity = ({ children }: { children: ReactNode }) => (
  <LocaleProvider locale="en">{children}</LocaleProvider>
);
const render = (ui: ReactElement, options?: RenderOptions) =>
  rtlRender(ui, { wrapper: EnglishActivity, ...options });


afterEach(() => vi.clearAllMocks());

const base = { lang: "da" as const };

describe("LessonRecordingPanel", () => {
  it("shows the record control and stays collapsed when there is no transcript", async () => {
    fetchMyTranscript.mockResolvedValue({ groupId: "g1", segments: [], text: "" });
    render(<LessonRecordingPanel {...base} />);
    await waitFor(() => expect(fetchMyTranscript).toHaveBeenCalled());
    expect(screen.getByLabelText("Record this class")).toBeInTheDocument();
    // No transcript -> body collapsed (the empty-state hint is not shown).
    expect(screen.queryByText(/No transcript yet/i)).not.toBeInTheDocument();
  });

  it("tells the group when the tutor reads the transcript, and asks for this activity", async () => {
    fetchMyTranscript.mockResolvedValue({ groupId: "g1", segments: [], text: "", tutorHears: true });
    render(<LessonRecordingPanel {...base} activityId="act-1" />);
    await waitFor(() => expect(screen.getByTestId("tutor-hears")).toBeInTheDocument());
    expect(fetchMyTranscript).toHaveBeenCalledWith("act-1");
  });

  it("says nothing about the tutor when it does not read the transcript", async () => {
    fetchMyTranscript.mockResolvedValue({ groupId: "g1", segments: [], text: "", tutorHears: false });
    render(<LessonRecordingPanel {...base} activityId="act-1" />);
    await waitFor(() => expect(fetchMyTranscript).toHaveBeenCalled());
    expect(screen.queryByTestId("tutor-hears")).toBeNull();
  });

  it("stays collapsed by default even when a transcript exists (student view)", async () => {
    fetchMyTranscript.mockResolvedValue({
      groupId: "g1",
      segments: [{ seq: 0, text: "hej fra gruppen", createdAt: "" }],
      text: "hej fra gruppen",
    });
    render(<LessonRecordingPanel {...base} />);
    await waitFor(() => expect(fetchMyTranscript).toHaveBeenCalled());
    // Closed by default — the transcript is not shown until the student opens it.
    expect(screen.queryByText("hej fra gruppen")).not.toBeInTheDocument();
  });

  it("opens the transcript on click and renders rows, closes again on click", async () => {
    fetchMyTranscript.mockResolvedValue({
      groupId: "g1",
      segments: [{ seq: 0, text: "hej fra gruppen", createdAt: "" }],
      text: "hej fra gruppen",
    });
    render(<LessonRecordingPanel {...base} />);
    await waitFor(() => expect(fetchMyTranscript).toHaveBeenCalled());
    fireEvent.click(screen.getByText("Lesson transcript"));
    expect(screen.getByText("hej fra gruppen")).toBeInTheDocument();
    fireEvent.click(screen.getByText("Lesson transcript"));
    expect(screen.queryByText("hej fra gruppen")).not.toBeInTheDocument();
  });

  it("record -> stop posts the segment to /recording and hands the running recorder up (then null)", async () => {
    fetchMyTranscript.mockResolvedValue({ groupId: "g1", segments: [], text: "" });
    fetchMock.mockResolvedValue({ ok: true, json: async () => ({}) });
    const onRecorderChange = vi.fn();
    render(<LessonRecordingPanel {...base} onRecorderChange={onRecorderChange} />);

    fireEvent.click(screen.getByLabelText("Record this class"));
    expect(await screen.findByText(/Recording this class…/i)).toBeInTheDocument();
    await waitFor(() => expect(onRecorderChange).toHaveBeenCalledWith(expect.objectContaining({ start: expect.any(Function) })));

    fireEvent.click(screen.getByText("Stop recording"));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(fetchMock.mock.calls[0][0]).toContain("/api/voice/recording");
    await waitFor(() => expect(onRecorderChange).toHaveBeenLastCalledWith(null));
  });

});

describe("LessonRecordingPanel — record-button hammering", () => {
  // M's 17 Aug notes: "if all students in a groupId press record on audio -
  // debounce". This is the single-device half. Stop is guarded by `busy`;
  // `start` never sets it, so each press builds ANOTHER SegmentedRecorder and
  // overwrites segRef, orphaning the previous one. The orphan was already
  // started and nothing references it any more, so it keeps capturing and
  // uploading segments for the rest of the lesson.
  //
  // The cross-DEVICE half — three students in one group each starting their own
  // recording — is server-side coordination and is NOT fixed here.
  it("starts exactly one recorder however many times Record is pressed", async () => {
    recordersStarted.n = 0;
    fetchMyTranscript.mockResolvedValue(null);
    render(<LessonRecordingPanel {...base} />);

    const rec = await screen.findByRole("button", { name: /record/i });
    fireEvent.click(rec);
    fireEvent.click(rec);
    fireEvent.click(rec);
    fireEvent.click(rec);

    await waitFor(() => expect(recordersStarted.n).toBeGreaterThan(0));
    expect(recordersStarted.n).toBe(1);
  });
});
