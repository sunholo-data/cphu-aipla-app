/**
 * /group page tests (sprint 2.11, M3).
 *
 * Covers:
 *   - render in anonymous-group mode (form visible)
 *   - render in other modes (friendly "not available" message)
 *   - happy join → redirect to /
 *   - error states render typed messages
 *   - button disabled while joining
 */
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { LocaleProvider } from "@/i18n";
import { UserLocaleProvider } from "@/i18n/userLocale";
import { beforeEach, describe, expect, it, vi } from "vitest";

// Mock the auth-mode helper so each test can switch modes.
const isAnonymousGroupAuthModeMock = vi.fn();
vi.mock("@/lib/anonymousGroupAuth", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/anonymousGroupAuth")>();
  return {
    ...actual,
    isAnonymousGroupAuthMode: () => isAnonymousGroupAuthModeMock(),
  };
});

// Mock Next.js router; capture replace() calls.
const routerReplaceMock = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({
    replace: routerReplaceMock,
    push: vi.fn(),
    back: vi.fn(),
    forward: vi.fn(),
    refresh: vi.fn(),
    prefetch: vi.fn(),
  }),
}));

const fetchMock = vi.fn();
vi.stubGlobal("fetch", fetchMock);

import { AnonymousGroupAuthProvider } from "@/contexts/AnonymousGroupAuthProvider";
import { resetEnvironmentCache } from "@/lib/environment";

// 1.1.108 — the page speaks the person's own language. These behaviour tests
// assert English, so they pin it; the Danish default + the switch have their
// own test below.
function wrap(node: ReactNode) {
  return (
    <LocaleProvider locale="en">
      <AnonymousGroupAuthProvider>{node}</AnonymousGroupAuthProvider>
    </LocaleProvider>
  );
}

beforeEach(() => {
  isAnonymousGroupAuthModeMock.mockReturnValue(true);
  routerReplaceMock.mockReset();
  fetchMock.mockReset();
  sessionStorage.clear();
});

async function importPage() {
  const mod = await import("@/app/(site)/group/page");
  return mod.default;
}

describe("/group page — mode gating", () => {
  it("renders the friendly fallback when NOT in anonymous-group mode", async () => {
    isAnonymousGroupAuthModeMock.mockReturnValue(false);
    const Page = await importPage();
    render(wrap(<Page />));
    expect(screen.getByText(/not available/i)).toBeInTheDocument();
    expect(screen.queryByLabelText(/group code/i)).not.toBeInTheDocument();
  });

  it("renders the form when in anonymous-group mode", async () => {
    isAnonymousGroupAuthModeMock.mockReturnValue(true);
    const Page = await importPage();
    render(wrap(<Page />));
    expect(screen.getByLabelText(/group code/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /join/i })).toBeInTheDocument();
  });

  // AIPLA v0.1 (Jutland demo) — Danish stx audience. Danish copy must
  // render alongside the English fallback. See M2 in
  // docs/design/aipla/v0.1.0-jutland/jutland-demo-sprint.md.
  it("speaks ONE language — Danish until the person picks English (1.1.108)", async () => {
    isAnonymousGroupAuthModeMock.mockReturnValue(true);
    // In-memory localStorage: Node's own global shadows jsdom's in this runner
    // (same shape as _ClassListSheet.test.tsx).
    const store = new Map<string, string>();
    Object.defineProperty(window, "localStorage", {
      configurable: true,
      value: {
        getItem: (k: string) => store.get(k) ?? null,
        setItem: (k: string, v: string) => void store.set(k, v),
        removeItem: (k: string) => void store.delete(k),
      },
    });
    const Page = await importPage();
    render(
      <UserLocaleProvider>
        <AnonymousGroupAuthProvider>
          <Page />
        </AnonymousGroupAuthProvider>
      </UserLocaleProvider>,
    );
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(/^Tilslut din gruppe$/);
    expect(screen.getByText(/Din lærer har givet dig en kort kode/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Tilslut" })).toBeInTheDocument();
    expect(screen.getByText(/skal du bare skrive koden igen/)).toBeInTheDocument();
    expect(screen.queryByText(/Join your group/)).toBeNull();

    // The switch: English, and remembered for next time.
    fireEvent.click(screen.getByRole("button", { name: "en" }));
    expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent(/^Join your group$/);
    expect(screen.getByRole("button", { name: "Join" })).toBeInTheDocument();
    expect(store.get("aipla.uiLocale")).toBe("en");
  });
});

describe("/group page — happy join", () => {
  it("calls join + redirects to /lessons on success", async () => {
    fetchMock.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: async () => ({
        token: "t",
        uid: "anon-X-y",
        expires_at: Date.now() / 1000 + 3600,
      }),
    } as Response);
    const Page = await importPage();
    render(wrap(<Page />));

    fireEvent.change(screen.getByLabelText(/group code/i), {
      target: { value: "phys-7k2n" },
    });
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /join/i }));
    });
    await waitFor(() => {
      // 1.B (2026-05-26) — joined user routes to /lessons (the lesson
      // picker), not a hardcoded chat URL. The picker fetches accessible
      // skills via the same evaluator that gates other endpoints.
      expect(routerReplaceMock).toHaveBeenCalledWith("/lessons");
    });
  });

  it("disables the button while joining", async () => {
    // Resolves never — keeps the provider in 'joining' state.
    fetchMock.mockImplementationOnce(() => new Promise(() => {}));
    const Page = await importPage();
    render(wrap(<Page />));

    fireEvent.change(screen.getByLabelText(/group code/i), {
      target: { value: "PHYS-7K2N" },
    });
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /join/i }));
    });
    expect(screen.getByRole("button", { name: /joining/i })).toBeDisabled();
  });
});

