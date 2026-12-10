// CONCEPT-2 M5 — the class's concepts across the year.
//
// The property this file defends: a class's standing on a concept is the SPREAD
// of its groups, never a union. 1.1.121 M0 proposed the union; a view that
// rendered one would pass a naive "the concept appears" test, so every
// assertion here is about the split being VISIBLE.

import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const mockFetch = vi.fn();
vi.mock("@/lib/apiClient", () => ({
  fetchWithTeacherAuth: (...args: unknown[]) => mockFetch(...args),
}));

import { ClassConceptGraph } from "@/components/teacher/ClassConceptGraph";

const ROLLUP = {
  classId: "cls-1",
  groups: ["grp-a", "grp-b", "grp-c"],
  classGroups: ["grp-a", "grp-b", "grp-c", "grp-d"],
  edges: [{ from: "vektorer", to: "projektil" }],
  concepts: [
    {
      concept: "Vektorer",
      key: "vektorer",
      byGroup: { "grp-a": "demonstrated", "grp-b": "not_yet", "grp-c": "partial" },
      counts: { demonstrated: 1, partial: 1, not_yet: 1 },
      activityIds: ["act-1"],
      flags: [{ groupId: "grp-b", kind: "provenance" }],
    },
    {
      concept: "Projektil",
      key: "projektil",
      byGroup: { "grp-a": "partial" },
      counts: { demonstrated: 0, partial: 1, not_yet: 0 },
      activityIds: ["act-1", "act-2"],
      flags: [{ groupId: "grp-a", kind: "regressed" }],
    },
  ],
};

function ok(body: unknown): Response {
  return { ok: true, status: 200, json: async () => body } as Response;
}

beforeEach(() => {
  mockFetch.mockReset();
});

