import { render as rtlRender, screen, waitFor, within } from "@testing-library/react";
import type { ReactElement } from "react";
import { LocaleProvider } from "@/i18n";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

// The report assertions exercise the surrounding UI and plain text.
vi.mock("@/components/chat/ChatMarkdown", () => ({
  ChatMarkdown: ({ content }: { content: string }) => <>{content}</>,
}));

const groupId = "bold-kazoo-87";

vi.mock("next/navigation", () => ({
  useParams: () => ({ groupId }),
  useSearchParams: () => new URLSearchParams(),
  notFound: () => {
    throw new Error("notFound() was called");
  },
}));

vi.mock("@/lib/teacherApi", async () => {
  const actual = await vi.importActual<typeof import("@/lib/teacherApi")>(
    "@/lib/teacherApi",
  );
  return {
    ...actual,
    fetchGroupLatestReport: vi.fn(),
    getGroupReportTimeline: vi.fn(),
    fetchActivity: vi.fn(),
    fetchGroupFinalWork: vi.fn(),
    listTeachingFrameworks: vi.fn(),
    listRubricReviews: vi.fn(),
    previewFrameworkStructure: vi.fn(),
    saveFrameworkStructure: vi.fn(),
  };
});

// 1.1.136 §Exports — capture what the buttons would download.
vi.mock("@/lib/download", async () => {
  const actual = await vi.importActual<typeof import("@/lib/download")>("@/lib/download");
  return { ...actual, downloadCsv: vi.fn(), downloadJson: vi.fn() };
});

import { ProposalCard } from "@/components/teacher/copilot/ProposalCard";
import type { TeacherCopilotConfig } from "@/components/teacher/copilot";
import type { BehaviourProposal } from "@/components/teacher/research/FrameworkStructureEditor";
import type { ToolCallState } from "@/hooks/useSkillAgent";

vi.mock("@/components/teacher/copilot", () => ({
  TeacherCopilot: (config: TeacherCopilotConfig<BehaviourProposal>) => {
    const proposal = config.parseProposal?.({
      status: "success",
      resultContent: JSON.stringify({
        ok: true,
        proposal: {
          kind: "propose_behaviours",
          constructName: "Elicit",
          behaviours: ["Ask for a prediction.", "Ask what observation would change their prediction."],
          avoid: ["Giving the group the answer."],
        },
      }),
    } as ToolCallState);
    return (
      <div>
        <pre data-testid="helper-context">{config.resume?.ask}</pre>
        {proposal && config.proposalDescriptor && config.onApplyProposal && (
          <ProposalCard proposal={proposal} descriptor={config.proposalDescriptor} onApply={config.onApplyProposal} />
        )}
      </div>
    );
  },
}));

import TeacherGroupReportPage from "@/app/teacher/reports/groups/[groupId]/page";
import {
  NotFoundError,
  type SessionSummaryPayload,
  type ActivityPayload,
  type TeachingFrameworkPayload,
  listTeachingFrameworks,
  listRubricReviews,
  saveFrameworkStructure,
  previewFrameworkStructure,
  fetchActivity,
  fetchGroupFinalWork,
  fetchGroupLatestReport,
  getGroupReportTimeline,
} from "@/lib/teacherApi";

// 1.1.108 — teacher screens follow the person's language, Danish by default.
// These tests assert the English copy, so they render inside an English
// context; the Danish default has its own assertion in teacherResearchLocale.test.tsx.
function render(ui: ReactElement, options?: Parameters<typeof rtlRender>[1]) {
  const wrap = (node: ReactElement) => <LocaleProvider locale="en">{node}</LocaleProvider>;
  const result = rtlRender(wrap(ui), options);
  return { ...result, rerender: (next: ReactElement) => result.rerender(wrap(next)) };
}

import { downloadCsv, downloadJson, toCsv, UTF8_BOM } from "@/lib/download";

