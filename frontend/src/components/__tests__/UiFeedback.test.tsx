import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import FeedbackPage from "@/app/teacher/insights/feedback/page";
import { UiFeedback } from "@/components/UiFeedback";
import { LocaleProvider } from "@/i18n";
import { teacherFeedbackScreen, type FeedbackScreen } from "@/lib/uiFeedback";

const mocks = vi.hoisted(() => ({
  environment: vi.fn(),
  researcher: vi.fn(),
  teacher: vi.fn(),
  group: vi.fn(),
}));

vi.mock("@/hooks/useEnvironment", () => ({ useEnvironment: mocks.environment }));
vi.mock("@/hooks/useIsResearcher", () => ({ useIsResearcher: mocks.researcher }));
vi.mock("@/lib/apiClient", () => ({ fetchWithTeacherAuth: mocks.teacher, fetchWithAuth: mocks.group }));
vi.mock("next/navigation", () => ({ usePathname: () => "/teacher/insights/feedback" }));

function open(page: FeedbackScreen, locale: "en" | "da" = "en") {
  render(<LocaleProvider locale={locale}><UiFeedback screen={page} /></LocaleProvider>);
  fireEvent.click(screen.getByRole("button", { name: "Feedback" }));
}

beforeEach(() => {
  vi.resetAllMocks();
  mocks.environment.mockReturnValue({ env: "test" });
  mocks.researcher.mockReturnValue(false);
});

describe("Feedback", () => {
  it.each(["prod", "unknown", null])("stays hidden in %s, including for a researcher", (env) => {
    mocks.environment.mockReturnValue(env ? { env } : null);
    mocks.researcher.mockReturnValue(true);
    render(<><UiFeedback screen="classes" /><FeedbackPage /></>);
    expect(screen.queryByRole("button", { name: "Feedback" })).not.toBeInTheDocument();
    expect(mocks.teacher).not.toHaveBeenCalled();
  });

  it("only sends a deliberate vote, the safe area label and the note the teacher typed", async () => {
    const area = teacherFeedbackScreen("/teacher/activities/private-identifier?code=private#student");
    expect(area).toBe("editActivity");
    mocks.teacher.mockResolvedValue({ status: 204 });
    open(area);
    expect(screen.getByRole("dialog")).toHaveAccessibleName("How was this page?");
    const submit = screen.getByRole("button", { name: "Send feedback" });
    expect(submit).toBeDisabled();
    fireEvent.click(screen.getByRole("radio", { name: "Needs work" }));
    fireEvent.click(screen.getByRole("button", { name: "Layout" }));
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "  Keep Next still  " } });
    expect(mocks.teacher).not.toHaveBeenCalled();
    fireEvent.click(submit);
    await screen.findByText("Your feedback has been saved.");
    expect(mocks.group).not.toHaveBeenCalled();
    const [url, options] = mocks.teacher.mock.calls[0];
    expect(url).toBe("/api/proxy/api/ui-feedback");
    expect(options.referrerPolicy).toBe("no-referrer");
    expect(JSON.parse(options.body)).toEqual({
      requestId: expect.stringMatching(/^[a-f0-9-]{36}$/), screen: "editActivity", language: "en",
      viewport: "wide", comment: "Keep Next still", topic: "layout", rating: "bad",
    });
    fireEvent.click(screen.getByRole("button", { name: "Done" }));
    fireEvent.click(screen.getByRole("button", { name: "Feedback" }));
    expect(screen.getByRole("textbox")).toHaveValue("");
    expect(screen.getByRole("button", { name: "Send feedback" })).toBeDisabled();
  });

  it("discards a cancelled draft without making a request", () => {
    open("newActivity");
    fireEvent.click(screen.getByRole("radio", { name: "Worked well" }));
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "private draft" } });
    fireEvent.click(screen.getByRole("button", { name: "Close" }));
    expect(mocks.teacher).not.toHaveBeenCalled();
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it.each(["lessons", "chat"] as const)("uses group auth and preset answers only on %s", async (page) => {
    mocks.group.mockResolvedValue({ status: 204 });
    open(page, "da");
    expect(screen.queryByRole("textbox")).toBeNull();
    fireEvent.click(screen.getByRole("radio", { name: "Det fungerede" }));
    fireEvent.click(screen.getByRole("button", { name: "Værktøjer" }));
    fireEvent.click(screen.getByRole("button", { name: "Send feedback" }));
    await screen.findByText("Din feedback er gemt.");
    expect(mocks.teacher).not.toHaveBeenCalled();
    expect(JSON.parse(mocks.group.mock.calls[0][1].body)).toEqual({
      requestId: expect.any(String), screen: page, language: "da",
      viewport: "wide", topic: "tools", rating: "good",
    });
  });

  it("preserves the note and request ID on a retry after a lost response", async () => {
    mocks.teacher.mockRejectedValueOnce(new Error("offline")).mockResolvedValueOnce({ status: 204 });
    open("classes");
    fireEvent.click(screen.getByRole("radio", { name: "Worked well" }));
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "Clear labels" } });
    fireEvent.click(screen.getByRole("button", { name: "Send feedback" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/Try again/);
    expect(screen.getByRole("textbox")).toHaveValue("Clear labels");
    fireEvent.click(screen.getByRole("button", { name: "Send feedback" }));
    await screen.findByText("Your feedback has been saved.");
    expect(mocks.teacher.mock.calls[0][1].body).toEqual(mocks.teacher.mock.calls[1][1].body);
  });

  it("shows a useful privacy error and accepts an edited note", async () => {
    mocks.teacher.mockResolvedValueOnce({ status: 400 }).mockResolvedValueOnce({ status: 204 });
    open("settings");
    fireEvent.click(screen.getByRole("radio", { name: "Needs work" }));
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "private@example.invalid" } });
    fireEvent.click(screen.getByRole("button", { name: "Send feedback" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/Remove any links/);
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "Too many steps" } });
    fireEvent.click(screen.getByRole("button", { name: "Send feedback" }));
    await screen.findByText("Your feedback has been saved.");
    expect(JSON.parse(mocks.teacher.mock.calls[1][1].body).comment).toBe("Too many steps");
  });

  it("maps only known routes", () => {
    expect(teacherFeedbackScreen("/teacher/classes/secret")).toBe("class");
    expect(teacherFeedbackScreen("/teacher/activities/new?classId=secret")).toBe("newActivity");
    expect(teacherFeedbackScreen("/teacher/research/frameworks")).toBe("tutors");
    expect(teacherFeedbackScreen("/teacher/secret")).toBe("teacher");
  });
});