describe("/group page — typed error rendering", () => {
  async function submitWith(status: number, body: unknown) {
    fetchMock.mockResolvedValueOnce({
      ok: false,
      status,
      json: async () => body,
    } as Response);
    const Page = await importPage();
    render(wrap(<Page />));
    fireEvent.change(screen.getByLabelText(/group code/i), {
      target: { value: "X-Y" },
    });
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /join/i }));
    });
  }

  it("renders unknown_or_revoked message on 401", async () => {
    await submitWith(401, { detail: "group not found" });
    expect(
      await screen.findByText(/code not found, expired, or revoked/i),
    ).toBeInTheDocument();
  });

  it("renders rate-limited message with retry seconds on 429", async () => {
    await submitWith(429, { detail: "rate limit exceeded; retry after 7s" });
    expect(
      await screen.findByText(/try again in 7s/i),
    ).toBeInTheDocument();
  });

  it("renders at-capacity message on 503", async () => {
    await submitWith(503, { detail: "cap exceeded" });
    expect(
      await screen.findByText(/group is at capacity/i),
    ).toBeInTheDocument();
  });

  // 1.1.151 F4 — a one-word typo of a live code gets ONE "did you mean",
  // confirmed by the student; the page never joins the suggestion on its own.
  it("offers the server's suggestion and joins it only when confirmed", async () => {
    await submitWith(401, { detail: "group not found or no longer active", suggestion: "kind-kettle-86" });
    expect(await screen.findByText("kind-kettle-86")).toBeInTheDocument();
    expect(screen.getByText(/did you mean/i)).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(routerReplaceMock).not.toHaveBeenCalled();

    fetchMock.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: async () => ({ token: "t", uid: "anon-k", expires_at: Date.now() / 1000 + 3600 }),
    } as Response);
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /yes, join/i }));
    });
    const lastBody = JSON.parse((fetchMock.mock.calls.at(-1)?.[1] as RequestInit).body as string);
    // The provider upper-cases (a legacy habit); the backend is case-insensitive.
    expect(lastBody.group_id.toLowerCase()).toBe("kind-kettle-86");
    await waitFor(() => expect(routerReplaceMock).toHaveBeenCalledWith("/lessons"));
  });

  it("shows no suggestion when the server offers none", async () => {
    await submitWith(401, { detail: "group not found or no longer active" });
    expect(await screen.findByText(/code not found, expired, or revoked/i)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /yes, join/i })).toBeNull();
  });

  it("re-enables the Join button after an error (so user can retry)", async () => {
    await submitWith(401, { detail: "unknown" });
    // After error → status returns to 'idle', button no longer disabled
    // for non-empty inputs. Match the AIPLA-localised idle button text
    // ("Tilslut / Join") rather than the inherited anchored /^join$/i.
    expect(
      screen.getByRole("button", { name: /^Join$/ }),
    ).not.toBeDisabled();
  });
});

