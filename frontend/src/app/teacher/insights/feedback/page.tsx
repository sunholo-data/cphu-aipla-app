"use client";

import { ListFilter, RefreshCw, ThumbsDown, ThumbsUp } from "lucide-react";
import { useEffect, useState } from "react";

import { InsightsTabs } from "@/components/teacher/insights/InsightsTabs";
import { TeacherPage } from "@/components/teacher/ui/TeacherPage";
import { Button } from "@/components/ui/button";
import { useEnvironment } from "@/hooks/useEnvironment";
import { useIsResearcher } from "@/hooks/useIsResearcher";
import { useLocaleMode, useT } from "@/i18n";
import { fetchWithTeacherAuth } from "@/lib/apiClient";
import { feedbackEnabled, TOPICS, type FeedbackReview, type Rating } from "@/lib/uiFeedback";
import { cn } from "@/lib/utils";

const filters = [
  { key: "all", icon: ListFilter },
  { key: "good", icon: ThumbsUp },
  { key: "bad", icon: ThumbsDown },
] as const;

export default function FeedbackPage() {
  const t = useT("UiFeedback");
  const isResearcher = useIsResearcher();
  const environment = useEnvironment();
  if (!isResearcher || !feedbackEnabled(environment)) {
    return <p className="p-4 text-sm text-muted-foreground">{t("access")}</p>;
  }
  return <FeedbackInbox />;
}

function FeedbackInbox() {
  const t = useT("UiFeedback");
  const locale = useLocaleMode();
  const [reports, setReports] = useState<FeedbackReview[]>([]);
  const [status, setStatus] = useState<"loading" | "ready" | "error" | "access">("loading");
  const [reload, setReload] = useState(0);
  const [rating, setRating] = useState<Rating | "all">("all");
  const [screen, setScreen] = useState("");
  const [topic, setTopic] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const response = await fetchWithTeacherAuth("/api/proxy/api/research/ui-feedback", {
          signal: controller.signal,
          referrerPolicy: "no-referrer",
        });
        if (controller.signal.aborted) return;
        if (!response.ok) {
          setStatus(response.status === 403 ? "access" : "error");
          return;
        }
        const data = (await response.json()) as FeedbackReview[];
        if (!Array.isArray(data)) throw new Error("Invalid feedback response");
        if (controller.signal.aborted) return;
        setReports(data);
        setScreen((current) => data.some((report) => report.screen === current) ? current : "");
        setStatus("ready");
      } catch {
        if (!controller.signal.aborted) setStatus("error");
      }
    }
    void load();
    return () => controller.abort();
  }, [reload]);

  const screens = [...new Set(reports.map((report) => report.screen))].sort((a, b) => t(a).localeCompare(t(b)));
  const byPage = reports.filter((report) => (!screen || report.screen === screen) && (!topic || report.topic === topic));
  const visible = byPage.filter((report) => rating === "all" || report.rating === rating);
  const when = new Intl.DateTimeFormat(locale === "en" ? "en-GB" : "da-DK", { dateStyle: "medium", timeStyle: "short" });
  const selectStyle = "max-w-full rounded-lg border border-border bg-background px-3 py-2 text-sm focus-visible:outline-ring";

  return (
    <TeacherPage
      title={t("reviewTitle")}
      subtitle={t("reviewSubtitle")}
      actions={
        <Button
          onClick={() => { setStatus("loading"); setReload((n) => n + 1); }}
          disabled={status === "loading"}
        >
          <RefreshCw className="h-4 w-4" aria-hidden="true" />
          {t("refresh")}
        </Button>
      }
    >
      <InsightsTabs />
      {status === "loading" && <p role="status">{t("loading")}</p>}
      {(status === "access" || status === "error") && (
        <p role="alert" className="text-sm text-destructive">{t(status === "access" ? "access" : "loadError")}</p>
      )}
      {status === "ready" && (reports.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("empty")}</p>
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-2">
            <select className={selectStyle} aria-label={t("screen")} value={screen} onChange={(e) => setScreen(e.target.value)}>
              <option value="">{t("allScreens")}</option>
              {screens.map((item) => <option key={item} value={item}>{t(item)}</option>)}
            </select>
            <select className={selectStyle} aria-label={t("topic")} value={topic} onChange={(e) => setTopic(e.target.value)}>
              <option value="">{t("allTopics")}</option>
              {TOPICS.map((item) => <option key={item} value={item}>{t(item)}</option>)}
            </select>
          </div>
          <div className="grid grid-cols-3 gap-2" role="group" aria-label={t("filterLabel")}>
            {filters.map(({ key, icon: Icon }) => (
              <button
                type="button" key={key} aria-pressed={rating === key}
                onClick={() => setRating(key)}
                className={cn(
                  "flex min-w-0 flex-col items-start justify-between gap-2 rounded-xl border p-3 text-left hover:bg-muted/70 focus-visible:outline-ring sm:p-4",
                  rating === key ? "border-primary bg-primary/5" : "border-border",
                )}
              >
                <span className="flex flex-col items-start gap-2 text-xs font-medium sm:flex-row sm:items-center sm:text-sm">
                  <Icon aria-hidden="true" className="h-4 w-4" />
                  {t(key)}
                </span>
                <span className="text-2xl font-semibold tabular-nums">
                  {key === "all" ? byPage.length : byPage.filter((item) => item.rating === key).length}
                </span>
              </button>
            ))}
          </div>
          <div>
            <p className="mb-2 text-sm font-medium" role="status">
              {visible.length ? t("results", { count: visible.length }) : t("noMatch")}
            </p>
            <ol className="divide-y divide-border border-t border-border">
              {visible.map((row, i) => {
                const positive = row.rating === "good";
                const Icon = positive ? ThumbsUp : ThumbsDown;
                return (
                  <li key={row.submittedAt + i} className="flex items-start gap-3 py-4">
                    <div className={cn("rounded-full p-2", positive
                      ? "bg-emerald-50 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200"
                      : "bg-amber-50 text-amber-900 dark:bg-amber-950 dark:text-amber-200")}>
                      <Icon className="h-4 w-4" aria-hidden="true" />
                      <span className="sr-only">{t(row.rating)}</span>
                    </div>
                    <div className="min-w-0 flex-1 space-y-1.5">
                      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                        <span className="font-semibold">{t(row.screen)}</span>
                        {row.topic && <span className="rounded-full bg-muted px-2 py-1 text-xs">{t(row.topic)}</span>}
                        <time className="text-xs text-muted-foreground sm:ml-auto" dateTime={row.submittedAt}>
                          {when.format(new Date(row.submittedAt))}
                        </time>
                      </div>
                      {row.comment && <p className="whitespace-pre-wrap text-sm [overflow-wrap:anywhere]">{row.comment}</p>}
                      <p className="text-xs text-muted-foreground">{t(row.viewport)} · {t(row.language)}</p>
                    </div>
                  </li>
                );
              })}
            </ol>
          </div>
        </>
      ))}
    </TeacherPage>
  );
}