describe("Feedback review", () => {
  it("does not fetch reports for ordinary teachers", () => {
    render(<LocaleProvider locale="en"><FeedbackPage /></LocaleProvider>);
    expect(screen.getByText(/Only researchers/)).toBeInTheDocument();
    expect(mocks.teacher).not.toHaveBeenCalled();
  });

  it("shows the review tab, filters by rating, page and topic, and can refresh", async () => {
    mocks.researcher.mockReturnValue(true);
    const common = { language: "da", viewport: "wide", submittedAt: "2026-01-01T10:01:00+00:00" };
    mocks.teacher.mockResolvedValueOnce({ ok: true, json: async () => [
      { ...common, rating: "good", screen: "activities", comment: "Easy to find", topic: "navigation" },
      { ...common, rating: "bad", screen: "newActivity", comment: "Hard to read", topic: "layout" },
    ] }).mockResolvedValueOnce({ ok: true, json: async () => [] });
    render(<LocaleProvider locale="en"><FeedbackPage /></LocaleProvider>);
    await screen.findByText("Easy to find");
    expect(screen.getByRole("link", { name: "Feedback" })).toHaveAttribute("aria-current", "page");
    expect(mocks.teacher.mock.calls[0][0]).toBe("/api/proxy/api/research/ui-feedback");
    expect(screen.getByRole("status")).toHaveTextContent("2 responses");
    fireEvent.click(screen.getByRole("button", { name: /Needs work/ }));
    expect(screen.queryByText("Easy to find")).toBeNull();
    expect(screen.getByText("Hard to read")).toBeVisible();
    fireEvent.change(screen.getByLabelText("Page"), { target: { value: "activities" } });
    expect(screen.getByRole("status")).toHaveTextContent(/No responses/);
    fireEvent.click(screen.getByRole("button", { name: /All responses/ }));
    expect(screen.getByText("Easy to find")).toBeVisible();
    fireEvent.change(screen.getByLabelText("Topic"), { target: { value: "tools" } });
    expect(screen.getByRole("status")).toHaveTextContent(/No responses/);
    fireEvent.click(screen.getByRole("button", { name: "Refresh" }));
    await screen.findByText("No feedback yet.");
    expect(mocks.group).not.toHaveBeenCalled();
  });

  it("distinguishes a failed lookup from an empty collection", async () => {
    mocks.researcher.mockReturnValue(true);
    mocks.teacher.mockResolvedValue({ ok: false, status: 503 });
    render(<LocaleProvider locale="en"><FeedbackPage /></LocaleProvider>);
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Feedback could not be loaded."));
    expect(screen.queryByText("No feedback yet.")).toBeNull();
  });
});
