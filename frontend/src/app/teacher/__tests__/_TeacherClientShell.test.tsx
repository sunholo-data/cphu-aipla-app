import { render as rtlRender, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useEffect, type ReactElement } from "react";
import { useCopilotEntry } from "@/components/teacher/copilot";
import { LocaleProvider } from "@/i18n";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// Mutable so a test can open the new-activity wizard's focused layout.
const navState = vi.hoisted(() => ({ pathname: "/teacher/classes" }));
vi.mock("next/navigation", () => ({ usePathname: () => navState.pathname }));
// Mutable so a test can change the signed-in account. `vi.hoisted` because
// `vi.mock` factories are hoisted above ordinary module scope.
const authState = vi.hoisted(() => ({
  user: {} as { displayName?: string | null; email?: string | null; photoURL?: string | null },
}));
vi.mock("@/hooks/useTeacherAuth", () => ({
  useTeacherAuth: () => ({ user: authState.user, loading: false }),
}));
// `getIsProgrammeAdmin` is reached through TeacherNav's useIsProgrammeAdmin
// (1.1.76). Resolves false: this suite is about the shell, not the claim.
vi.mock("@/lib/firebase", () => ({
  signOut: vi.fn(),
  getIsProgrammeAdmin: () => Promise.resolve(false),
  subscribeToAuthState: () => () => {},
}));
vi.mock("@/hooks/useMyFeature", () => ({ useMyFeature: () => "off" }));
vi.mock("@/lib/localMode", () => ({ isLocalMode: () => false }));
// The help co-pilot flag. Off by default here: the Help menu must still render.
const flags = vi.hoisted(() => ({ aiplaHelp: false, simWorkshop: false }));
vi.mock("@/hooks/useTeacherFeature", () => ({
  useTeacherFeature: (name: string) => flags[name as keyof typeof flags] ?? false,
}));
// The shell suite covers the Help entry, with the chat renderer isolated.
vi.mock("@/components/teacher/copilot/TeacherCopilot", () => ({ TeacherCopilot: () => null }));
vi.mock("@/components/teacher/copilot/FloatingCopilot", () => ({ FloatingCopilot: () => null }));
vi.mock("@/components/site/SiteFooter", () => ({ SiteFooter: () => <footer>footer</footer> }));

import { TeacherClientShell } from "@/app/teacher/_TeacherClientShell";
import * as researcherHook from "@/hooks/useIsResearcher";

// 1.1.108 M2 — these tests assert the English copy; a teacher's default
// language is Danish, so render inside an English locale.
function render(ui: ReactElement, options?: Parameters<typeof rtlRender>[1]) {
  const wrap = (node: ReactElement) => <LocaleProvider locale="en">{node}</LocaleProvider>;
  const r = rtlRender(wrap(ui), options);
  return { ...r, rerender: (next: ReactElement) => r.rerender(wrap(next)) };
}

beforeEach(() => {
  // Default: a plain teacher. Individual tests override for the researcher case.
  vi.spyOn(researcherHook, "useIsResearcher").mockReturnValue(false);
  flags.aiplaHelp = false;
  flags.simWorkshop = false;
  navState.pathname = "/teacher/classes";
  authState.user = { displayName: "Ms Hansen", email: "hansen@ku.dk", photoURL: null };
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllEnvs();
});

function PageCopilot({ open }: { open: () => void }) {
  const register = useCopilotEntry()?.register;
  useEffect(() => register?.({ title: "Class assistant", open }), [register, open]);
  return null;
}