describe("ClassConceptGraph", () => {
  it("renders every concept with a segment per status, not one winning colour", async () => {
    mockFetch.mockResolvedValue(ok(ROLLUP));
    render(<ClassConceptGraph classId="cls-1" />);

    await screen.findByTestId("class-concept-graph");
    expect(screen.getByTestId("concept-node-vektorer")).toBeInTheDocument();
    // One group in each of three states → three segments. A union would render
    // this node as a single "demonstrated".
    expect(screen.getByTestId("spread-vektorer-demonstrated")).toBeInTheDocument();
    expect(screen.getByTestId("spread-vektorer-partial")).toBeInTheDocument();
    expect(screen.getByTestId("spread-vektorer-not_yet")).toBeInTheDocument();
  });

  it("shows groups that never met a concept as their own segment, not as not_yet", async () => {
    mockFetch.mockResolvedValue(ok(ROLLUP));
    render(<ClassConceptGraph classId="cls-1" />);
    await screen.findByTestId("class-concept-graph");

    // The class has four groups; one has no record for Vektorer at all.
    expect(screen.getByTestId("spread-vektorer-notSeen")).toBeInTheDocument();
    // Projektil: only grp-a has a record, so three groups never met it and
    // NONE of them is counted as having failed to show it.
    expect(screen.getByTestId("spread-projektil-notSeen")).toBeInTheDocument();
    expect(screen.queryByTestId("spread-projektil-not_yet")).not.toBeInTheDocument();
  });

  it("names every group on a selected concept, including the ones with no record", async () => {
    mockFetch.mockResolvedValue(ok(ROLLUP));
    render(<ClassConceptGraph classId="cls-1" />);
    await screen.findByTestId("class-concept-graph");

    await userEvent.click(screen.getByTestId("concept-node-vektorer"));
    const detail = await screen.findByTestId("class-concept-detail");
    expect(detail).toHaveTextContent("grp-a");
    expect(detail).toHaveTextContent("forstået");
    expect(detail).toHaveTextContent("på vej");
    expect(detail).toHaveTextContent("ikke vist endnu");
    // grp-d has no record — named, and named as absent rather than as failing.
    expect(detail).toHaveTextContent("grp-d");
    expect(detail).toHaveTextContent("har ikke mødt begrebet");
  });

  it("links to group reports and each activity that maps the concept", async () => {
    mockFetch.mockResolvedValue(ok(ROLLUP));
    render(<ClassConceptGraph classId="cls-1" />);
    await screen.findByTestId("class-concept-graph");

    const matrix = screen.getByRole("table", { name: "Fremskridt efter gruppe og begreb" });
    for (const group of ROLLUP.classGroups) {
      expect(within(matrix).getByRole("link", { name: `Åbn rapport og transskription for ${group}` }))
        .toHaveAttribute("href", `/teacher/reports/groups/${group}`);
    }

    const shared = screen.getByRole("heading", { name: "Begreber på tværs af aktiviteter" }).closest("section")!;
    expect(shared).toHaveTextContent("Projektil");
    expect(shared).not.toHaveTextContent("Vektorer");
    expect(within(shared).getByRole("link", { name: "act-1" }))
      .toHaveAttribute("href", "/teacher/activities/act-1?classId=cls-1");
    expect(within(shared).getByRole("link", { name: "act-2" }))
      .toHaveAttribute("href", "/teacher/activities/act-2?classId=cls-1");

    await userEvent.click(screen.getByTestId("concept-node-vektorer"));
    const detail = within(screen.getByTestId("class-concept-detail"));
    expect(detail.getByRole("link", { name: "act-1" }))
      .toHaveAttribute("href", "/teacher/activities/act-1?classId=cls-1");
    expect(detail.queryByRole("link", { name: "act-2" })).not.toBeInTheDocument();
    expect(detail.getByRole("link", { name: "Åbn rapport og transskription for grp-b" }))
      .toHaveAttribute("href", "/teacher/reports/groups/grp-b");
  });

  it("focuses the graph, matrix and selected concept on one group and restores the class view", async () => {
    mockFetch.mockResolvedValue(ok(ROLLUP));
    render(<ClassConceptGraph classId="cls-1" />);
    const filter = await screen.findByRole("combobox", { name: "Vis fremskridt for" });
    await userEvent.click(screen.getByTestId("concept-node-vektorer"));
    await userEvent.selectOptions(filter, "grp-b");

    expect(screen.getByTestId("spread-vektorer-not_yet")).toBeInTheDocument();
    expect(screen.queryByTestId("spread-vektorer-demonstrated")).not.toBeInTheDocument();
    expect(screen.queryByTestId("spread-vektorer-partial")).not.toBeInTheDocument();
    expect(screen.queryByTestId("spread-vektorer-notSeen")).not.toBeInTheDocument();
    expect(screen.getByTestId("spread-projektil-notSeen")).toBeInTheDocument();

    const matrix = within(screen.getByRole("table"));
    expect(matrix.getAllByRole("rowheader")).toHaveLength(1);
    expect(matrix.getByRole("rowheader")).toHaveTextContent("grp-b");
    const detail = within(screen.getByTestId("class-concept-detail"));
    expect(detail.getByRole("link", { name: "Åbn rapport og transskription for grp-b" })).toBeInTheDocument();
    expect(detail.queryByRole("link", { name: "Åbn rapport og transskription for grp-a" })).not.toBeInTheDocument();
    expect(detail.getByText("AI'ens løbende og dens tjek er uenige")).toBeInTheDocument();

    await userEvent.selectOptions(filter, "");
    expect(screen.getByTestId("spread-vektorer-demonstrated")).toBeInTheDocument();
    expect(matrix.getAllByRole("rowheader")).toHaveLength(4);
    expect(mockFetch).toHaveBeenCalledTimes(1);
  });

  it("shows each group's status and flags in the corresponding concept cell", async () => {
    mockFetch.mockResolvedValue(ok(ROLLUP));
    render(<ClassConceptGraph classId="cls-1" />);
    const matrix = within(await screen.findByRole("table"));
    expect(matrix.getAllByRole("columnheader").map((header) => header.textContent))
      .toEqual(["Gruppe", "Vektorer", "Projektil"]);

    const rows = matrix.getAllByRole("row").slice(1);
    const cells = rows.map((row) => within(row).getAllByRole("cell"));
    const expected = [
      [["forstået"], ["på vej", "er gået tilbage siden sidst"]],
      [["ikke vist endnu", "AI'ens løbende og dens tjek er uenige"], ["har ikke mødt begrebet"]],
      [["på vej"], ["har ikke mødt begrebet"]],
      [["har ikke mødt begrebet"], ["har ikke mødt begrebet"]],
    ];
    expect(rows).toHaveLength(expected.length);
    expected.forEach((row, groupIndex) => {
      row.forEach((labels, conceptIndex) => {
        const cell = cells[groupIndex][conceptIndex];
        for (const label of labels) expect(within(cell).getByText(label)).toBeInTheDocument();
        expect(cell.textContent).toBe(labels.join(""));
      });
    });
  });

  it("records the teacher's own read for one group and re-reads the store", async () => {
    mockFetch.mockResolvedValue(ok(ROLLUP));
    render(<ClassConceptGraph classId="cls-1" />);
    await screen.findByTestId("class-concept-graph");
    await userEvent.click(screen.getByTestId("concept-node-vektorer"));

    mockFetch.mockClear();
    mockFetch.mockResolvedValue(ok(ROLLUP));
    await userEvent.click(screen.getByLabelText("Sæt Vektorer til forstået for grp-b"));

    const [url, init] = mockFetch.mock.calls[0];
    expect(url).toBe("/api/proxy/api/classes/cls-1/concept-override");
    expect(JSON.parse((init as RequestInit).body as string)).toEqual({
      concept: "Vektorer",
      groupId: "grp-b",
      status: "demonstrated",
    });
    // The server writes to every activity that maps the concept, so the panel
    // must re-read rather than patch its own guess in.
    await waitFor(() => expect(mockFetch.mock.calls.length).toBeGreaterThan(1));
  });

  it("shows a designed empty state before any group has been checked off", async () => {
    mockFetch.mockResolvedValue(ok({ ...ROLLUP, concepts: [], edges: [], groups: [] }));
    render(<ClassConceptGraph classId="cls-1" />);
    expect(await screen.findByTestId("class-concept-empty")).toBeInTheDocument();
  });

  it("degrades to a message when the rollup cannot be read — never takes the page with it", async () => {
    mockFetch.mockResolvedValue({ ok: false, status: 500 } as Response);
    render(<ClassConceptGraph classId="cls-1" />);
    await waitFor(() => expect(screen.getByText(/kunne ikke hentes/i)).toBeInTheDocument());
  });
});
