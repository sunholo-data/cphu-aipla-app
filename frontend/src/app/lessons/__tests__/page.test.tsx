import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import LessonsPage from "@/app/lessons/page";
import type { Skill } from "@/types/skill";

// Mock anon-group auth — default to "joined" so the page fires the
// fetch. Individual tests can override via vi.mocked(...).mockReturnValue.
vi.mock("@/contexts/AnonymousGroupAuthProvider", () => ({
  useAnonymousGroupAuth: () => ({
    status: "joined",
    user: { uid: "anon-u", email: "", displayName: null, photoURL: null },
    token: "fake-token",
    expiresAt: Date.now() + 3600_000,
    groupCode: null,
    skillIds: [],
    className: null,
    classId: null,
    error: null,
    join: vi.fn(),
    markExpired: vi.fn(),
    clearStoredToken: vi.fn(),
  }),
}));

// Tests assume non-anon-mode by default so the auth-gate redirect doesn't
// fire; override per-test via isAnonymousGroupAuthMode mock.
vi.mock("@/lib/anonymousGroupAuth", () => ({
  isAnonymousGroupAuthMode: vi.fn(() => false),
  readStoredGroupSession: vi.fn(() => null),
}));

const routerReplace = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: routerReplace, push: vi.fn() }),
}));

vi.mock("@/lib/apiClient", () => ({
  fetchWithAuth: vi.fn(),
}));
import { fetchWithAuth } from "@/lib/apiClient";

