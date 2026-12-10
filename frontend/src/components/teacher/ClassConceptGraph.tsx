"use client";

// ClassConceptGraph — one picture of a class's concepts across the year
// (CONCEPT-2 M5), from GET /api/classes/{id}/concept-rollup.
//
// The rule this surface exists to honour: a class's standing on a concept is
// the SPREAD of its groups, never a union. A node where three groups have the
// concept and three have not is the interesting node — it is where a teacher
// intervenes, and (M7) where two groups are worth pairing — so it renders as a
// proportional bar rather than one winning colour.
//
// "Never met it" is kept apart from "has not shown it" all the way to the
// screen. They are different facts about a class: one is a gap in coverage, the
// other a gap in understanding, and they call for opposite responses.

import Link from "next/link";
import { useEffect, useState } from "react";

import { ConceptMapGraph, type ConceptGroupSpread } from "@/components/workspace/ConceptMapGraph";
import { fetchWithTeacherAuth } from "@/lib/apiClient";
import { useT, type MessageKey } from "@/i18n";

type Status = "not_yet" | "partial" | "demonstrated";

interface RollupConcept {
  concept: string;
  key: string;
  byGroup: Record<string, Status>;
  counts: { not_yet: number; partial: number; demonstrated: number };
  activityIds: string[];
  /** CONCEPT-2 M6 — conflicts INSIDE one group's evidence. Groups differing
   *  from each other is the class's shape, not a conflict, and is never here. */
  flags: { groupId: string; kind: "provenance" | "regressed" }[];
}

interface Rollup {
  classId: string;
  groups: string[];
  classGroups: string[];
  concepts: RollupConcept[];
  edges: { from: string; to: string }[];
}

const STATUS_COLORS = {
  demonstrated: "bg-emerald-500",
  partial: "bg-amber-400",
  not_yet: "bg-slate-400",
  notSeen: "bg-slate-200",
};
const LINK_CLASS = "text-primary underline underline-offset-2 hover:text-primary/80";

const OVERRIDE_CHOICES: Status[] = ["demonstrated", "partial", "not_yet"];