const fetchReport = vi.mocked(fetchGroupLatestReport);
const csvSpy = vi.mocked(downloadCsv);
const jsonSpy = vi.mocked(downloadJson);
const fetchTimeline = vi.mocked(getGroupReportTimeline);
const fetchActivitySpy = vi.mocked(fetchActivity);
const fetchWorkSpy = vi.mocked(fetchGroupFinalWork);

const LIVE_REPORT: SessionSummaryPayload = {
  sessionId: "sess-12345678",
  groupCode: groupId,
  activityId: "Boldkast projectile motion",
  startedAt: "2026-06-15T09:30:00Z",
  endedAt: "2026-06-15T09:48:00Z",
  durationSeconds: 1080, // 18 min
  messageCount: 14,
  simRunCount: 5,
  conversation: [
    { timestamp: "2026-06-15T09:31:00Z", role: "student", content: "Hej, hjælp med opgave 1" },
    { timestamp: "2026-06-15T09:32:00Z", role: "tutor", content: "Hvilken delopgave vil du starte med?" },
  ],
  narrative: null,
};

beforeEach(() => {
  // A FRESH in-memory localStorage per test. The page remembers "transcript
  // open" there, so a test that clicks "View full transcript" left the NEXT
  // test starting open ("Hide full transcript"). That only happened on Node 22
  // (CI), where jsdom's storage persists across tests; Node 26's own global
  // shadows it, so it passed locally — five dev deploys failed on it.
  const store = new Map<string, string>();
  Object.defineProperty(window, "localStorage", {
    configurable: true,
    value: {
      getItem: (k: string) => store.get(k) ?? null,
      setItem: (k: string, v: string) => void store.set(k, v),
      removeItem: (k: string) => void store.delete(k),
    },
  });
  fetchReport.mockReset();
  fetchTimeline.mockReset();
  csvSpy.mockReset();
  jsonSpy.mockReset();
  fetchTimeline.mockRejectedValue(new NotFoundError());
  // 1.1.136 M2 — the final-work panel. Default: no readable activity, so the
  // panel renders nothing and the existing assertions are unchanged.
  fetchActivitySpy.mockReset();
  fetchWorkSpy.mockReset();
  fetchActivitySpy.mockRejectedValue(new NotFoundError());
});

