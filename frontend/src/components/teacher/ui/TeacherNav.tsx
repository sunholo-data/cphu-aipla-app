"use client";

import { type ComponentType, useEffect, useState } from "react";
import Link from "next/link";
import * as Dialog from "@radix-ui/react-dialog";
import { usePathname } from "next/navigation";
import {
  BarChart3,
  ClipboardList,
  FlaskConical,
  Library,
  Lock,
  PanelLeftClose,
  PanelLeftOpen,
  ShieldCheck,
  SlidersHorizontal,
  Users,
  X,
} from "lucide-react";

import { cn } from "@/lib/utils";
import { useCopilotBottomInset } from "@/components/teacher/copilot/CopilotEntryContext";
import { useIsProgrammeAdmin } from "@/hooks/useIsProgrammeAdmin";
import { useIsResearcher } from "@/hooks/useIsResearcher";
import { useMyFeature } from "@/hooks/useMyFeature";
import { useTeacherFeature } from "@/hooks/useTeacherFeature";
import { useT, type MessageKey } from "@/i18n";

const COLLAPSE_KEY = "teacher-nav-collapsed";

interface Destination {
  href: string;
  /** Message key in the TeacherNav namespace (1.1.108). */
  label: MessageKey<"TeacherNav">;
  icon: ComponentType<{ className?: string; "aria-hidden"?: boolean | "true" | "false" }>;
  /** Path prefixes that mark this destination active. */
  match: string[];
  /** Shown greyed with a lock: a per-teacher feature this teacher does not have
   *  yet. Still a link — its page says how to ask for it. */
  locked?: boolean;
  setupHint?: MessageKey<"TeacherNav">;
}

/**
 * The core teacher destinations. Insights is the home for the analytics
 * surfaces (Lessons / All classes / Reports), so it stays active across
 * `/insights` and `/reports`. It LANDS on Lessons (UI sweep 2026-11-11): a
 * teacher's first question after a lesson is "what did the class get?", and
 * the tabs already put Lessons first — the nav used to open the second tab. (The standalone `/teacher/analytics` chat was retired in favour
 * of the floating co-pilots, so it's no longer a match prefix.)
 *
 * Materials sits next to Activities (1.1.61): the document corpus is the raw
 * material an activity is assembled from, and until it had its own destination
 * the only way to reach it was to open an activity builder.
 */
const DESTINATIONS: Destination[] = [
  { href: "/teacher/classes", label: "classes", icon: Users, match: ["/teacher/classes"] },
  {
    href: "/teacher/activities",
    label: "activities",
    icon: ClipboardList,
    match: ["/teacher/activities"],
  },
  {
    href: "/teacher/materials",
    label: "materials",
    setupHint: "materialsHint",
    icon: Library,
    match: ["/teacher/materials"],
  },
  {
    href: "/teacher/insights/lessons",
    label: "insights",
    icon: BarChart3,
    match: ["/teacher/insights", "/teacher/reports"],
  },
  // Settings left the nav in 1.1.125 M0 — it is a defaults card and a signpost,
  // reached from the account menu. Approaches went with it (now "Tutors").
  // Guides left in the UI sweep (2026-11-11): reference material, not a place a
  // teacher goes every session. They are the first item of the header's Help
  // menu, which renders on every teacher page whatever the flags say.
];

/**
 * Delegated-administration destination (PROGADMIN-1 — 1.1.76): the access
 * register and the request queue. Shown to a researcher (read-only) OR a
 * programme admin (read + write) — the union, because the two claims share one
 * surface at different privilege levels.
 *
 * NOT nested under /teacher/research: a programme admin is not necessarily a
 * researcher, and filing an admin surface under "research" would make the
 * naming lie about who it is for.
 */
const PROGRAMME_DESTINATION: Destination = {
  href: "/teacher/programme",
  label: "programme",
  setupHint: "programmeHint",
  icon: ShieldCheck,
  match: ["/teacher/programme"],
};

/** The Sim workshop (in-app-sim-authoring): behind NEXT_PUBLIC_SIM_WORKSHOP, '1' on dev only. */
const SIMS_DESTINATION: Destination = {
  href: "/teacher/sims",
  label: "sims",
  setupHint: "simsHint",
  icon: FlaskConical,
  match: ["/teacher/sims"],
};

function isActive(pathname: string, match: string[]): boolean {
  return match.some((m) => pathname === m || pathname.startsWith(`${m}/`));
}

/**
 * Primary teacher navigation — by breakpoint (decision 2026-06-09):
 * a left rail at `≥ md` (laptop) and a bottom bar at `< md` (tablet/phone).
 * Both render the same destinations from one source; only one is visible per
 * viewport. Position:fixed on the bottom bar means its DOM location is
 * irrelevant, so the shell renders this once beside the main content.
 */
