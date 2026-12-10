"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Plus, RotateCcw, Trash2 } from "lucide-react";

import {
  type FrameworkStructure,
  type TeachingFrameworkPayload,
  previewFrameworkStructure,
} from "@/lib/teacherApi";
import { RegisterPicker } from "@/components/teacher/research/RegisterPicker";
import type { TutorProposal } from "@/app/teacher/research/frameworks/tutorCopilotProposal";
import { useT } from "@/i18n";

/**
 * Edit a teaching framework's THEORY — constructs, observable behaviours,
 * counter-indications, evaluation hints and citations (1.1.91 TUTOR-4).
 *
 * ## Why this exists rather than a bigger textarea
 *
 * The framework layer's whole claim is that a tutor's prompt is *derived from*
 * a theory, so a reader can hold one against the other and check it. Editing the
 * rendered instruction breaks that on arrival: whatever a researcher types
 * becomes the prompt, and its relationship to the constructs — and therefore to
 * the papers — is gone. Editing the structure keeps the derivation intact, which
 * is the difference between a research instrument and a prompt box.
 *
 * It also has to come BEFORE the M2 co-pilot. `draft_tutor_prompt` proposes a
 * prompt generated from constructs; with no structural editor its output could
 * only land as free text, and the theory trace it exists to preserve would break
 * the moment it was accepted.
 *
 * ## The preview is server-rendered, deliberately
 *
 * The generator is deterministic Python. A client-side re-implementation would
 * drift from what the tutor is actually told — the precise failure this layer
 * exists to prevent — so the preview round-trips to `/structure/preview`, which
 * renders without saving. Debounced, because it fires on every keystroke.
 *
 * ## Citations
 *
 * `vouchedBy` is required and non-empty here because it is required and
 * non-empty in the backend model, where an unvouched citation is
 * unconstructable. A researcher's initials, never a model's name. The form
 * refuses to submit rather than letting the server 422 — but the server is the
 * guard, and it stays the guard when the co-pilot is what fills this in.
 */

type Construct = TeachingFrameworkPayload["constructs"][number];
type Behaviour = Construct["behaviours"][number];
type Citation = TeachingFrameworkPayload["provenance"][number];

const PREVIEW_DEBOUNCE_MS = 400;

export type BehaviourProposal = Extract<TutorProposal, { kind: "propose_behaviours" }>;

export function frameworkAdditions(fw: TeachingFrameworkPayload, proposal: BehaviourProposal): BehaviourProposal | null {
  const matches = fw.constructs.filter((c) => c.name === proposal.constructName);
  if (matches.length !== 1) return null;
  const [construct] = matches;
  const additions = (items: string[], existing: string[]) =>
    [...new Set(items.map((item) => item.trim()).filter(Boolean))].filter((item) => !existing.includes(item));
  const behaviours = additions(proposal.behaviours, construct.behaviours.map((b) => b.text));
  const avoid = additions(proposal.avoid, construct.avoid);
  return behaviours.length || avoid.length ? { ...proposal, behaviours, avoid } : null;
}

function structureOf(fw: TeachingFrameworkPayload, proposal?: BehaviourProposal): FrameworkStructure {
  return {
    summary: fw.summary,
    register: fw.register,
    provenance: fw.provenance,
    constructs: proposal
      ? fw.constructs.map((construct) =>
          construct.name === proposal.constructName
            ? {
                ...construct,
                behaviours: [...construct.behaviours, ...proposal.behaviours.map((text) => ({ text }))],
                avoid: [...construct.avoid, ...proposal.avoid],
              }
            : construct,
        )
      : fw.constructs,
  };
}

function defaultStructureOf(fw: TeachingFrameworkPayload): FrameworkStructure {
  return JSON.parse(
    JSON.stringify({
      summary: fw.defaultSummary,
      constructs: fw.defaultConstructs,
      provenance: fw.defaultProvenance,
      // Reset restores the PUBLISHED voice, which for every git framework is
      // none — the seven declare no register, so they cannot contradict
      // themselves until someone deliberately gives them one.
      register: null,
    }),
  );
}