describe("/teacher/reports/groups/[groupId] — real session report", () => {
  it("renders activity name, session label, and summary metrics from live data", async () => {
    fetchReport.mockResolvedValueOnce(LIVE_REPORT);
    const { container } = render(<TeacherGroupReportPage />);

    await waitFor(() => {
      expect(screen.queryByText(/loading report/i)).not.toBeInTheDocument();
    });

    expect(screen.getByText(LIVE_REPORT.activityId)).toBeInTheDocument();
    expect(container.textContent).toContain("2026-06-15 09:30");
    expect(screen.getByText(/18m/)).toBeInTheDocument(); // friendly "Group time" format (was "18 min")
    expect(screen.getByText(String(LIVE_REPORT.messageCount))).toBeInTheDocument();
    expect(screen.getByText(String(LIVE_REPORT.simRunCount))).toBeInTheDocument();
    // No mock-data badge should ever appear.
    expect(screen.queryByText(/mock data/i)).not.toBeInTheDocument();
  });

  it("collapses the transcript by default and reveals it on toggle (1.1.4)", async () => {
    fetchReport.mockResolvedValueOnce(LIVE_REPORT);
    render(<TeacherGroupReportPage />);

    await waitFor(() => {
      expect(screen.queryByText(/loading report/i)).not.toBeInTheDocument();
    });

    expect(
      screen.queryByText(LIVE_REPORT.conversation[0].content),
    ).not.toBeInTheDocument();

    await userEvent.click(await screen.findByRole("button", { name: /view full transcript/i }));

    for (const turn of LIVE_REPORT.conversation) {
      expect(screen.getByText(turn.content)).toBeInTheDocument();
    }
  });

  it("interleaves the work with the turns and retires the raw 80-char list (1.1.136)", async () => {
    const longValue = JSON.stringify({ docs: [{ title: "Rapport", text: "x".repeat(120) + " ENDE" }] });
    fetchReport.mockResolvedValue({
      ...LIVE_REPORT,
      workbenchEvents: [
        { timestamp: "2026-06-15T09:31:30Z", server: "writing", tool: "state", field: "state", value: longValue },
      ],
    });
    render(<TeacherGroupReportPage />);
    await waitFor(() => expect(screen.queryByText(/loading report/i)).not.toBeInTheDocument());
    // The old separate list is gone.
    expect(screen.queryByText(/^Workbench activity$/)).not.toBeInTheDocument();

    await userEvent.click(await screen.findByRole("button", { name: /view full transcript/i }));
    // Unlabelled (pre-1.1.136) row → derived label, placed between the turns.
    const card = await screen.findByText("Writing updated");
    const q = screen.getByText(LIVE_REPORT.conversation[0].content);
    const a = screen.getByText(LIVE_REPORT.conversation[1].content);
    expect(q.compareDocumentPosition(card) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(card.compareDocumentPosition(a) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    // Expands to the whole text — not cut at 80 characters.
    await userEvent.click(screen.getByRole("button", { name: /show what they had/i }));
    expect(screen.getByText(/ENDE$/)).toBeInTheDocument();
  });

  it("uses the labelled server timeline for this group's session when it can read it", async () => {
    fetchReport.mockResolvedValue(LIVE_REPORT);
    fetchTimeline.mockReset();
    fetchTimeline.mockResolvedValue({
      sessionId: LIVE_REPORT.sessionId,
      workStatus: "ok",
      items: [
        { kind: "turn", ts: "2026-06-15T09:31:00Z", turn_index: 0, role: "student", content: "Hej" } as never,
        {
          kind: "work",
          ts: "2026-06-15T09:31:10Z",
          server: "calculator",
          tool: "state",
          field: "state",
          value: null,
          label: "Calculated Fart = 10",
        },
      ],
    });
    render(<TeacherGroupReportPage />);
    await waitFor(() => expect(screen.queryByText(/loading report/i)).not.toBeInTheDocument());
    await userEvent.click(await screen.findByRole("button", { name: /view full transcript/i }));
    expect(await screen.findByText("Calculated Fart = 10")).toBeInTheDocument();
    expect(fetchTimeline).toHaveBeenCalledWith(groupId, LIVE_REPORT.sessionId);
  });

  it("says how long ago a past session was active — never 'NaNh ago' (recency read from the raw timestamp)", async () => {
    fetchReport.mockResolvedValueOnce(LIVE_REPORT); // last turn 2026-06-15, long past
    render(<TeacherGroupReportPage />);
    const line = await screen.findByText(/last active/i);
    expect(line.textContent).toMatch(/last active \d+h ago/i);
    expect(line.textContent).not.toMatch(/NaN/);
  });

  it("shows the live badge when the group was active a moment ago", async () => {
    const recent = new Date(Date.now() - 60_000).toISOString();
    fetchReport.mockResolvedValueOnce({
      ...LIVE_REPORT,
      conversation: [{ timestamp: recent, role: "student", content: "Hej" }],
    });
    render(<TeacherGroupReportPage />);
    expect(await screen.findByText(/^live$/i)).toBeInTheDocument();
    expect(screen.queryByText(/last active/i)).not.toBeInTheDocument();
  });

  it("shows an honest empty state (no mock) when no session exists yet", async () => {
    fetchReport.mockRejectedValueOnce(new NotFoundError());
    render(<TeacherGroupReportPage />);

    expect(await screen.findByText(/no sessions yet/i)).toBeInTheDocument();
    expect(screen.queryByText(/mock data/i)).not.toBeInTheDocument();
  });

  it("shows what the group ended with, read for THIS class, above the transcript (1.1.136 M2)", async () => {
    fetchReport.mockResolvedValueOnce({ ...LIVE_REPORT, activityId: "act-1", classId: "cls-7" });
    fetchActivitySpy.mockResolvedValue({
      activityId: "act-1",
      table: [{ id: "t1", title: "Readings", rows: 4, columns: [{ id: "h", label: "Height", unit: "m" }] }],
    } as unknown as ActivityPayload);
    fetchWorkSpy.mockResolvedValue({
      cells: { "t1::0::h": "1.5" },
      docs: {},
      itemStates: {},
      nodeStates: {},
    });

    render(<TeacherGroupReportPage />);

    expect(await screen.findByText("What they ended with")).toBeInTheDocument();
    expect(await screen.findByText("1.5")).toBeInTheDocument();
    expect(fetchWorkSpy).toHaveBeenCalledWith("act-1", groupId, "cls-7");
    const panel = screen.getByTestId("final-work-panel");
    const transcriptToggle = screen.getByRole("button", { name: /view full transcript/i });
    expect(panel.compareDocumentPosition(transcriptToggle) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("shows an error state when the load fails (non-404)", async () => {
    fetchReport.mockRejectedValueOnce(new Error("boom"));
    render(<TeacherGroupReportPage />);

    expect(await screen.findByText(/couldn.t load this report/i)).toBeInTheDocument();
  });
});

describe("/teacher/reports/groups/[groupId] — exports carry the timeline (1.1.136)", () => {
  const WORK_VALUE = JSON.stringify({ docs: [{ title: "Rapport", text: "Kuglen falder" }] });
  const REPORT_WITH_WORK: SessionSummaryPayload = {
    ...LIVE_REPORT,
    workbenchEvents: [
      { timestamp: "2026-06-15T09:31:30Z", server: "writing", tool: "state", field: "state", value: WORK_VALUE },
    ],
  };

  async function renderLoaded() {
    fetchReport.mockResolvedValue(REPORT_WITH_WORK);
    render(<TeacherGroupReportPage />);
    await waitFor(() => expect(screen.queryByText(/loading report/i)).not.toBeInTheDocument());
  }

  it("CSV: turns and work interleaved in time order, BOM first, unlabelled work gets the fallback label", async () => {
    // Server timeline unreadable (beforeEach: 404) -> the report's own payload.
    await renderLoaded();
    await userEvent.click(screen.getByRole("button", { name: /^csv$/i }));
    await waitFor(() => expect(csvSpy).toHaveBeenCalledTimes(1));

    const [filename, rows] = csvSpy.mock.calls[0];
    expect(filename).toMatch(/^report-bold-kazoo-87-sess-123-.*\.csv$/);
    expect(rows[0]).toEqual(["timestamp", "role", "content", "kind", "label"]);
    expect(rows.slice(1).map((r) => [r[0], r[3]])).toEqual([
      ["2026-06-15T09:31:00Z", "turn"],
      ["2026-06-15T09:31:30Z", "work"],
      ["2026-06-15T09:32:00Z", "turn"],
    ]);
    expect(rows[2]).toEqual(["2026-06-15T09:31:30Z", "", "Rapport: Kuglen falder", "work", "Writing updated"]);
    expect(toCsv(rows).startsWith(UTF8_BOM)).toBe(true);
    // The export read the timeline itself; it did not need the transcript open.
    expect(fetchTimeline).toHaveBeenCalledWith(groupId, LIVE_REPORT.sessionId);
  });

  it("CSV: uses the labelled server timeline when it can read it", async () => {
    fetchTimeline.mockReset();
    fetchTimeline.mockResolvedValue({
      sessionId: LIVE_REPORT.sessionId,
      workStatus: "ok",
      items: [
        { kind: "turn", ts: "2026-06-15T09:31:00Z", turn_index: 0, role: "student", content: "Hej" } as never,
        { kind: "work", ts: "2026-06-15T09:31:10Z", server: "table", tool: "state", field: "state", value: null, label: "Data table: Fald" },
      ],
    });
    await renderLoaded();
    await userEvent.click(screen.getByRole("button", { name: /^csv$/i }));
    await waitFor(() => expect(csvSpy).toHaveBeenCalledTimes(1));
    const rows = csvSpy.mock.calls[0][1];
    expect(rows[2]).toEqual(["2026-06-15T09:31:10Z", "", "", "work", "Data table: Fald"]);
  });

  it("JSON: keeps the report payload and adds the timeline array", async () => {
    await renderLoaded();
    await userEvent.click(screen.getByRole("button", { name: /^json$/i }));
    await waitFor(() => expect(jsonSpy).toHaveBeenCalledTimes(1));
    const data = jsonSpy.mock.calls[0][1] as Record<string, unknown> & { timeline: { kind: string; value?: string }[] };
    expect(data.sessionId).toBe(LIVE_REPORT.sessionId);
    expect(data.workbenchEvents).toEqual(REPORT_WITH_WORK.workbenchEvents);
    expect(data.timelineSource).toBe("report");
    expect(data.timeline.map((i) => i.kind)).toEqual(["turn", "work", "turn"]);
    // The raw value lives in the JSON (only).
    expect(data.timeline[1].value).toBe(WORK_VALUE);
  });
});

describe("/teacher/reports/groups/[groupId] — breadcrumb back to its lesson (1.1.139 M2)", () => {
  it("links to the lesson the session belongs to, on its Copenhagen day", async () => {
    fetchReport.mockResolvedValueOnce({
      ...LIVE_REPORT,
      classId: "class-7b",
      className: "7B",
      activityName: "Projectile motion",
      lessonActivityId: "act-boldkast",
      startedAt: "2026-06-15T22:30:00Z",
    });
    render(<TeacherGroupReportPage />);
    const crumb = await screen.findByTestId("lesson-breadcrumb");
    expect(crumb).toHaveAttribute("href", "/teacher/insights/lessons/class-7b/act-boldkast?date=2026-06-16");
    expect(crumb).toHaveTextContent("Lesson: Projectile motion, 2026-06-16");
  });

  it("shows no lesson crumb for a group outside a class", async () => {
    fetchReport.mockResolvedValueOnce(LIVE_REPORT);
    render(<TeacherGroupReportPage />);
    await waitFor(() => expect(screen.queryByText(/loading report/i)).not.toBeInTheDocument());
    expect(screen.queryByTestId("lesson-breadcrumb")).toBeNull();
  });

  // UI sweep 2026-11-11 — the crumb named a page that does not exist
  // ("Dashboard"); the nav calls the class list "Classes".
  it("names the class list 'Classes', as the nav does", async () => {
    fetchReport.mockResolvedValueOnce(LIVE_REPORT);
    render(<TeacherGroupReportPage />);
    expect(await screen.findByRole("link", { name: "Classes" })).toHaveAttribute("href", "/teacher/classes");
    expect(screen.queryByText("Dashboard")).not.toBeInTheDocument();
  });
});


const approach: TeachingFrameworkPayload = {
  id: "esru",
  label: "ESRU",
  layer: "tp_cycle",
  status: "ready",
  summary: "Elicit and use student thinking.",
  constructs: [
    { name: "Elicit", behaviours: [{ text: "Ask for a prediction.", dimension: "epistemic" }], avoid: [] },
  ],
  register: "warm",
  provenance: [{ citation: "Published ESRU paper", vouchedBy: "AB" }],
  instruction: "Ask for a prediction.",
  defaultInstruction: "Ask for a prediction.",
  defaultConstructs: [],
  defaultProvenance: [],
  defaultSummary: "",
  isOverridden: false,
};

describe("teaching approach improvement", () => {
  const button = "Improve teaching approach with this →";
  const save = vi.mocked(saveFrameworkStructure);
  beforeEach(() => {
    save.mockReset().mockResolvedValue(approach);
    vi.mocked(previewFrameworkStructure).mockResolvedValue({ instruction: approach.instruction, defaultInstruction: approach.defaultInstruction });
    vi.mocked(listTeachingFrameworks).mockResolvedValue([approach]);
    vi.mocked(listRubricReviews).mockResolvedValue({ runId: "run", reviews: [], effective: {} });
    fetchReport.mockResolvedValue({
      ...LIVE_REPORT,
      conversation: LIVE_REPORT.conversation.map((turn, i) => ({ ...turn, turnIndex: i + 1 })),
      fidelity: {
        frameworkId: approach.id,
        frameworkLabel: approach.label,
        abstained: false,
        abstainReason: "",
        summary: "The tutor started with an open question.",
        drift: [],
        promptVersion: "fidelity-r3",
        runId: "run",
        constructs: {
          elicit: {
            band: "partial",
            score: 1,
            rationale: "The tutor asked a question but skipped the prediction.",
            evidence: [{ turn: 2, transcriptTurn: 2, quote: "Hvilken delopgave", verified: true, role: "tutor" }],
          },
        },
      },
    });
  });

  it("preloads the flagged transcript turn and saves the reviewed additions only after confirmation", async () => {
    render(<TeacherGroupReportPage />);
    await userEvent.click(await screen.findByRole("button", { name: /view full transcript/i }));
    const tutorTurn = screen.getByText(LIVE_REPORT.conversation[1].content).closest("li")!;
    const studentTurn = screen.getByText(LIVE_REPORT.conversation[0].content).closest("li")!;
    expect(within(studentTurn).queryByRole("button", { name: button })).toBeNull();

    await userEvent.click(within(tutorTurn).getByRole("button", { name: button }));
    const context = (await screen.findByTestId("helper-context")).textContent!;
    const evidence = JSON.parse(context.split("\n").at(-1)!);
    expect(evidence).toEqual({
      source: "transcript",
      turn: 2,
      role: "tutor",
      text: LIVE_REPORT.conversation[1].content,
      constructs: ["elicit"],
    });
    expect(screen.getByText("Proposed additions to Elicit")).toBeInTheDocument();
    expect(screen.getByText("+ Ask what observation would change their prediction.")).toBeInTheDocument();
    expect(screen.getByText("+ Giving the group the answer.")).toBeInTheDocument();
    expect(screen.queryByText("+ Ask for a prediction.")).toBeNull();
    expect(save).not.toHaveBeenCalled();

    await userEvent.click(screen.getByRole("button", { name: "Apply", exact: true }));
    expect(screen.getByDisplayValue("Ask what observation would change their prediction.")).toBeInTheDocument();
    expect(save).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Save teaching approach" }));
    expect(save).toHaveBeenCalledTimes(1);
    expect(save).toHaveBeenCalledWith("esru", {
      summary: approach.summary,
      register: "warm",
      provenance: approach.provenance,
      constructs: [{
        name: "Elicit",
        behaviours: [...approach.constructs[0].behaviours, { text: "Ask what observation would change their prediction." }],
        avoid: ["Giving the group the answer."],
      }],
    });
    expect(await screen.findByText("Teaching approach saved.")).toBeInTheDocument();
  });

  it("preloads the rubric finding and its quoted evidence and can close without saving", async () => {
    render(<TeacherGroupReportPage />);
    await userEvent.click(await screen.findByText(/Construct detail/));
    await userEvent.click(await screen.findByRole("button", { name: button }));
    const context = (await screen.findByTestId("helper-context")).textContent!;
    expect(JSON.parse(context.split("\n").at(-1)!)).toMatchObject({
      source: "rubric",
      construct: "elicit",
      judgedBand: "partial",
      rationale: "The tutor asked a question but skipped the prediction.",
      evidence: [{ turn: 2, text: "Hvilken delopgave", verified: true, role: "tutor" }],
    });
    await userEvent.click(screen.getByRole("button", { name: "Apply", exact: true }));
    await userEvent.click(screen.getByRole("button", { name: "Cancel", exact: true }));
    expect(screen.queryByRole("button", { name: "Save teaching approach" })).toBeNull();
    expect(save).not.toHaveBeenCalled();
  });
});
