"use client";

// Researcher lens-config panel (RUBRIC-1 M3 / 1.1.57) — the first researcher
// CONFIG-WRITE surface of the prompt-transparency direction: experiment with
// the competency-judge lenses (model, enabled, prompt override) and run one
// against a captured session, all without a deploy or reseed.
//
// RESEARCHER-ONLY (useIsResearcher; the API 404s everyone else) and
// R1-quarantined: nothing here is teacher- or student-visible vocabulary.
// Abstains render as DESIGNED states — an uncalibrated judge says so, it
// never fabricates a score.
//
// Lives on the tutors page's Research tools tab since the UI sweep
// (2026-11-11), beside the calibration of the same judges. It was on
// /teacher/settings, which split one research job across two unrelated pages.

import { useCallback, useEffect, useState } from "react";
import { ClipboardCopy, FlaskConical, RotateCcw } from "lucide-react";

import { useIsResearcher } from "@/hooks/useIsResearcher";
import { fetchWithTeacherAuth } from "@/lib/apiClient";
import ModelSelector from "@/components/skill/ModelSelector";
import { LoadError } from "@/components/ui/load-error";
import { NarratedProgress } from "@/components/ui/NarratedProgress";
import { NarratedProgressError, readNarratedProgress, type ProgressStage } from "@/lib/narratedProgress";
import { useT } from "@/i18n";

interface LensConfig {
  lens_id: string;
  label: string;
  model: string;
  prompt_version: string;
  enabled: boolean;
  prompt_override: string | null;
  /** The code-default judge preamble — shown read-only so a researcher edits
   *  FROM it instead of a blank box (RUBRIC-1 M3 follow-up). */
  default_prompt: string;
}

interface RubricScore {
  lensId: string;
  promptVersion: string;
  model: string;
  abstained: boolean;
  abstainReason?: string;
  profile: Record<string, { score: number | string; rationale?: string }>;
  partitionSummary: { student_initiated?: number; tutor_prompted?: number };
}


export function LensConfigPanel() {
  const t = useT("LensConfigPanel");
  const isResearcher = useIsResearcher();
  const [lenses, setLenses] = useState<LensConfig[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [retrying, setRetrying] = useState(false);

  const load = useCallback(() => {
    fetchWithTeacherAuth("/api/proxy/api/research/lens-configs")
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`${r.status}`))))
      .then((d) => {
        setLenses(d.lenses ?? []);
        setFailed(false);
      })
      .catch(() => setFailed(true))
      .finally(() => setRetrying(false));
  }, []);

  useEffect(() => {
    if (isResearcher) load();
  }, [isResearcher, load]);

  if (!isResearcher) return null;

  return (
    <section data-testid="lens-config-panel" className="flex flex-col gap-4 rounded-lg border border-border p-4">
      <div>
        <h2 className="flex items-center gap-1.5 text-sm font-semibold text-foreground">
          <FlaskConical className="h-4 w-4" aria-hidden="true" /> {t("title")}
        </h2>
        <p className="mt-1 text-xs text-muted-foreground">{t("intro")}</p>
      </div>

      {/* A failed read is not "no lenses": say what failed, with a retry. */}
      {failed ? (
        <LoadError
          what={t("loadWhat")}
          retrying={retrying}
          onRetry={() => {
            setRetrying(true);
            load();
          }}
        />
      ) : null}
      {lenses === null && !failed ? <p className="text-sm text-muted-foreground">{t("loading")}</p> : null}

      {(lenses ?? []).map((lens) => (
        <LensCard key={lens.lens_id} lens={lens} onSaved={load} />
      ))}

      <ExperimentBox lenses={lenses ?? []} />
    </section>
  );
}