describe("TeacherClientShell", () => {
  it.each(["0", "1"])("opens the page helper with compact shell flag %s", async (flag) => {
    vi.stubEnv("NEXT_PUBLIC_TEACHER_COMPACT_SHELL", flag);
    const open = vi.fn();
    const user = userEvent.setup();
    const { rerender } = render(<TeacherClientShell><PageCopilot open={open} /></TeacherClientShell>);

    if (flag === "1") {
      await user.click(screen.getByRole("button", { name: "AI Helper" }));
      expect(open).toHaveBeenCalledExactlyOnceWith();
      await user.click(screen.getByRole("button", { name: "Help" }));
      expect(screen.queryByRole("menuitem", { name: /Class assistant/ })).toBeNull();
      await user.keyboard("{Escape}");
      rerender(<TeacherClientShell><p>Another page</p></TeacherClientShell>);
      expect(screen.queryByRole("button", { name: "AI Helper" })).toBeNull();
    } else {
      expect(screen.queryByRole("button", { name: "AI Helper" })).toBeNull();
      await user.click(screen.getByRole("button", { name: "Help" }));
      await user.click(screen.getByRole("menuitem", { name: /Class assistant/ }));
      expect(open).toHaveBeenCalledExactlyOnceWith();
    }
  });

  it("renders the nav, page content, and footer for an authed teacher", async () => {
    render(
      <TeacherClientShell>
        <p>page content</p>
      </TeacherClientShell>,
    );

    // children + footer still render after the nav-shell refactor
    expect(screen.getByText("page content")).toBeInTheDocument();
    expect(screen.getByText("footer")).toBeInTheDocument();

    // primary nav destinations are present (rail + bottom bar)
    expect(screen.getAllByRole("link", { name: /Classes/ }).length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByRole("link", { name: /Insights/ }).length).toBeGreaterThanOrEqual(1);

    // account control preserved — behind the account menu since 1.1.125 M0
    await userEvent.click(screen.getByRole("button", { name: /account menu/i }));
    expect(screen.getByRole("menuitem", { name: /Sign out/ })).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: /Settings/ })).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: /Tutors/ })).toBeInTheDocument();
  });

  it("keeps daily destinations upfront in the compact shell and restores focus after Setup closes", async () => {
    vi.stubEnv("NEXT_PUBLIC_TEACHER_COMPACT_SHELL", "1");
    vi.spyOn(researcherHook, "useIsResearcher").mockReturnValue(true);
    navState.pathname = "/teacher/materials";
    const user = userEvent.setup();
    render(<TeacherClientShell><p>page content</p></TeacherClientShell>);

    expect(screen.getByRole("link", { name: "Classes" })).toBeVisible();
    expect(screen.getByRole("link", { name: "Activities" })).toBeVisible();
    expect(screen.getByRole("link", { name: "Insights" })).toBeVisible();
    expect(screen.queryByRole("link", { name: "Materials" })).toBeNull();

    const setup = screen.getByRole("button", { name: "Setup" });
    await user.click(setup);
    expect(screen.getByRole("dialog", { name: "Setup" })).toBeVisible();
    expect(screen.getByRole("link", { name: "Materials" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Tutors" })).toHaveAttribute("href", "/teacher/research/frameworks");
    expect(screen.getByRole("link", { name: "Settings" })).toHaveAttribute("href", "/teacher/settings");
    expect(screen.getByRole("link", { name: "Programme" })).toHaveAttribute("href", "/teacher/programme");
    expect(screen.queryByRole("link", { name: "Sim workshop" })).toBeNull();

    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(setup).toHaveFocus();

    await user.click(screen.getByRole("button", { name: /account menu/i }));
    expect(screen.getByRole("menuitem", { name: "Sign out" })).toBeVisible();
    expect(screen.queryByRole("menuitem", { name: "Settings" })).toBeNull();
  });

  it("explains Setup links and shows how to request a locked workshop", async () => {
    vi.stubEnv("NEXT_PUBLIC_TEACHER_COMPACT_SHELL", "1");
    flags.simWorkshop = true;
    render(<TeacherClientShell><p>page content</p></TeacherClientShell>);
    await userEvent.click(screen.getByRole("button", { name: "Setup" }));

    expect(screen.getByRole("link", { name: "Materials" })).toHaveAccessibleDescription(
      "Manage documents for your activities.",
    );
    const workshop = screen.getByRole("link", { name: "Sim workshop" });
    expect(workshop).toHaveAttribute("href", "/teacher/sims");
    expect(workshop).toHaveAccessibleDescription(/open it to see how to ask/);
    expect(screen.getByText(/open it to see how to ask/)).toBeVisible();
    expect(screen.queryByRole("link", { name: "Programme" })).toBeNull();
  });

  // 2026-11-12 — the new-activity wizard is a focused flow with its own sticky
  // footer: no section nav (whose phone bar would sit on top of that footer),
  // but the header, its Help menu and the site footer stay.
  it("drops the section nav on the new-activity wizard, keeping the header and Help", () => {
    navState.pathname = "/teacher/activities/new";
    render(
      <TeacherClientShell>
        <p>wizard</p>
      </TeacherClientShell>,
    );
    expect(screen.getByText("wizard")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Insights/ })).toBeNull();
    expect(screen.getByRole("button", { name: /help/i })).toBeInTheDocument();
    expect(screen.getByText("footer")).toBeInTheDocument();
  });

  // UI sweep 2026-11-11 — Guides left the nav; the header Help menu carries
  // them on every page, including when the help co-pilot flag is off.
  it("reaches the guides from the header Help menu with the help flag off", async () => {
    render(
      <TeacherClientShell>
        <p>page content</p>
      </TeacherClientShell>,
    );
    expect(screen.queryByRole("link", { name: /^Guides$/ })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Help/ }));
    expect(screen.getByRole("menuitem", { name: /Guides/ })).toHaveAttribute("href", "/guides");
    expect(screen.queryByRole("menuitem", { name: /Ask AIPLA Help/ })).not.toBeInTheDocument();
  });

  it("offers the help co-pilot in the same menu when the flag is on", async () => {
    flags.aiplaHelp = true;
    render(
      <TeacherClientShell>
        <p>page content</p>
      </TeacherClientShell>,
    );
    await userEvent.click(screen.getByRole("button", { name: /Help/ }));
    expect(screen.getByRole("menuitem", { name: /Guides/ })).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: /Ask AIPLA Help/ })).toBeInTheDocument();
  });

  it("puts a skip link to the main content first", () => {
    render(
      <TeacherClientShell>
        <p>page content</p>
      </TeacherClientShell>,
    );
    const skip = screen.getByRole("link", { name: "Skip to main content" });
    expect(skip).toHaveAttribute("href", "#teacher-main");
    expect(document.querySelectorAll("a, button")[0]).toBe(skip);
    expect(screen.getByRole("main")).toHaveAttribute("id", "teacher-main");
  });

  it("shows no researcher role for a plain teacher", async () => {
    render(
      <TeacherClientShell>
        <p>page content</p>
      </TeacherClientShell>,
    );

    expect(screen.queryByTestId("account-role-marker")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /account menu/i }));
    expect(screen.queryByText(/Role:/)).not.toBeInTheDocument();
  });

  // The header "Forsker" pill became a role line in the account menu, with a
  // marker on its trigger so the role stays visible on every page.
  it("shows the researcher role in the account menu, not as a header pill", async () => {
    vi.spyOn(researcherHook, "useIsResearcher").mockReturnValue(true);

    render(
      <TeacherClientShell>
        <p>page content</p>
      </TeacherClientShell>,
    );

    expect(screen.queryByRole("status", { name: /Researcher role active/ })).not.toBeInTheDocument();
    expect(screen.getByTestId("account-role-marker")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /account menu/i }));
    expect(screen.getByTestId("account-role")).toHaveTextContent("Role: researcher");
  });

  // Two accounts for one person share a display name and its initials, so an
  // initials-only chip cannot tell them apart. On 2026-08-18 a prod
  // investigation ran for an hour in the wrong account for exactly that reason.
  describe("the signed-in account is identifiable", () => {
    it("shows the email, not just the initials", () => {
      render(
        <TeacherClientShell>
          <p>page content</p>
        </TeacherClientShell>,
      );

      expect(screen.getByText("hansen@ku.dk")).toBeInTheDocument();
      expect(screen.getByText("Signed in as hansen@ku.dk")).toBeInTheDocument();
    });

    it("renders the Google account photo when the identity carries one", () => {
      authState.user = {
        displayName: "Ms Hansen",
        email: "hansen@ku.dk",
        photoURL: "https://lh3.googleusercontent.com/a/abc123",
      };

      render(
        <TeacherClientShell>
          <p>page content</p>
        </TeacherClientShell>,
      );

      const img = document.querySelector('img[src="https://lh3.googleusercontent.com/a/abc123"]');
      expect(img).not.toBeNull();
      // Decorative: the email beside it is the accessible identity.
      expect(img?.getAttribute("alt")).toBe("");
      expect(screen.queryByText("MH")).not.toBeInTheDocument();
    });

    it("falls back to initials when there is no photo", () => {
      render(
        <TeacherClientShell>
          <p>page content</p>
        </TeacherClientShell>,
      );

      expect(screen.getByText("MH")).toBeInTheDocument();
    });

    it("falls back to the display name when the identity has no email", () => {
      authState.user = { displayName: "Ms Hansen", email: null, photoURL: null };

      render(
        <TeacherClientShell>
          <p>page content</p>
        </TeacherClientShell>,
      );

      expect(screen.getByText("Signed in as Ms Hansen")).toBeInTheDocument();
    });
  });
});
