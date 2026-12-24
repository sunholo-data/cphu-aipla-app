"use client";

import { useEffect, useState } from "react";
import { BookOpen, Check, Info, Radio } from "lucide-react";
import { TutorFace } from "@/components/teacher/research/TutorFace";
import { Button } from "@/components/ui/button";
import { LoadError } from "@/components/ui/load-error";
import { useT } from "@/i18n";

import {
  ConflictError,
  type TutorCatalogue,
  type TutorPayload,
  fetchTutorCatalogue,
  setClassTutor,
} from "@/lib/teacherApi";


/**
 * The one tutor choice for a class (1.1.91 M1).
 *
 * A teacher has ONE question — how should this tutor teach? — and used to
 * answer it in three places (persona, teaching style, and a framework would
 * have been a third). A tutor bundles them: picking a card sets the avatar,
 * the voice, the tone and the pedagogy together.
 *
 * Class-level on purpose. The 1.1.32 Q4 decision put identity in class settings
 * and shows it read-only on the activity, because a duplicate per-activity
 * picker was problem 4 of teacher-ux-refinement.md. This is the same place, now
 * carrying more.
 *
 * ⚠️ **Variant authoring is deliberately NOT here** (removed 2026-09-11). A
 * researcher-only "create a variant of a tutor" control used to sit at the
 * bottom of this picker, inside a `<details>`, on a class settings page. A
 * class is where you CHOOSE a tutor; authoring a research instrument is a
 * different job done at a different moment, and burying it under the class a
 * teacher happened to open made it hard to find and easy to trigger by
 * accident. The API (`POST /api/research/tutors/variant`) is untouched; the
 * mechanism needs a home on the Approaches surface, not on a class.
 *
 * Two UX rules this component exists to keep:
 *  1. **No bare acronyms.** The backend sends `frameworkName` already in plain
 *     language ("Question-and-use cycle (ESRU)"). Never re-derive it here.
 *  2. **The teacher can always see what the tutor is actually told.** The
 *     framework summary is one disclosure away, not buried in a design doc —
 *     the same reviewability principle as the public /project/tutors pages.
 */