/** A small labelled textarea — the shape repeated all over this editor. */
function Field({
  id,
  label,
  value,
  onChange,
  rows = 2,
  placeholder,
  hint,
}: {
  id: string;
  label: string;
  value: string;
  onChange: (v: string) => void;
  rows?: number;
  placeholder?: string;
  hint?: string;
}) {
  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-xs font-medium">
        {label}
      </label>
      <textarea
        id={id}
        rows={rows}
        value={value}
        placeholder={placeholder}
        onChange={(e) => onChange(e.target.value)}
        className="w-full rounded border bg-background px-2 py-1.5 text-sm"
      />
      {hint ? <p className="mt-1 text-[11px] text-muted-foreground">{hint}</p> : null}
    </div>
  );
}

function ListEditor({
  idPrefix,
  label,
  hint,
  items,
  onChange,
  addLabel,
}: {
  idPrefix: string;
  label: string;
  hint?: string;
  items: string[];
  onChange: (next: string[]) => void;
  addLabel: string;
}) {
  const t = useT("FrameworkStructureEditor");
  return (
    <div>
      <p className="mb-1 text-xs font-medium">{label}</p>
      {hint ? <p className="mb-2 text-[11px] text-muted-foreground">{hint}</p> : null}
      <div className="space-y-1.5">
        {items.map((text, i) => (
          <div key={`${idPrefix}-${i}`} className="flex gap-1.5">
            <input
              aria-label={t("itemAria", { label, n: i + 1 })}
              value={text}
              onChange={(e) => onChange(items.map((x, j) => (j === i ? e.target.value : x)))}
              className="w-full rounded border bg-background px-2 py-1 text-sm"
            />
            <button
              type="button"
              aria-label={t("removeItem", { label: label.toLowerCase(), n: i + 1 })}
              onClick={() => onChange(items.filter((_, j) => j !== i))}
              className="shrink-0 rounded border px-2 hover:bg-muted"
            >
              <Trash2 className="h-3.5 w-3.5" aria-hidden />
            </button>
          </div>
        ))}
      </div>
      <button
        type="button"
        onClick={() => onChange([...items, ""])}
        className="mt-1.5 flex items-center gap-1 rounded border px-2 py-1 text-xs hover:bg-muted"
      >
        <Plus className="h-3 w-3" aria-hidden />
        {addLabel}
      </button>
    </div>
  );
}