function LensCard({ lens, onSaved }: { lens: LensConfig; onSaved: () => void }) {
  const t = useT("LensConfigPanel");
  const [enabled, setEnabled] = useState(lens.enabled);
  const [model, setModel] = useState(lens.model);
  const [prompt, setPrompt] = useState(lens.prompt_override ?? "");
  const [saving, setSaving] = useState(false);
  const [note, setNote] = useState<string | null>(null);

  const put = async (body: Record<string, unknown>, message: string) => {
    setSaving(true);
    setNote(null);
    try {
      const res = await fetchWithTeacherAuth(`/api/proxy/api/research/lens-configs/${lens.lens_id}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (!res.ok) throw new Error(`${res.status}`);
      setNote(message);
      onSaved();
    } catch {
      setNote(t("saveFailed"));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      data-testid={`lens-card-${lens.lens_id}`}
      className="flex flex-col gap-2 rounded-md border border-border p-3"
    >
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm font-medium text-foreground">{lens.label}</span>
        <code className="rounded bg-muted px-1.5 py-0.5 text-xs text-muted-foreground">{lens.prompt_version}</code>
        <label className="ml-auto flex items-center gap-1.5 text-xs text-muted-foreground">
          <input
            type="checkbox"
            checked={enabled}
            onChange={(e) => {
              setEnabled(e.target.checked);
              void put({ enabled: e.target.checked }, e.target.checked ? t("lensOn") : t("lensOff"));
            }}
          />
          {t("enabled")}
        </label>
      </div>

      <label className="flex flex-col gap-1 text-xs text-muted-foreground">
        <span>{t("modelLabel")}</span>
        <ModelSelector
          value={model}
          providers={["google"]}
          onChange={(apiName) => {
            setModel(apiName);
            void put({ model: apiName }, t("modelSet", { model: apiName }));
          }}
        />
        <span className="text-[11px] text-muted-foreground">{t("modelRoadmap")}</span>
      </label>

      <details className="rounded-md border border-border bg-muted/50 px-3 py-2" data-testid={`lens-default-${lens.lens_id}`}>
        <summary className="cursor-pointer text-xs font-medium text-muted-foreground">
          {prompt.trim() ? t("defaultPrompt") : t("defaultPromptInUse")}
        </summary>
        <p className="mt-1 whitespace-pre-wrap font-mono text-xs text-muted-foreground" data-testid={`lens-default-text-${lens.lens_id}`}>
          {lens.default_prompt}
        </p>
        <button
          type="button"
          onClick={() => setPrompt(lens.default_prompt)}
          className="mt-2 flex items-center gap-1 rounded border border-border px-2 py-0.5 text-xs font-medium text-muted-foreground hover:bg-background"
        >
          <ClipboardCopy className="h-3 w-3" aria-hidden="true" /> {t("copyIntoEditor")}
        </button>
      </details>

      <label className="flex flex-col gap-1">
        <span className="text-xs font-medium text-muted-foreground">{t("overrideLabel")}</span>
        <textarea
          aria-label={t("overrideAria", { lens: lens.lens_id })}
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          rows={5}
          maxLength={8000}
          placeholder={t("overridePlaceholder")}
          className="rounded-md border border-border px-3 py-2 font-mono text-xs"
        />
        <span className="text-[11px] text-muted-foreground">{t("overrideNote")}</span>
      </label>
      <div className="flex items-center gap-2">
        <button
          type="button"
          disabled={saving}
          onClick={() => void put({ promptOverride: prompt.trim() || null }, t("promptSaved"))}
          className="rounded border border-border bg-muted px-2.5 py-1 text-xs font-medium text-foreground hover:bg-accent disabled:opacity-50"
        >
          {t("savePrompt")}
        </button>
        <button
          type="button"
          disabled={saving}
          onClick={() => {
            setPrompt("");
            void put({ promptOverride: null }, t("resetDone"));
          }}
          className="flex items-center gap-1 rounded px-2 py-1 text-xs text-muted-foreground hover:bg-muted"
        >
          <RotateCcw className="h-3 w-3" aria-hidden="true" /> {t("reset")}
        </button>
        {note ? <span role="status" className="text-xs text-muted-foreground">{note}</span> : null}
      </div>
    </div>
  );
}

function ExperimentBox({ lenses }: { lenses: LensConfig[] }) {
  const t = useT("LensConfigPanel");
  const [sessionId, setSessionId] = useState("");
  const [lens, setLens] = useState("maps");
  const [running, setRunning] = useState(false);
  const [stages, setStages] = useState<ProgressStage[]>([]);
  const [result, setResult] = useState<RubricScore | null>(null);
  const [error, setError] = useState<string | null>(null);

  const run = async () => {
    setRunning(true);
    setStages([]);
    setResult(null);
    setError(null);
    try {
      const res = await fetchWithTeacherAuth("/api/proxy/api/research/rubric-score?stream=1", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sessionId: sessionId.trim(), lens }),
      });
      setResult(await readNarratedProgress<RubricScore>(res, (stage) => {
        setStages((previous) => [...previous, stage]);
      }));
    } catch (e) {
      if (e instanceof NarratedProgressError) {
        setError(e.status === 404 ? t("sessionNotFound") : t("scoringFailedStatus", { status: e.status }));
      } else {
        setError(t("scoringFailed"));
      }
    } finally {
      setRunning(false);
    }
  };

  return (
    <div
      data-testid="lens-experiment-box"
      className="flex flex-col gap-2 rounded-md border border-dashed border-border p-3"
    >
      <span className="text-xs font-semibold text-foreground">{t("experimentTitle")}</span>
      <div className="flex flex-wrap items-center gap-2">
        <input
          type="text"
          aria-label={t("sessionAria")}
          value={sessionId}
          onChange={(e) => setSessionId(e.target.value)}
          placeholder={t("sessionPlaceholder")}
          className="min-w-56 flex-1 rounded-md border border-border px-3 py-1.5 text-sm"
        />
        <select
          aria-label={t("lensAria")}
          value={lens}
          onChange={(e) => setLens(e.target.value)}
          className="rounded border border-border px-2 py-1.5 text-sm"
        >
          {lenses.map((l) => (
            <option key={l.lens_id} value={l.lens_id}>
              {l.lens_id}
            </option>
          ))}
        </select>
        <button
          type="button"
          disabled={running || !sessionId.trim()}
          onClick={() => void run()}
          className="rounded border border-border bg-muted px-3 py-1.5 text-sm font-medium text-foreground hover:bg-accent disabled:opacity-50"
        >
          {running ? t("scoring") : t("run")}
        </button>
      </div>

      {running ? <NarratedProgress stages={stages} /> : null}
      {error ? <p role="alert" className="text-sm text-destructive">{error}</p> : null}

      {result ? (
        <div data-testid="lens-experiment-result" className="flex flex-col gap-1.5 text-sm">
          <p className="text-xs text-muted-foreground">
            {t("resultMeta", {
              lens: result.lensId,
              version: result.promptVersion,
              model: result.model,
              student: result.partitionSummary?.student_initiated ?? 0,
              tutor: result.partitionSummary?.tutor_prompted ?? 0,
            })}
          </p>
          {result.abstained ? (
            <p className="rounded bg-muted px-2 py-1.5 text-muted-foreground" data-testid="lens-abstain">
              {t.rich("abstained", {
                reason: result.abstainReason ?? "",
                b: (c) => <span className="font-medium">{c}</span>,
              })}
            </p>
          ) : (
            <table className="text-left text-xs">
              <tbody>
                {Object.entries(result.profile).map(([category, entry]) => (
                  <tr key={category} className="border-t border-border">
                    <td className="py-1 pr-3 font-medium text-foreground">{category}</td>
                    <td className="py-1 pr-3">{String(entry.score)}</td>
                    <td className="py-1 text-muted-foreground">{entry.rationale ?? ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      ) : null}
    </div>
  );
}