// --- Environment mix-up (2026-08-04) -------------------------------------
// Group codes live in each environment's own Firestore, so a dev code typed
// into test 401s with the same "code not found" a revoked code gives. A
// teacher lost two hours to that. Two mitigations are pinned here: the join
// LINK carries the environment, and the not-found error names the site the
// student is actually on.

describe("/group page — environment mix-up mitigations", () => {
  beforeEach(() => {
    resetEnvironmentCache();
    window.history.replaceState({}, "", "/group");
  });

  it("prefills the code from a join link's ?code=", async () => {
    window.history.replaceState({}, "", "/group?code=Striped-Mouse-49");
    const Page = await importPage();
    render(wrap(<Page />));

    await waitFor(() =>
      // Normalised to lowercase — codes are minted lowercase and the input
      // is CSS-lowercased, so a copied link with odd casing still matches.
      expect(screen.getByLabelText(/group code/i)).toHaveValue(
        "striped-mouse-49",
      ),
    );
  });

  it("leaves the field empty when there is no ?code=", async () => {
    const Page = await importPage();
    render(wrap(<Page />));

    expect(screen.getByLabelText(/group code/i)).toHaveValue("");
  });

  it("names the current site when a code is not found", async () => {
    fetchMock.mockImplementation((url: string) => {
      if (String(url).includes("/api/environment")) {
        return Promise.resolve({
          ok: true,
          json: async () => ({
            env: "test",
            projectId: "aipla-test-2026",
            version: "v0.1.5",
          }),
        } as Response);
      }
      return Promise.resolve({
        ok: false,
        status: 401,
        json: async () => ({ detail: "group not found" }),
      } as Response);
    });

    const Page = await importPage();
    render(wrap(<Page />));
    fireEvent.change(screen.getByLabelText(/group code/i), {
      target: { value: "striped-mouse-49" },
    });
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /join/i }));
    });

    expect(
      await screen.findByText(/codes only work on the site they were created on/i),
    ).toBeInTheDocument();
    // The site name is emphasised (<strong>), so match the hint as a whole.
    expect(screen.getByText((_, el) => el?.tagName === "P" && /you are on TEST/i.test(el.textContent ?? ""))).toBeInTheDocument();
  });

  it("omits the site hint when the backend cannot say where we are", async () => {
    fetchMock.mockImplementation((url: string) => {
      if (String(url).includes("/api/environment")) {
        return Promise.reject(new Error("offline"));
      }
      return Promise.resolve({
        ok: false,
        status: 401,
        json: async () => ({ detail: "group not found" }),
      } as Response);
    });

    const Page = await importPage();
    render(wrap(<Page />));
    fireEvent.change(screen.getByLabelText(/group code/i), {
      target: { value: "striped-mouse-49" },
    });
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /join/i }));
    });

    // The typed error still shows; the unverifiable half stays quiet.
    expect(
      await screen.findByText(/code not found, expired, or revoked/i),
    ).toBeInTheDocument();
    expect(
      screen.queryByText(/codes only work on the site/i),
    ).not.toBeInTheDocument();
  });
});

