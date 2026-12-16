import { act, render, renderHook, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";

import { useActivityBuilder } from "@/hooks/useActivityBuilder";
import { LocaleProvider } from "@/i18n";
import { useState } from "react";
import { WorkbenchModeToggle, WorkbenchTable } from "../WorkbenchMode";
import { WizardPreview } from "../activity-wizard/WizardFrame";

vi.mock("@/components/workspace/StudentWorkspace", () => ({
  StudentWorkspace: () => <div data-testid="student-workspace" />,
}));

afterEach(() => { vi.unstubAllEnvs(); });

function setup(enabled: boolean, saved = false) {
  const { result } = renderHook(() => useActivityBuilder());
  if (saved) {
    act(() => {
      const b = result.current;
      b.setTutorNotes("Private instructions");
      b.setTable([{
        key: b.nextElementKey(), id: "observations", title: "Lab", rows: 4,
        columns: [{ key: b.nextElementKey(), id: "duration", kind: "number", label: "Time", unit: "s" }],
      }]);
    });
  }
  function Editor() {
    const [canvas, setCanvas] = useState(!saved);
    return (
      <LocaleProvider locale="en">
        {enabled && <WorkbenchModeToggle canvas={canvas} onToggle={() => setCanvas(!canvas)} />}
        {enabled && canvas ? (
          <WizardPreview builder={result.current} controls={<WorkbenchTable builder={result.current} />} />
        ) : <div>Standard tools</div>}
      </LocaleProvider>
    );
  }
  const view = render(<Editor />);
  return { result, refresh: () => view.rerender(<Editor />), user: userEvent.setup() };
}

const button = (name: RegExp) => screen.getByRole("button", { name });

it("leaves the standard editor alone by default", () => {
  setup(false);
  expect(screen.getByText("Standard tools")).toBeVisible();
  expect(screen.queryByRole("button")).toBeNull();
});

it("adds a named column, returns keyboard focus and shares the draft with the editor", async () => {
  const { user, result, refresh } = setup(true);
  const trigger = button(/add a table/i);
  trigger.focus();
  await user.keyboard("{Enter}");
  expect(button(/apply to draft/i)).toBeDisabled();
  await user.type(screen.getByRole("textbox", { name: /column 1 label/i }), "Time");
  await user.click(button(/apply to draft/i));
  refresh();
  await waitFor(() => expect(button(/edit table/i)).toHaveFocus());
  expect(screen.getByTestId("student-workspace")).toBeVisible();
  await user.click(button(/full editor/i));
  expect(screen.getByText("Standard tools")).toBeVisible();
  expect(result.current.table[0].columns[0].label).toBe("Time");
});

it("keeps multi-table drafts in the full editor", async () => {
  const { user, result, refresh } = setup(true, true);
  const first = result.current.table[0];
  act(() => result.current.setTable([first, { ...first, key: 99, id: "second" }]));
  refresh();
  await user.click(button(/open workbench/i));
  expect(screen.getByText(/change multiple tables/i)).toBeVisible();
  expect(screen.queryByRole("button", { name: /edit table/i })).toBeNull();
  await user.click(button(/full editor/i));
  expect(result.current.table.map((table) => table.id)).toEqual(["observations", "second"]);
});

it("discards on Escape and preserves saved IDs and other settings on Apply", async () => {
  const { user, result, refresh } = setup(true, true);
  const before = result.current.toSavePayload();
  await user.click(button(/open workbench/i));
  await user.click(button(/edit table/i));
  await user.type(screen.getByDisplayValue("Time"), " lost");
  await user.keyboard("{Escape}");
  await waitFor(() => expect(button(/edit table/i)).toHaveFocus());
  expect(result.current.toSavePayload()).toEqual(before);
  await user.click(button(/edit table/i));
  await user.type(screen.getByDisplayValue("Time"), " elapsed");
  await user.click(button(/apply to draft/i));
  refresh();
  await user.click(button(/full editor/i));
  expect(result.current.toSavePayload()).toEqual({
    ...before,
    table: [{ ...before.table[0], columns: [{ ...before.table[0].columns[0], label: "Time elapsed" }] }],
  });
});
