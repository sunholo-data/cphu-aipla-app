"use client";

import type { ReactNode } from "react";
import Link from "next/link";
import type { Skill } from "@/types/skill";
import { SkillTab } from "./SkillTab";
import { BRANDING } from "@/lib/branding";
import { isAnonymousGroupAuthMode } from "@/lib/anonymousGroupAuth";
import { GroupCodeBadge } from "@/components/chat/GroupCodeBadge";
import { cn } from "@/lib/utils";

interface SkillsBarProps {
  skills: Skill[];
  activeSkillId: string;
  isLoading: boolean;
  onCreateClick: () => void;
  /** Optional right-aligned controls (e.g. the chat auto-read toggle), placed
   *  in the header bar so they don't claim a row of their own in the page. */
  actions?: ReactNode;
  /** Anonymous group code (e.g. "lazy-flute-39") shown as a copyable badge so
   *  students can share it for others to join. Null/omitted = no badge. */
  groupCode?: string | null;
}

export function SkillsBar({ skills, activeSkillId, isLoading, onCreateClick, actions, groupCode }: SkillsBarProps) {
  // Anonymous-group users (ADR-001) — students working from a teacher-
  // minted group code — don't author skills. Hide the "+ Create" button
  // (no path to actually create) and the "No skills yet" empty-state
  // copy (which both invites action they can't perform AND is wrong
  // when the filter happens to land on zero, e.g. mid-load). UCPH SSO
  // teachers (v1.6+1.7) will see the standard surface — the inherited
  // template behaviour is preserved for non-anon modes.
  const isAnonGroup = isAnonymousGroupAuthMode();

  return (
    <header
      className={cn(
        "flex min-h-12 shrink-0 items-center gap-2 border-b bg-background px-3",
        isAnonGroup && "flex-wrap gap-y-0 py-1 md:flex-nowrap md:py-0",
      )}
      aria-label="Skills navigation"
    >
      <Link href="/" className="flex shrink-0 items-center gap-2" aria-label="Home">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src={BRANDING.logo.headerMark}
          alt={BRANDING.appName}
          className="h-7 w-7"
        />
        <span className="hidden text-xs font-semibold tracking-wide sm:inline">
          {BRANDING.appName}
        </span>
      </Link>

      <nav className="flex min-w-0 flex-1 items-center gap-0 overflow-x-auto" data-testid="skill-tabs">
        {isLoading ? (
          <SkillTabsSkeleton />
        ) : skills.length === 0 ? (
          // In anon-group mode, an empty list is silent (filter mismatch
          // or transient load) — don't show the misleading "create your
          // first one" prompt that the student can't act on. Non-anon
          // modes keep the inherited copy as a CTA for new users.
          isAnonGroup ? null : (
            <span className="text-xs text-muted-foreground">No skills yet — create your first one →</span>
          )
        ) : (
          skills.map((s) => (
            <SkillTab key={s.skillId} skill={s} active={s.skillId === activeSkillId} />
          ))
        )}
      </nav>

      <GroupCodeBadge code={groupCode ?? null} />

      {actions ? (
        <div className={cn(
          "flex items-center gap-2",
          isAnonGroup && "w-full flex-wrap justify-between gap-1 md:w-auto md:justify-end md:gap-2",
        )}>
          {actions}
        </div>
      ) : null}

      {!isAnonGroup && (
        <button
          type="button"
          onClick={onCreateClick}
          title="Create a new skill"
          aria-label="Create a new skill"
          className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md border text-lg leading-none text-muted-foreground hover:bg-muted hover:text-foreground"
        >
          +
        </button>
      )}
    </header>
  );
}

function SkillTabsSkeleton() {
  return (
    <div className="flex items-center gap-2" data-testid="skill-tabs-skeleton">
      {[0, 1, 2].map((i) => (
        <div key={i} className="h-6 w-24 animate-pulse rounded bg-muted" />
      ))}
    </div>
  );
}