export function FrameworkStructureEditor({
  framework,
  initialAdditions,
  onSave,
  onCancel,
  onRevert,
  busy,
  error,
}: {
  framework: TeachingFrameworkPayload;
  initialAdditions?: BehaviourProposal;
  onSave: (structure: FrameworkStructure) => void;
  /** Delete the saved override and go back to the published framework.
   *  Undefined when there is nothing to revert. */
  onRevert?: () => void;
  onCancel: () => void;
  busy: boolean;
  error: string | null;
}) {
  const t = useT("FrameworkStructureEditor");
  const [draft, setDraft] = useState<FrameworkStructure>(() => structureOf(framework, initialAdditions));
  const [preview, setPreview] = useState(framework.instruction);
  const [previewError, setPreviewError] = useState(false);
  const seq = useRef(0);

  const update = useCallback((patch: Partial<FrameworkStructure>) => {
    setDraft((d) => ({ ...d, ...patch }));
  }, []);

  const patchConstruct = useCallback((i: number, patch: Partial<Construct>) => {
    setDraft((d) => ({ ...d, constructs: d.constructs.map((c, j) => (j === i ? { ...c, ...patch } : c)) }));
  }, []);

  // Live preview from the REAL generator, debounced. `seq` drops responses that
  // arrive out of order — without it a slow early request can overwrite the
  // preview for text the researcher has since changed.
  useEffect(() => {
    const mine = ++seq.current;
    const timer = setTimeout(() => {
      previewFrameworkStructure(framework.id, draft)
        .then((r) => {
          if (mine !== seq.current) return;
          setPreview(r.instruction);
          setPreviewError(false);
        })
        .catch(() => {
          if (mine !== seq.current) return;
          setPreviewError(true);
        });
    }, PREVIEW_DEBOUNCE_MS);
    return () => clearTimeout(timer);
  }, [draft, framework.id]);

  const unvouched = useMemo(
    () => draft.provenance.some((p) => !p.citation.trim() || !p.vouchedBy.trim()),
    [draft.provenance],
  );
  const noConstructs = draft.constructs.length === 0;

  return (
    <div className="mt-4 space-y-5 border-t pt-4">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h3 className="text-sm font-medium">{t("heading")}</h3>
          <p className="mt-0.5 text-xs text-muted-foreground">{t("intro")}</p>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          {/* Two different things, and the labels have to say which is which.
              "Reset the form" only refills these fields from the published
              framework — the saved override is untouched until you save.
              "Discard saved edits" deletes it. Conflating them would let a
              researcher believe they had reverted when they had not. */}
          <button
            type="button"
            onClick={() => setDraft(defaultStructureOf(framework))}
            className="flex items-center gap-1.5 rounded border px-2 py-1 text-xs hover:bg-muted"
          >
            <RotateCcw className="h-3 w-3" aria-hidden />
            {t("resetForm")}
          </button>
          {onRevert ? (
            <button
              type="button"
              onClick={onRevert}
              className="flex items-center gap-1.5 rounded border px-2 py-1 text-xs hover:bg-muted"
            >
              {t("discard")}
            </button>
          ) : null}
        </div>
      </div>

      <Field
        id={`summary-${framework.id}`}
        label={t("summary")}
        value={draft.summary}
        onChange={(v) => update({ summary: v })}
        rows={3}
        hint={t("summaryHint")}
      />

      {/* ── constructs ── */}
      <div className="space-y-4">
        <p className="text-xs font-medium">{t("constructsHeading")}</p>
        {draft.constructs.map((c, i) => (
          <div key={`c-${i}`} className="space-y-3 rounded-lg border bg-muted/20 p-3">
            <div className="flex items-center gap-2">
              <input
                aria-label={t("constructName", { n: i + 1 })}
                value={c.name}
                onChange={(e) => patchConstruct(i, { name: e.target.value })}
                className="w-full rounded border bg-background px-2 py-1 text-sm font-medium"
              />
              <button
                type="button"
                aria-label={t("removeConstruct", { name: c.name || i + 1 })}
                onClick={() => update({ constructs: draft.constructs.filter((_, j) => j !== i) })}
                className="shrink-0 rounded border px-2 py-1 hover:bg-muted"
              >
                <Trash2 className="h-3.5 w-3.5" aria-hidden />
              </button>
            </div>

            <Field
              id={`c-summary-${framework.id}-${i}`}
              label={t("whatItIs")}
              value={c.summary ?? ""}
              onChange={(v) => patchConstruct(i, { summary: v })}
            />

            <ListEditor
              idPrefix={`beh-${i}`}
              label={t("behaviours")}
              hint={t("behavioursHint")}
              items={c.behaviours.map((b) => b.text)}
              addLabel={t("addBehaviour")}
              onChange={(next) =>
                patchConstruct(i, {
                  // Preserve each behaviour's `dimension` across an edit: it is
                  // the epistemic/conceptual tag the theory carries, and
                  // rebuilding from text alone would silently drop it.
                  behaviours: next.map(
                    (text, k): Behaviour => ({ text, dimension: c.behaviours[k]?.dimension ?? null }),
                  ),
                })
              }
            />

            <ListEditor
              idPrefix={`avoid-${i}`}
              label={t("avoid")}
              hint={t("avoidHint")}
              items={c.avoid}
              addLabel={t("addAvoid")}
              onChange={(next) => patchConstruct(i, { avoid: next })}
            />

            <Field
              id={`c-eval-${framework.id}-${i}`}
              label={t("evaluation")}
              value={c.evaluationHint ?? ""}
              onChange={(v) => patchConstruct(i, { evaluationHint: v })}
              hint={t("evaluationHint")}
            />
          </div>
        ))}
        <button
          type="button"
          onClick={() =>
            update({
              constructs: [...draft.constructs, { name: "", summary: "", behaviours: [], avoid: [] }],
            })
          }
          className="flex items-center gap-1 rounded border px-2 py-1 text-xs hover:bg-muted"
        >
          <Plus className="h-3 w-3" aria-hidden />
          {t("addConstruct")}
        </button>
      </div>

      {/* ── references ── */}
      <div className="space-y-3">
        <div>
          <p className="text-xs font-medium">{t("references")}</p>
          <p className="mt-0.5 text-[11px] text-muted-foreground">{t("referencesHint")}</p>
        </div>
        {draft.provenance.map((p, i) => (
          <div key={`p-${i}`} className="space-y-2 rounded-lg border bg-muted/20 p-3">
            <div className="flex items-start gap-2">
              <div className="w-full">
                <Field
                  id={`cite-${framework.id}-${i}`}
                  label={t("citation")}
                  value={p.citation}
                  onChange={(v) =>
                    update({
                      provenance: draft.provenance.map((q, j): Citation =>
                        j === i ? { ...q, citation: v } : q,
                      ),
                    })
                  }
                />
              </div>
              <button
                type="button"
                aria-label={t("removeReference", { n: i + 1 })}
                onClick={() => update({ provenance: draft.provenance.filter((_, j) => j !== i) })}
                className="mt-5 shrink-0 rounded border px-2 py-1 hover:bg-muted"
              >
                <Trash2 className="h-3.5 w-3.5" aria-hidden />
              </button>
            </div>
            <div>
              <label htmlFor={`vouch-${framework.id}-${i}`} className="mb-1 block text-xs font-medium">
                {t("checkedBy")}
              </label>
              <input
                id={`vouch-${framework.id}-${i}`}
                value={p.vouchedBy}
                placeholder={t("initialsPlaceholder")}
                onChange={(e) =>
                  update({
                    provenance: draft.provenance.map((q, j): Citation =>
                      j === i ? { ...q, vouchedBy: e.target.value } : q,
                    ),
                  })
                }
                className="w-40 rounded border bg-background px-2 py-1 text-sm"
              />
            </div>
            <Field
              id={`note-${framework.id}-${i}`}
              label={t("note")}
              value={p.note ?? ""}
              onChange={(v) =>
                update({
                  provenance: draft.provenance.map((q, j): Citation => (j === i ? { ...q, note: v } : q)),
                })
              }
              hint={t("noteHint")}
            />
          </div>
        ))}
        <button
          type="button"
          onClick={() => update({ provenance: [...draft.provenance, { citation: "", vouchedBy: "", note: "" }] })}
          className="flex items-center gap-1 rounded border px-2 py-1 text-xs hover:bg-muted"
        >
          <Plus className="h-3 w-3" aria-hidden />
          {t("addReference")}
        </button>
      </div>

      {/* The approach's VOICE (1.1.111) — deliberately here, between the moves
          and the preview. It used to be an independent axis chosen on a persona
          or an activity, where nobody could see the moves it would contradict. */}
      <RegisterPicker
        value={draft.register}
        askMoveCount={draft.constructs.reduce(
          (n, c) =>
            n +
            c.behaviours.filter((b) => /\bask|\bquestion|\bpredict|\belicit|\bwhy\b/i.test(b.text)).length,
          0,
        )}
        onChange={(register) => update({ register })}
      />

      {/* ── live preview ── */}
      <div>
        <p className="mb-1 text-xs font-medium">{t("previewHeading")}</p>
        <p className="mb-2 text-[11px] text-muted-foreground">{t("previewHint")}</p>
        <pre
          data-testid="structure-preview"
          className="max-h-80 overflow-auto whitespace-pre-wrap rounded border bg-muted/40 p-3 font-mono text-xs"
        >
          {preview}
        </pre>
        {previewError ? (
          <p className="mt-1 text-[11px] text-muted-foreground">
            {t("previewFailed")}
          </p>
        ) : null}
      </div>

      {noConstructs ? (
        <p className="text-sm text-destructive">
          {t("needConstruct")}
        </p>
      ) : null}
      {unvouched ? (
        <p className="text-sm text-destructive">
          {t("needCitation")}
        </p>
      ) : null}
      {error ? <p className="text-sm text-destructive">{error}</p> : null}

      <div className="flex gap-2">
        <button
          type="button"
          disabled={busy || noConstructs || unvouched}
          onClick={() => onSave(draft)}
          className="rounded bg-brand px-3 py-1.5 text-sm text-primary-foreground disabled:opacity-50"
        >
          {busy ? t("saving") : t("save")}
        </button>
        <button type="button" onClick={onCancel} className="rounded border px-3 py-1.5 text-sm hover:bg-muted">
          {t("cancel")}
        </button>
      </div>
    </div>
  );
}