function makeSkill(overrides: Partial<Skill> = {}): Skill {
  return {
    name: "demo",
    description: "A demo skill.",
    instructions: "",
    skillMetadata: {
      author: "aipla",
      version: "1.0",
      model: "gemini-2.5-flash",
      thinkingModel: null,
      tools: [],
      toolConfigs: {},
      subSkills: [],
    },
    references: {},
    assets: {},
    skillId: "skill-1",
    slug: "demo",
    displayName: "Demo skill",
    avatar: "",
    ownerEmail: "platform@aipla.dev",
    ownerId: "aipla-platform",
    accessControl: { type: "public" },
    protocols: {
      mcp: { enabled: false },
      a2a: { enabled: false },
      agui: { enabled: false },
      a2ui: { enabled: false },
      mcpApps: { enabled: false },
    },
    initialMessage: "",
    tags: [],
    featured: false,
    usageCount: 0,
    createdAt: 0,
    updatedAt: 0,
    ...overrides,
  };
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

beforeEach(() => {
  vi.mocked(fetchWithAuth).mockReset();
  routerReplace.mockReset();
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("/lessons — student lesson picker", () => {
  it("renders cards for each accessible skill, alphabetised", async () => {
    vi.mocked(fetchWithAuth).mockResolvedValue(
      jsonResponse([
        makeSkill({ skillId: "b", slug: "beta", displayName: "Beta Lesson" }),
        makeSkill({ skillId: "a", slug: "alpha", displayName: "Alpha Lesson" }),
      ]),
    );
    render(<LessonsPage />);
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Alpha Lesson" })).toBeInTheDocument();
    });
    expect(screen.getByRole("heading", { name: "Beta Lesson" })).toBeInTheDocument();

    // Each card links to /chat/@<owner>/<slug>
    const links = screen.getAllByRole("link");
    expect(links.some((a) => a.getAttribute("href") === "/chat/@aipla-platform/alpha")).toBe(true);
    expect(links.some((a) => a.getAttribute("href") === "/chat/@aipla-platform/beta")).toBe(true);
  });

  it("falls back to skill.name when displayName is empty", async () => {
    vi.mocked(fetchWithAuth).mockResolvedValue(
      jsonResponse([
        makeSkill({ skillId: "x", slug: "no-display", displayName: "", name: "rawname" }),
      ]),
    );
    render(<LessonsPage />);
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "rawname" })).toBeInTheDocument();
    });
  });

  it("renders the avatar image when set on the skill", async () => {
    vi.mocked(fetchWithAuth).mockResolvedValue(
      jsonResponse([
        makeSkill({
          displayName: "With Image",
          avatar: "/lesson-images/problem-set-hints.svg",
        }),
      ]),
    );
    const { container } = render(<LessonsPage />);
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "With Image" })).toBeInTheDocument();
    });
    // The cover image is decorative (alt="" + aria-hidden) so it's out
    // of the a11y tree — query by tag. Scoped to <main>: the page also
    // renders SiteFooter, whose KU mark is an <img> too.
    const img = container.querySelector("main img");
    expect(img).not.toBeNull();
    expect(img).toHaveAttribute("src", "/lesson-images/problem-set-hints.svg");
  });

  it("renders the fallback cover when avatar is empty", async () => {
    vi.mocked(fetchWithAuth).mockResolvedValue(
      jsonResponse([makeSkill({ displayName: "No Image", avatar: "" })]),
    );
    const { container } = render(<LessonsPage />);
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "No Image" })).toBeInTheDocument();
    });
    // No cover <img>; the fallback uses an inline lucide icon. Scoped to
    // <main> so SiteFooter's KU mark doesn't count as a cover.
    expect(container.querySelector("main img")).toBeNull();
  });

  it("renders the empty state when zero skills are accessible", async () => {
    vi.mocked(fetchWithAuth).mockResolvedValue(jsonResponse([]));
    render(<LessonsPage />);
    await waitFor(() => {
      expect(screen.getByText(/din lærer har ikke tilføjet en aktivitet/i)).toBeInTheDocument();
    });
    // Bilingual — clearer English: it's a setup step, not a blank.
    expect(screen.getByText(/din lærer har ikke tilføjet en aktivitet/i)).toBeInTheDocument();
  });

  it("renders the error banner when fetch rejects, with retry", async () => {
    const user = userEvent.setup();
    vi.mocked(fetchWithAuth)
      .mockRejectedValueOnce(new Error("boom"))
      .mockResolvedValueOnce(
        jsonResponse([makeSkill({ displayName: "After retry" })]),
      );
    render(<LessonsPage />);
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/boom/);
    });

    await user.click(screen.getByRole("button", { name: /prøv igen/i }));
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "After retry" })).toBeInTheDocument();
    });
  });

  it("renders an error banner on non-2xx response", async () => {
    vi.mocked(fetchWithAuth).mockResolvedValue(jsonResponse({}, 500));
    render(<LessonsPage />);
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/HTTP 500/);
    });
  });

  it.each([true, false])("waits for group storage before routing on reload (session restored: %s)", async (restored) => {
    const anonAuth = await import("@/lib/anonymousGroupAuth");
    vi.mocked(anonAuth.isAnonymousGroupAuthMode).mockReturnValue(true);

    const groupAuthProvider = await import("@/contexts/AnonymousGroupAuthProvider");
    let hydrated = false;
    (groupAuthProvider as { useAnonymousGroupAuth: () => unknown }).useAnonymousGroupAuth = () => ({
      hydrated,
      status: hydrated && restored ? "joined" : "idle",
      user: null,
      token: null,
      expiresAt: null,
      groupCode: null,
      skillIds: [],
      className: null,
      classId: null,
      error: null,
      join: vi.fn(),
      markExpired: vi.fn(),
      clearStoredToken: vi.fn(),
    });

    vi.mocked(fetchWithAuth).mockResolvedValue(jsonResponse({ activities: [] }));
    const { rerender } = render(<LessonsPage />);
    expect(routerReplace).not.toHaveBeenCalled();
    expect(fetchWithAuth).not.toHaveBeenCalled();
    hydrated = true;
    rerender(<LessonsPage />);
    if (restored) {
      await waitFor(() => expect(fetchWithAuth).toHaveBeenCalledWith("/api/proxy/api/auth/group/my-activities"));
      expect(routerReplace).not.toHaveBeenCalled();
    } else {
      expect(routerReplace).toHaveBeenCalledWith("/group");
      expect(fetchWithAuth).not.toHaveBeenCalled();
    }
  });
});

