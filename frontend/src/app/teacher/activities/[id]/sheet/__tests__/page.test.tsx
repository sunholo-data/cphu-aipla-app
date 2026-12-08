import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

// 2026-12-08 — the activity's own sheet, from the library and the editor:
// no class, so one page with the code left blank.
vi.mock("next/navigation", () => ({ useParams: () => ({ id: "act-1" }) }));
const getActivitySheet = vi.fn();
vi.mock("@/lib/activitySheetApi", async (orig) => ({
  ...(await orig<typeof import("@/lib/activitySheetApi")>()),
  getActivitySheet: (...a: unknown[]) => getActivitySheet(...a),
}));

import ActivityOwnSheetPage from "@/app/teacher/activities/[id]/sheet/page";
import { LocaleProvider } from "@/i18n";
import { activitySheetHref } from "@/lib/activitySheetHref";

beforeEach(() => getActivitySheet.mockReset());

describe("ActivityOwnSheetPage", () => {
  it("shows the one blank sheet, says why there is no code, and links back to the activity", async () => {
    getActivitySheet.mockResolvedValue({
      title: "Boldkast",
      language: "da",
      sheets: [{ code: null, markdown: "# Boldkast\n" }],
    });
    render(
      <LocaleProvider locale="en">
        <ActivityOwnSheetPage />
      </LocaleProvider>,
    );
    expect(await screen.findByText(/Printed without a class/)).toBeInTheDocument();
    expect(getActivitySheet).toHaveBeenCalledWith("act-1");
    expect(screen.getByRole("link", { name: /Back to the activity/ })).toHaveAttribute(
      "href",
      "/teacher/activities/act-1",
    );
    expect(screen.getByTestId("sheet-download-word")).toBeInTheDocument();
  });
});

describe("activitySheetHref", () => {
  it("goes to the class sheet with a class, else the activity's own", () => {
    expect(activitySheetHref("act 1", "c/1")).toBe("/teacher/classes/c%2F1/sheet/act%201");
    expect(activitySheetHref("act-1")).toBe("/teacher/activities/act-1/sheet");
  });
});