export function ClassConceptGraph({
  classId,
  onLoaded,
}: {
  classId: string;
  /** 1.1.139 M2 — reports how many concepts the rollup holds (null on a
   *  failed read), so a host can collapse to nothing rather than show an
   *  empty card. */
  onLoaded?: (conceptCount: number | null) => void;
}) {
  const t = useT("ClassConceptGraph");
  const statusLabel = (s: string) => t(`status_${s}` as MessageKey<"ClassConceptGraph">);
  const [rollup, setRollup] = useState<Rollup | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [selected, setSelected] = useState<string | null>(null);
  const [groupFocus, setGroupFocus] = useState<{ classId: string; group: string } | null>(null);
  const [saving, setSaving] = useState<string | null>(null);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    let alive = true;
    void (async () => {
      try {
        const res = await fetchWithTeacherAuth(`/api/proxy/api/classes/${classId}/concept-rollup`);
        if (!res.ok) throw new Error(String(res.status));
        const body = (await res.json()) as Rollup;
        if (alive) {
          setRollup(body);
          setState("ready");
          onLoaded?.(body.concepts?.length ?? 0);
        }
      } catch {
        // A concept graph that fails to load must never take the class page
        // with it — every other section on this page still works.
        if (alive) {
          setState("error");
          onLoaded?.(null);
        }
      }
    })();
    return () => {
      alive = false;
    };
    // onLoaded is a notification, not an input — re-fetching when a host
    // passes a fresh closure would loop.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [classId, reload]);

  /** Record the teacher's own read. Written as `kind="teacher"` server-side,
   *  which outranks every AI record and is never overwritten by one. */
  async function override(concept: string, groupId: string, status: Status) {
    setSaving(`${groupId}:${status}`);
    try {
      const res = await fetchWithTeacherAuth(`/api/proxy/api/classes/${classId}/concept-override`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ concept, groupId, status }),
      });
      // Re-read rather than patching local state: the server writes to every
      // activity that maps the concept, so what a teacher should see back is
      // the store's answer, not our guess at it.
      if (res.ok) setReload((n) => n + 1);
    } finally {
      setSaving(null);
    }
  }

  if (state === "loading") return <p className="text-sm text-muted-foreground">{t("loading")}</p>;
  if (state === "error" || !rollup) {
    return <p className="text-sm text-muted-foreground">{t("failed")}</p>;
  }
  if (rollup.concepts.length === 0) {
    return (
      <p className="text-sm text-muted-foreground" data-testid="class-concept-empty">
        {t("empty")}
      </p>
    );
  }

  const groups = rollup.classGroups.length ? rollup.classGroups : rollup.groups;
  const focusedGroup = groupFocus?.classId === classId && groups.includes(groupFocus.group)
    ? groupFocus.group
    : "";
  const visibleGroups = focusedGroup ? [focusedGroup] : groups;
  const sharedConcepts = rollup.concepts.filter((c) => c.activityIds.length > 1);
  const spread: Record<string, ConceptGroupSpread> = {};
  for (const c of rollup.concepts) {
    const status = focusedGroup ? c.byGroup[focusedGroup] : undefined;
    spread[c.key] = focusedGroup ? {
      demonstrated: Number(status === "demonstrated"),
      partial: Number(status === "partial"),
      not_yet: Number(status === "not_yet"),
      notSeen: Number(!status),
    } : {
      demonstrated: c.counts.demonstrated,
      partial: c.counts.partial,
      not_yet: c.counts.not_yet,
      // A group the class has but that has no record for THIS concept. Derived
      // here rather than server-side because only the caller holds the class's
      // roster; the rollup deliberately reports what it can see.
      notSeen: Math.max(0, groups.length - Object.keys(c.byGroup).length),
    };
  }

  const chosen = rollup.concepts.find((c) => c.key === selected) ?? null;

  return (
    <div className="flex flex-col gap-3" data-testid="class-concept-graph">
      <p className="text-xs text-muted-foreground">
        {t("intro")}
      </p>

      {groups.length > 0 && (
        <label className="flex flex-wrap items-center gap-2 text-sm">
          {t("groupFilter")}
          <select
            className="rounded-md border border-border bg-background px-2 py-1 text-sm"
            value={focusedGroup}
            onChange={(event) => setGroupFocus({ classId, group: event.target.value })}
          >
            <option value="">{t("allGroups")}</option>
            {groups.map((group) => <option key={group} value={group}>{group}</option>)}
          </select>
        </label>
      )}

      <div className="overflow-x-auto rounded-md border border-border bg-background p-2">
        <ConceptMapGraph
          nodes={rollup.concepts.map((c) => ({ id: c.key, label: c.concept }))}
          edges={rollup.edges}
          nodeSpread={spread}
          onSelect={(id) => setSelected((cur) => (cur === id ? null : id))}
          selectedId={selected}
        />
      </div>

      <ul className="flex flex-wrap gap-3 text-xs text-muted-foreground">
        <Legend className={STATUS_COLORS.demonstrated} label={statusLabel("demonstrated")} />
        <Legend className={STATUS_COLORS.partial} label={statusLabel("partial")} />
        <Legend className={STATUS_COLORS.not_yet} label={statusLabel("not_yet")} />
        <Legend className={STATUS_COLORS.notSeen} label={t("notSeen")} />
      </ul>

      {chosen ? (
        <div className="rounded-md border border-border p-3 text-sm" data-testid="class-concept-detail">
          <h3 className="font-medium">{chosen.concept}</h3>
          <p className="mt-0.5 text-xs text-muted-foreground">
            {t("mappedIn", { n: chosen.activityIds.length })}
          </p>
          <ActivityLinks activityIds={chosen.activityIds} classId={classId} />
          <ul className="mt-2 flex flex-col gap-2">
            {visibleGroups.map((group) => {
              const flags = chosen.flags.filter((f) => f.groupId === group);
              return (
                <li key={group} className="flex flex-wrap items-center justify-between gap-2">
                  <span className="flex flex-wrap items-center gap-2">
                    <GroupReportLink group={group} />
                    <span className="text-xs text-muted-foreground">
                      {chosen.byGroup[group] ? statusLabel(chosen.byGroup[group]) : t("notSeen")}
                    </span>
                    <EvidenceFlags flags={flags} />
                  </span>
                  <span className="flex gap-1">
                    {OVERRIDE_CHOICES.map((choice) => (
                      <button
                        key={choice}
                        type="button"
                        disabled={saving !== null || !rollup.classGroups.includes(group)}
                        aria-label={t("setAria", { concept: chosen.concept, status: statusLabel(choice), group })}
                        onClick={() => void override(chosen.concept, group, choice)}
                        className="rounded border border-border px-1.5 py-0.5 text-[11px] hover:bg-accent disabled:opacity-50"
                      >
                        {statusLabel(choice)}
                      </button>
                    ))}
                  </span>
                </li>
              );
            })}
          </ul>
          <p className="mt-2 text-[11px] text-muted-foreground">
            {t("overrideNote")}
          </p>
        </div>
      ) : null}

      {visibleGroups.length > 0 && (
        <div className="overflow-x-auto rounded-md border border-border">
          <table className="w-full text-left text-xs">
            <caption className="px-3 py-2 text-left text-sm font-medium">{t("progressMatrix")}</caption>
            <thead className="bg-muted/50">
              <tr>
                <th scope="col" className="px-3 py-2">{t("groupColumn")}</th>
                {rollup.concepts.map((concept) => (
                  <th key={concept.key} scope="col" className="px-3 py-2">{concept.concept}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {visibleGroups.map((group) => (
                <tr key={group} className="border-t border-border">
                  <th scope="row" className="px-3 py-2 align-top font-normal">
                    <GroupReportLink group={group} />
                  </th>
                  {rollup.concepts.map((concept) => {
                    const status = concept.byGroup[group];
                    const flags = concept.flags.filter((flag) => flag.groupId === group);
                    return (
                      <td key={concept.key} className="min-w-28 px-3 py-2 align-top">
                        <span className="flex items-baseline gap-1.5">
                          <span className={`size-2 shrink-0 rounded-sm ${STATUS_COLORS[status ?? "notSeen"]}`} aria-hidden="true" />
                          {status ? statusLabel(status) : t("notSeen")}
                        </span>
                        {flags.length > 0 && (
                          <div className="mt-1 flex flex-wrap gap-1">
                            <EvidenceFlags flags={flags} />
                          </div>
                        )}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {sharedConcepts.length > 0 && (
        <section className="rounded-md border border-border p-3 text-sm">
          <h3 className="font-medium">{t("sharedConcepts")}</h3>
          <ul className="mt-2 flex flex-col gap-2">
            {sharedConcepts.map((concept) => (
              <li key={concept.key} className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
                <span>{concept.concept}</span>
                <ActivityLinks activityIds={concept.activityIds} classId={classId} />
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

function GroupReportLink({ group }: { group: string }) {
  const t = useT("ClassConceptGraph");
  return (
    <Link
      href={`/teacher/reports/groups/${encodeURIComponent(group)}`}
      aria-label={t("groupReport", { group })}
      className={`font-mono text-xs ${LINK_CLASS}`}
    >
      {group}
    </Link>
  );
}

function ActivityLinks({ activityIds, classId }: { activityIds: string[]; classId: string }) {
  return (
    <ul className="flex flex-wrap gap-x-3 gap-y-1 text-xs">
      {activityIds.map((id) => (
        <li key={id}>
          <Link
            href={`/teacher/activities/${encodeURIComponent(id)}?classId=${encodeURIComponent(classId)}`}
            className={LINK_CLASS}
          >
            {id}
          </Link>
        </li>
      ))}
    </ul>
  );
}

function EvidenceFlags({ flags }: { flags: RollupConcept["flags"] }) {
  const t = useT("ClassConceptGraph");
  return flags.map(({ kind }) => (
    <span
      key={kind}
      className="rounded border border-amber-300 bg-amber-50 px-1.5 py-0.5 text-[11px] text-amber-900"
    >
      {t(`flag_${kind}`)}
    </span>
  ));
}

function Legend({ className, label }: { className: string; label: string }) {
  return (
    <li className="flex items-center gap-1.5">
      <span className={`inline-block h-2 w-4 rounded-sm ${className}`} aria-hidden="true" />
      {label}
    </li>
  );
}