export function TutorPicker({
  classId,
  className,
  selectedTutorId,
  onChange,
  recordingEnabled = false,
  compact = false,
}: {
  classId: string;
  className?: string;
  selectedTutorId: string | null;
  onChange?: (tutorId: string | null) => void;
  /** Whether the class records its lesson (`Class.recordingEnabled`). A
   *  group-talk approach (Accountable Talk) is only pickable when it does —
   *  AR/JB, 2026-09-21: the moves are made of several students' statements. */
  recordingEnabled?: boolean;
  /** UI sweep 2026-11 (class page › Opsætning): show the chosen tutor and a
   *  "Skift tutor" button; the card grid opens on demand and closes once a
   *  choice is saved. Every tutor, the approach summary and clearing the tutor
   *  stay reachable — only the grid is one click away. */
  compact?: boolean;
}) {
  const t = useT("TutorPicker");
  const [tutors, setTutors] = useState<TutorPayload[]>([]);
  const [frameworks, setFrameworks] = useState<TutorCatalogue["frameworks"]>([]);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [saving, setSaving] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(selectedTutorId);
  const [error, setError] = useState<string | null>(null);
  const [gridOpen, setGridOpen] = useState(!compact);
  const [loadNonce, setLoadNonce] = useState(0);

  useEffect(() => setSelected(selectedTutorId), [selectedTutorId]);

  useEffect(() => {
    let cancelled = false;
    setState("loading");
    fetchTutorCatalogue()
      .then((cat) => {
        if (cancelled) return;
        setTutors(cat.tutors);
        setFrameworks(cat.frameworks);
        setState("ready");
      })
      .catch(() => !cancelled && setState("error"));
    // 1.1.32's "how teaching styles are enforced" disclosure was fetched here.
    // It is gone with the standalone axis (1.1.111) — but the need it served is
    // NOT: a teacher must still be able to see what the tutor is told. That now
    // lives on the approach itself, one disclosure below, where the register is
    // rendered as part of the same text as the moves.
    return () => {
      cancelled = true;
    };
  }, [loadNonce]);

  const choose = async (tutorId: string | null) => {
    const next = tutorId === null || tutorId === selected ? null : tutorId;
    setSaving(tutorId ?? "__default");
    setError(null);
    const previous = selected;
    setSelected(next); // optimistic — the list is the teacher's own click
    try {
      await setClassTutor(classId, next);
      onChange?.(next);
      if (compact) setGridOpen(false);
    } catch (err) {
      setSelected(previous);
      // A 409 carries the reason the pairing cannot work (e.g. the class is
      // not recording) — show it as written rather than a generic failure.
      setError(err instanceof ConflictError ? err.message : t("saveFailed"));
    } finally {
      setSaving(null);
    }
  };

  if (state === "loading") {
    return <p className="text-sm text-muted-foreground">{t("loading")}</p>;
  }
  if (state === "error") {
    // Was "Reload the page to try again" — a dead end on a page with unsaved
    // edits elsewhere. Retry re-reads only the catalogue.
    return <LoadError what={t("listWhat")} onRetry={() => setLoadNonce((n) => n + 1)} />;
  }

  if (compact && !gridOpen) {
    const chosen = selected ? tutors.find((tu) => tu.id === selected) : undefined;
    return (
      <div className="space-y-2" data-testid="tutor-chosen">
        <div className="flex flex-wrap items-center gap-3 rounded-lg border border-border p-3">
          {selected ? (
            <>
              <TutorFace avatar={chosen?.persona?.avatar} name={chosen?.displayName ?? selected} size="lg" />
              <span className="flex min-w-0 flex-1 flex-col">
                <span className="truncate font-medium text-foreground">{chosen?.displayName ?? selected}</span>
                <span className="text-xs text-muted-foreground">{chosen?.frameworkName ?? t("noApproach")}</span>
              </span>
            </>
          ) : (
            <p className="flex min-w-0 flex-1 items-start gap-1.5 text-sm text-muted-foreground">
              <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
              {t("noneChosen")}
            </p>
          )}
          <Button size="sm" variant="secondary" onClick={() => setGridOpen(true)}>
            {selected ? t("change") : t("choose")}
          </Button>
        </div>
        {chosen?.frameworkSummary ? (
          <details>
            <summary className="flex cursor-pointer items-center gap-1.5 text-xs text-muted-foreground">
              <BookOpen className="h-3 w-3" aria-hidden />
              {t("whatDoesItDo")}
            </summary>
            <p className="mt-1.5 text-xs leading-relaxed text-muted-foreground">{chosen.frameworkSummary}</p>
          </details>
        ) : null}
        {error ? (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        ) : null}
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <p className="text-sm text-muted-foreground">
        {className ? t("classScope", { className }) : t("intro")}
      </p>

      {saving !== null ? (
        <p role="status" className="text-sm font-medium">{t("saving")}</p>
      ) : null}

      <ul className="grid gap-2 sm:grid-cols-2">
        {tutors.map((tu) => (
          <li key={tu.id}>
            <TutorCard
              tutor={tu}
              selected={selected === tu.id}
              saving={saving !== null}
              blocked={!!tu.requiresGroupTalk && !recordingEnabled}
              onClick={() => void choose(tu.id)}
            />
          </li>
        ))}
      </ul>

      {error ? (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      ) : null}

      {selected === null ? (
        <p className="flex items-start gap-1.5 text-xs text-muted-foreground">
          <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
          {t("noneChosen")}
        </p>
      ) : null}

      {compact ? (
        <div className="flex flex-wrap gap-2">
          {/* Clearing used to be possible only by clicking the selected card
              again, which nothing said. Still works; this says it. */}
          {selected !== null ? (
            <Button
              size="sm"
              variant="ghost"
              onClick={() => void choose(null)}
              disabled={saving !== null}
              pending={saving === "__default"}
            >
              {t("useDefault")}
            </Button>
          ) : null}
          <Button size="sm" variant="secondary" disabled={saving !== null} onClick={() => setGridOpen(false)}>
            {t("closeGrid")}
          </Button>
        </div>
      ) : null}
    </div>
  );
}

function TutorCard({
  tutor,
  selected,
  saving,
  blocked,
  onClick,
}: {
  tutor: TutorPayload;
  selected: boolean;
  saving: boolean;
  /** The approach needs the class's lesson recording and the class has none. */
  blocked: boolean;
  onClick: () => void;
}) {
  // 1.1.111: the card used to read "<tone> · <approach>", because tone was a
  // second, independently chosen axis. It is now a property OF the approach, so
  // naming it separately here would advertise a choice a teacher cannot make
  // and, worse, imply it might disagree with the approach beside it.
  const t = useT("TutorPicker");
  const teaches = tutor.frameworkName ?? t("noApproach");

  return (
    <div
      className={`rounded-lg border p-3 transition-colors ${
        selected ? "border-brand bg-brand/5" : "border-border hover:bg-accent"
      }`}
    >
      <button
        type="button"
        onClick={onClick}
        aria-pressed={selected}
        aria-disabled={blocked || undefined}
        disabled={saving || blocked}
        title={blocked ? t("needsRecordingWhy") : undefined}
        className="flex w-full items-start gap-3 text-left disabled:opacity-60"
      >
        <TutorFace avatar={tutor.persona?.avatar} name={tutor.displayName} size="lg" />

        <span className="flex min-w-0 flex-1 flex-col">
          <span className="flex items-center gap-1.5">
            <span className="truncate font-medium text-foreground">{tutor.displayName}</span>
            {tutor.isVariant ? (
              <span className="shrink-0 rounded bg-muted px-1.5 py-0.5 text-[11px] text-muted-foreground">
                {t("variant")}
              </span>
            ) : null}
            {selected ? <Check className="ml-auto h-4 w-4 shrink-0 text-brand" aria-hidden /> : null}
          </span>
          <span className="mt-0.5 text-xs text-muted-foreground">{teaches}</span>
          {tutor.requiresGroupTalk ? (
            <span className="mt-1 inline-flex w-fit items-center gap-1 rounded bg-amber-50 px-1.5 py-0.5 text-[11px] font-medium text-amber-800">
              <Radio className="h-3 w-3" aria-hidden />
              {t("needsRecording")}
            </span>
          ) : null}
        </span>
      </button>
      {blocked ? <p className="mt-1.5 text-xs text-muted-foreground">{t("needsRecordingWhy")}</p> : null}

      {/* Reviewability, one disclosure away — a teacher can see what the
          teaching approach actually asks the tutor to do before choosing it. */}
      {tutor.frameworkSummary ? (
        <details className="mt-2">
          <summary className="flex cursor-pointer items-center gap-1.5 text-xs text-muted-foreground">
            <BookOpen className="h-3 w-3" aria-hidden />
            {t("whatDoesItDo")}
          </summary>
          <p className="mt-1.5 text-xs leading-relaxed text-muted-foreground">
            {tutor.frameworkSummary}
          </p>
        </details>
      ) : null}
    </div>
  );
}
