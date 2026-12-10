"use client";

import { useLocaleMode, useT, type MessageKey } from "@/i18n";
import { MESSAGES } from "@/i18n/messages";
import type { ProgressStage } from "@/lib/narratedProgress";

type StageKey = Exclude<MessageKey<"NarratedProgress">, "starting">;

export function NarratedProgress({ stages }: { stages: readonly ProgressStage[] }) {
  const t = useT("NarratedProgress");
  const locale = useLocaleMode();
  const messages = MESSAGES[locale === "en" ? "en" : "da"].NarratedProgress;
  const labels = stages
    .filter(({ stage }) => stage !== "starting" && Object.prototype.hasOwnProperty.call(messages, stage))
    .map(({ stage, params }) => t(stage as StageKey, params));
  const current = labels.at(-1) ?? t("starting");

  return (
    <div className="text-sm text-muted-foreground">
      <p role="status" aria-atomic="true" className={labels.length ? "sr-only" : undefined}>
        {current}
      </p>
      {labels.length > 0 && (
        <ol className="list-decimal space-y-0.5 pl-5">
          {labels.map((label, index) => {
            const active = index === labels.length - 1;
            return (
              <li
                key={index}
                aria-current={active ? "step" : undefined}
                className={active ? "font-medium text-foreground" : undefined}
              >
                {label}
              </li>
            );
          })}
        </ol>
      )}
    </div>
  );
}
