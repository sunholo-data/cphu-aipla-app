"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { BarChart3, BookOpenCheck, Coins, MessageSquarePlus, MessagesSquare } from "lucide-react";

import { cn } from "@/lib/utils";
import { useIsResearcher } from "@/hooks/useIsResearcher";
import { useEnvironment } from "@/hooks/useEnvironment";
import { feedbackEnabled } from "@/lib/uiFeedback";
import { useT } from "@/i18n";

/**
 * Sub-navigation for the Insights area (1.1.26 P5). The "Ask the data" tab
 * (the standalone /teacher/analytics chat) was retired in favour of the
 * floating teacher co-pilots — per-class analytics lives on each class page,
 * cross-class on the manage-class hub co-pilot (/teacher/classes). Per-group
 * Reports stay a leaf reached from a group row.
 *
 * A researcher adds Conversations, Cost and (in previews) Feedback.
 *
 * UI sweep 2026-11-11: "All classes" (was "Overview", at `/teacher/insights`)
 * moved to `/teacher/insights/classes` and gained the spend column and the four
 * totals that used to sit in the class list's "insights & spend" panel — one
 * home for the cross-class table instead of two. `/teacher/insights` itself now
 * redirects to Lessons (old Overview links carrying `?since=`/`?scope=` go to
 * All classes), which is also where the main nav lands.
 */
// Lessons (1.1.139 M2) is FIRST: a teacher's first question after a lesson is
// "what did the class get?", and that page answers it before any single group.
const TABS = [
  { href: "/teacher/insights/lessons", key: "lessons", icon: BookOpenCheck },
  { href: "/teacher/insights/classes", key: "allClasses", icon: BarChart3 },
] as const;

// Conversations (1.1.109) joined Insights in 1.1.125 M2: "what did students say
// to the tutor" is an insight, and its only reason to be a top-level
// destination was that the researcher tree was where researcher things went.
const RESEARCHER_TABS = [
  { href: "/teacher/insights/conversations", key: "conversations", icon: MessagesSquare },
  { href: "/teacher/insights/cost", key: "cost", icon: Coins },
] as const;

const FEEDBACK_TAB = { href: "/teacher/insights/feedback", key: "feedback", icon: MessageSquarePlus } as const;

export function InsightsTabs() {
  const t = useT("InsightsTabs");
  const pathname = usePathname() ?? "";
  const isResearcher = useIsResearcher();
  const preview = feedbackEnabled(useEnvironment());
  const tabs = isResearcher
    ? [...TABS, ...RESEARCHER_TABS, ...(preview ? [FEEDBACK_TAB] : [])]
    : TABS;

  // A single destination needs no tab bar — nothing to switch between.
  if (tabs.length <= 1) return null;

  return (
    <nav aria-label={t("navLabel")} className="flex flex-wrap items-center gap-1 border-b border-border">
      {tabs.map((tab) => {
        const active = pathname === tab.href || pathname.startsWith(`${tab.href}/`);
        const Icon = tab.icon;
        return (
          <Link
            key={tab.href}
            href={tab.href}
            aria-current={active ? "page" : undefined}
            className={cn(
              "-mb-px flex items-center gap-1.5 border-b-2 px-3 py-2 text-sm font-medium",
              active
                ? "border-primary text-foreground"
                : "border-transparent text-muted-foreground hover:text-foreground",
            )}
          >
            <Icon className="h-4 w-4" aria-hidden="true" />
            {t(tab.key)}
          </Link>
        );
      })}
    </nav>
  );
}