// 1.1.133 — "Try as student": the builder opens /group?code=preview-…&next=/chat/…
describe("/group page — Try as student (preview codes)", () => {
  const okJoin = {
    ok: true,
    status: 200,
    json: async () => ({ token: "t", uid: "anon-p", expires_at: Date.now() / 1000 + 3600 }),
  } as Response;

  function setUrl(search: string) {
    window.history.replaceState({}, "", `/group${search}`);
  }

  it("auto-joins a preview- code and lands in the activity", async () => {
    setUrl("?code=preview-bright-fox-42&next=%2Fchat%2Fconcept-dialogue%3Factivity_id%3Dact-1");
    fetchMock.mockResolvedValueOnce(okJoin);
    const Page = await importPage();
    render(wrap(<Page />));
    await waitFor(() => {
      expect(routerReplaceMock).toHaveBeenCalledWith("/chat/concept-dialogue?activity_id=act-1");
    });
    const body = JSON.parse(fetchMock.mock.calls[0][1].body as string);
    expect(body.group_id.toLowerCase()).toBe("preview-bright-fox-42");
  });

  it("ignores an unsafe next and falls back to /lessons", async () => {
    setUrl("?code=preview-bright-fox-42&next=https%3A%2F%2Fevil.example%2Fchat%2Fx");
    fetchMock.mockResolvedValueOnce(okJoin);
    const Page = await importPage();
    render(wrap(<Page />));
    await waitFor(() => expect(routerReplaceMock).toHaveBeenCalledWith("/lessons"));
  });

  it("never auto-joins a real class code — the student still presses Join", async () => {
    setUrl("?code=bright-fox-42&next=%2Fchat%2Fx");
    const Page = await importPage();
    render(wrap(<Page />));
    expect(screen.getByLabelText(/group code/i)).toHaveValue("bright-fox-42");
    await new Promise((r) => setTimeout(r, 20));
    expect(fetchMock).not.toHaveBeenCalled();
    expect(routerReplaceMock).not.toHaveBeenCalled();
  });

  it("waits for its own join when sessionStorage holds an earlier preview session (1.1.167 M1)", async () => {
    window.sessionStorage.setItem(
      "aitana:anon_group_session",
      JSON.stringify({
        token: "old-token",
        uid: "anon-previewivorylynx79",
        group_code: "preview-ivory-lynx-79",
        expires_at: Date.now() / 1000 + 3600,
      }),
    );
    window.sessionStorage.setItem("aitana:scratch", "from-opener");
    setUrl("?code=preview-cheery-tiger-84&next=%2Fchat%2Fconcept-dialogue%3Factivity_id%3Dact-1");

    let releaseJoin!: (resp: Response) => void;
    fetchMock.mockImplementationOnce(
      () =>
        new Promise<Response>((resolve) => {
          releaseJoin = resolve;
        }),
    );

    const Page = await importPage();
    render(wrap(<Page />));

    // Must not redirect while the new preview's join is still in flight, and
    // copied opener storage must be cleared.
    await new Promise((r) => setTimeout(r, 20));
    expect(routerReplaceMock).not.toHaveBeenCalled();
    expect(window.sessionStorage.getItem("aitana:scratch")).toBeNull();

    // Release the join for preview-cheery-tiger-84; now it redirects and stores P2.
    await act(async () => {
      releaseJoin({
        ok: true,
        status: 200,
        json: async () => ({
          token: "new-token",
          uid: "anon-previewcheerytiger84",
          expires_at: Date.now() / 1000 + 3600,
        }),
      } as Response);
    });

    await waitFor(() => {
      expect(routerReplaceMock).toHaveBeenCalledWith("/chat/concept-dialogue?activity_id=act-1");
    });
    const stored = JSON.parse(window.sessionStorage.getItem("aitana:anon_group_session") ?? "{}");
    expect(String(stored.group_code ?? "").toLowerCase()).toBe("preview-cheery-tiger-84");
    expect(stored.token).toBe("new-token");
  });
});