export function TeacherNav({ compact = false }: { compact?: boolean }) {
  const pathname = usePathname() ?? "";
  const t = useT("TeacherNav");
  const tAccount = useT("AccountMenu");
  // A researcher is a teacher with two extra switches (the All-scope toggles
  // on Classes and Activities) and Insights tabs — plus ONE extra destination,
  // Programme. The parallel /teacher/research/* tree that used to add three
  // went in 1.1.125: Research → Activities is the library's scope toggle,
  // Conversations is an Insights tab, Approaches is in the account menu.
  const isResearcher = useIsResearcher();
  const isProgrammeAdmin = useIsProgrammeAdmin();
  const simsEnabled = useTeacherFeature("simWorkshop", process.env.NEXT_PUBLIC_SIM_WORKSHOP);
  // Released to everyone in the menu; per-teacher access decides greyed or not.
  const simsAccess = useMyFeature("simWorkshop");
  // The phone bottom bar lifts the page's co-pilot pill above it (it measures
  // 0 from `md` up, where the bar is hidden).
  const bottomBarRef = useCopilotBottomInset<HTMLElement>();
  const destinations: Destination[] = [
    ...DESTINATIONS.slice(0, 3),
    ...(simsEnabled ? [{ ...SIMS_DESTINATION, locked: simsAccess === "off" }] : []),
    ...DESTINATIONS.slice(3),
    ...(isResearcher || isProgrammeAdmin ? [PROGRAMME_DESTINATION] : []),
  ];
  const dailyDestinations = destinations.filter(({ label }) =>
    label === "classes" || label === "activities" || label === "insights",
  );
  const setupDestinations = [
    ...destinations
      .filter((destination) => !dailyDestinations.includes(destination))
      .map(({ href, match, locked, label, setupHint }) => ({
        href, match, locked, text: t(label),
        hint: locked ? t("lockedHint") : setupHint && t(setupHint),
      })),
    {
      href: "/teacher/research/frameworks",
      match: ["/teacher/research/frameworks"],
      text: tAccount("tutors"),
      hint: t("tutorsHint"),
      locked: undefined,
    },
    {
      href: "/teacher/settings",
      match: ["/teacher/settings"],
      text: tAccount("settings"),
      hint: t("settingsHint"),
      locked: undefined,
    },
  ];
  // Collapse the desktop rail to an icon strip to give app-like surfaces (the
  // activity builder) more room. Persisted so it stays across navigation +
  // refresh. Default expanded (server render); synced from storage on mount.
  const [collapsed, setCollapsed] = useState(false);
  useEffect(() => {
    try {
      setCollapsed(localStorage.getItem(COLLAPSE_KEY) === "1");
    } catch {
      /* storage unavailable — stay expanded */
    }
  }, []);
  const toggleCollapsed = () =>
    setCollapsed((c) => {
      const next = !c;
      try {
        localStorage.setItem(COLLAPSE_KEY, next ? "1" : "0");
      } catch {
        /* ignore */
      }
      return next;
    });

  return (
    <>
      {/* Desktop: left rail */}
      {!compact ? (
        <nav
          aria-label={t("sections")}
          className={cn(
            "hidden shrink-0 md:flex md:flex-col md:gap-1 md:border-r md:border-border md:py-4",
            collapsed ? "md:w-14 md:items-center md:pr-2" : "md:w-52 md:pr-3",
          )}
        >
          <button
            type="button"
            onClick={toggleCollapsed}
            aria-label={collapsed ? t("expand") : t("collapse")}
            aria-expanded={!collapsed}
            title={collapsed ? t("expand") : t("collapse")}
            className={cn(
              "mb-1 flex items-center rounded py-2 text-muted-foreground hover:bg-accent hover:text-foreground",
              collapsed ? "justify-center px-0" : "gap-2 px-3",
            )}
          >
            {collapsed ? (
              <PanelLeftOpen className="h-4 w-4" aria-hidden="true" />
            ) : (
              <PanelLeftClose className="h-4 w-4" aria-hidden="true" />
            )}
            {!collapsed ? <span className="text-xs font-medium">{t("collapseShort")}</span> : null}
          </button>
          {destinations.map((d) => {
            const active = isActive(pathname, d.match);
            const Icon = d.icon;
            return (
              <Link
                key={d.href}
                href={d.href}
                aria-current={active ? "page" : undefined}
                title={d.locked ? t("lockedHint") : collapsed ? t(d.label) : undefined}
                data-locked={d.locked ? "true" : undefined}
                className={cn(
                  "flex items-center rounded text-sm font-medium",
                  collapsed ? "justify-center px-0 py-2" : "gap-2 px-3 py-2",
                  active
                    ? "bg-accent text-foreground"
                    : "text-muted-foreground hover:bg-accent hover:text-foreground",
                  d.locked && "opacity-50",
                )}
              >
                <Icon className="h-4 w-4" aria-hidden="true" />
                {collapsed ? <span className="sr-only">{t(d.label)}</span> : t(d.label)}
                {!collapsed && d.locked ? <Lock className="ml-auto h-3 w-3" aria-hidden="true" /> : null}
                {/* `title` never reaches touch users or many screen readers. */}
                {d.locked ? <span className="sr-only">{` — ${t("lockedHint")}`}</span> : null}
              </Link>
            );
          })}
        </nav>
      ) : null}

      {/* Compact top navigation or the default mobile bottom bar. */}
      <nav
        ref={compact ? undefined : bottomBarRef}
        aria-label={t("sections")}
        className={cn(
          "flex items-stretch bg-background",
          compact
            ? "border-b border-border sm:gap-2"
            : "fixed inset-x-0 bottom-0 z-20 border-t border-border pb-[env(safe-area-inset-bottom)] md:hidden",
        )}
      >
        {(compact ? dailyDestinations : destinations).map((d) => {
          const active = isActive(pathname, d.match);
          const Icon = d.icon;
          return (
            <Link
              key={d.href}
              href={d.href}
              aria-current={active ? "page" : undefined}
              title={d.locked ? t("lockedHint") : undefined}
              data-locked={d.locked ? "true" : undefined}
              className={cn(
                // basis-0 + min-w-0: up to six destinations share a 390px
                // phone equally; a long label truncates instead of pushing
                // the last one off the edge ("Vejledninger" was cut off
                // before it moved into the Help menu).
                "flex min-w-0 flex-1 basis-0 flex-col items-center gap-0.5 px-0.5 py-2 text-[11px] font-medium",
                compact && "border-b-2 border-transparent sm:flex-none sm:flex-row sm:gap-2 sm:px-4",
                active ? "text-primary" : "text-muted-foreground hover:text-foreground",
                compact && active && "border-primary",
                d.locked && "opacity-50",
              )}
            >
              <Icon className="h-5 w-5" aria-hidden="true" />
              <span className="max-w-full truncate">{t(d.label)}</span>
              {d.locked ? <span className="sr-only">{` — ${t("lockedHint")}`}</span> : null}
            </Link>
          );
        })}
        {compact ? (
          <Dialog.Root key={pathname}>
            <Dialog.Trigger
              className={cn(
                "flex min-w-0 flex-1 basis-0 flex-col items-center gap-0.5 border-b-2 border-transparent px-0.5 py-2 text-[11px] font-medium text-muted-foreground hover:text-foreground sm:ml-auto sm:flex-none sm:flex-row sm:gap-2 sm:px-4",
                setupDestinations.some(({ match }) => isActive(pathname, match)) && "border-primary text-primary",
              )}
            >
              <SlidersHorizontal className="h-5 w-5" aria-hidden="true" />
              <span className="max-w-full truncate">{t("setup")}</span>
            </Dialog.Trigger>
            <Dialog.Portal>
              <Dialog.Overlay className="fixed inset-0 z-40 bg-black/40" />
              <Dialog.Content className="fixed inset-y-0 right-0 z-50 w-full max-w-sm overflow-y-auto border-l border-border bg-background p-5 shadow-xl">
                <div className="flex items-center justify-between gap-4">
                  <Dialog.Title className="text-lg font-semibold">{t("setup")}</Dialog.Title>
                  <Dialog.Close asChild>
                    <button
                      type="button"
                      aria-label={t("closeSetup")}
                      className="rounded-md p-2 text-muted-foreground hover:bg-accent hover:text-foreground"
                    >
                      <X className="h-5 w-5" aria-hidden="true" />
                    </button>
                  </Dialog.Close>
                </div>
                <Dialog.Description className="sr-only">{t("setupDescription")}</Dialog.Description>
                <ul className="mt-4 space-y-1">
                  {setupDestinations.map(({ href, match, text, locked, hint }) => {
                    const active = isActive(pathname, match);
                    const hintId = `setup-hint-${href.split("/").pop()}`;
                    return (
                      <li key={href}>
                        <Dialog.Close asChild>
                          <Link
                            href={href}
                            aria-label={text}
                            aria-describedby={hint ? hintId : undefined}
                            aria-current={active ? "page" : undefined}
                            className={cn(
                              "flex items-center justify-between gap-2 rounded-md px-3 py-2.5 text-sm font-medium hover:bg-accent",
                              active && "bg-accent",
                            )}
                          >
                            <span>
                              {text}
                              {hint ? (
                                <span id={hintId} className="mt-0.5 block text-sm font-normal text-muted-foreground">
                                  {hint}
                                </span>
                              ) : null}
                            </span>
                            {locked ? (
                              <Lock className="h-4 w-4 shrink-0 text-muted-foreground" aria-hidden="true" />
                            ) : null}
                          </Link>
                        </Dialog.Close>
                      </li>
                    );
                  })}
                </ul>
              </Dialog.Content>
            </Dialog.Portal>
          </Dialog.Root>
        ) : null}
      </nav>
    </>
  );
}