describe("class banner on /lessons", () => {
  it("renders class name banner when anon-group className is set", async () => {
    const anonAuth = await import("@/lib/anonymousGroupAuth");
    vi.mocked(anonAuth.isAnonymousGroupAuthMode).mockReturnValue(true);

    const groupAuthProvider = await import("@/contexts/AnonymousGroupAuthProvider");
    (groupAuthProvider as { useAnonymousGroupAuth: () => unknown }).useAnonymousGroupAuth = () => ({
      status: "joined",
      user: { uid: "anon-u", email: "", displayName: null, photoURL: null },
      token: "fake-token",
      expiresAt: Date.now() + 3600_000,
      groupCode: "HOLD-9A",
      skillIds: [],
      className: "Hold 9A",
      classId: "cls-abc123",
      error: null,
      join: vi.fn(),
      markExpired: vi.fn(),
      clearStoredToken: vi.fn(),
    });

    vi.mocked(fetchWithAuth).mockResolvedValue(jsonResponse([]));
    render(<LessonsPage />);
    await waitFor(() => {
      expect(screen.getByText(/hold 9a/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/^Klasse:/)).toBeInTheDocument();
  });

  it("omits class banner when className is null", async () => {
    const anonAuth = await import("@/lib/anonymousGroupAuth");
    vi.mocked(anonAuth.isAnonymousGroupAuthMode).mockReturnValue(true);

    const groupAuthProvider = await import("@/contexts/AnonymousGroupAuthProvider");
    (groupAuthProvider as { useAnonymousGroupAuth: () => unknown }).useAnonymousGroupAuth = () => ({
      status: "joined",
      user: { uid: "anon-u", email: "", displayName: null, photoURL: null },
      token: "fake-token",
      expiresAt: Date.now() + 3600_000,
      groupCode: null,
      skillIds: [],
      className: null,
      classId: null,
      error: null,
      join: vi.fn(),
      markExpired: vi.fn(),
      clearStoredToken: vi.fn(),
    });

    vi.mocked(fetchWithAuth).mockResolvedValue(jsonResponse([]));
    render(<LessonsPage />);
    await waitFor(() => {
      expect(screen.getByText(/din lærer har ikke tilføjet en aktivitet/i)).toBeInTheDocument();
    });
    expect(screen.queryByText(/^Klasse:/)).toBeNull();
  });
});

// 1.1.108 audit item 2 — no single activity is open on the picker, so it speaks
// the class's language only when every assigned activity agrees.
describe("lesson picker language", () => {
  async function joinedAs(activities: Array<{ activityId: string; title: string; language?: string }>) {
    const anonAuth = await import("@/lib/anonymousGroupAuth");
    vi.mocked(anonAuth.isAnonymousGroupAuthMode).mockReturnValue(true);
    const groupAuthProvider = await import("@/contexts/AnonymousGroupAuthProvider");
    (groupAuthProvider as { useAnonymousGroupAuth: () => unknown }).useAnonymousGroupAuth = () => ({
      status: "joined",
      user: { uid: "anon-u", email: "", displayName: null, photoURL: null },
      token: "fake-token",
      expiresAt: Date.now() + 3600_000,
      groupCode: "HOLD-9A",
      skillIds: [],
      className: "Hold 9A",
      classId: "cls-abc123",
      error: null,
      join: vi.fn(),
      markExpired: vi.fn(),
      clearStoredToken: vi.fn(),
    });
    vi.mocked(fetchWithAuth).mockResolvedValue(
      jsonResponse({
        activities: activities.map((a) => ({ skillId: "concept-skill", ...a })),
        class_name: "Hold 9A",
      }),
    );
    render(<LessonsPage />);
    await waitFor(() => expect(screen.getByRole("heading", { level: 3, name: activities[0].title })).toBeInTheDocument());
  }

  it("is English — with no Danish letters — when every activity is English", async () => {
    await joinedAs([
      { activityId: "act-1", title: "Energy", language: "en" },
      { activityId: "act-2", title: "Momentum", language: "en" },
    ]);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(/^Activities$/);
    // The page's own content. The site footer is shared chrome, bilingual on
    // every page by design (site-wide language is M3's decision, not this one).
    expect(screen.getByRole("main").textContent ?? "").not.toMatch(/[æøåÆØÅ]/);
    expect(screen.getByRole("button", { name: "Change code" })).toBeInTheDocument();
  });

  it("is Danish when every activity is Danish", async () => {
    await joinedAs([{ activityId: "act-1", title: "Energi", language: "da" }]);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(/^Aktiviteter$/);
  });

  it("falls back to the site default when the activities disagree", async () => {
    await joinedAs([
      { activityId: "act-1", title: "Energi", language: "da" },
      { activityId: "act-2", title: "Momentum", language: "en" },
    ]);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(/^Aktiviteter$/);
  });

  it("lets the person's own choice beat the class language (1.1.108 user locale)", async () => {
    // In-memory localStorage (Node's global shadows jsdom's in this runner).
    const store = new Map<string, string>([["aipla.uiLocale", "en"]]);
    Object.defineProperty(window, "localStorage", {
      configurable: true,
      value: {
        getItem: (k: string) => store.get(k) ?? null,
        setItem: (k: string, v: string) => void store.set(k, v),
        removeItem: (k: string) => void store.delete(k),
      },
    });
    const { UserLocaleProvider } = await import("@/i18n/userLocale");
    const anonAuth = await import("@/lib/anonymousGroupAuth");
    vi.mocked(anonAuth.isAnonymousGroupAuthMode).mockReturnValue(true);
    vi.mocked(fetchWithAuth).mockResolvedValue(
      jsonResponse({
        activities: [{ activityId: "act-1", skillId: "s", title: "Energi", language: "da" }],
        class_name: "Hold 9A",
      }),
    );
    render(
      <UserLocaleProvider>
        <LessonsPage />
      </UserLocaleProvider>,
    );
    await waitFor(() => expect(screen.getByRole("heading", { level: 3, name: "Energi" })).toBeInTheDocument());
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(/^Activities$/);
  });
});

