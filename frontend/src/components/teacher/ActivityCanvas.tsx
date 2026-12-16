"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { BookOpen, GraduationCap, LayoutGrid, Paperclip, Sparkles, X, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { WorkspaceSection } from "./WorkspaceElements";
import { WorkbenchTable } from "./WorkbenchMode";
import { MaterialsSection } from "./MaterialsSection";
import { WizardPreview } from "./activity-wizard/WizardFrame";
import { useCopilotEntry } from "./copilot";
import type { ActivityBuilder } from "@/hooks/useActivityBuilder";
import { useT } from "@/i18n";

export function usesActivityCanvas() {
  const project = process.env.NEXT_PUBLIC_FIREBASE_PROJECT_ID;
  return project === "aipla-dev-2026" || project === "aipla-test-2026";
}

function SettingsPanel({ label, icon: Icon, children }: { label: string; icon: LucideIcon; children: ReactNode }) {
  const t = useT("ActivityPreview");
  return (
    <Dialog.Root>
      <Dialog.Trigger type="button" className="inline-flex items-center gap-2 rounded-md border border-border bg-background px-3 py-2 text-sm font-medium hover:bg-muted">
        <Icon aria-hidden="true" className="h-4 w-4" />{label}
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/40" />
        <Dialog.Content className="fixed inset-x-0 bottom-0 z-50 flex max-h-[92dvh] flex-col rounded-t-lg bg-background shadow-xl sm:inset-y-0 sm:left-auto sm:w-[min(42rem,92vw)] sm:max-h-none">
          <div className="flex items-center justify-between border-b border-border p-4">
            <Dialog.Title className="text-lg font-semibold">{label}</Dialog.Title>
            <Dialog.Close type="button" aria-label={t("close")} className="rounded-md p-2 hover:bg-muted"><X className="h-4 w-4" /></Dialog.Close>
          </div>
          <Dialog.Description className="px-4 pt-3 text-sm text-muted-foreground">{t("draftHint")}</Dialog.Description>
          <div className="min-h-0 overflow-y-auto p-4">{children}</div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

export function ActivityCanvas({ builder, activityId, lesson, tutor, onProposeConceptMap }: {
  builder: ActivityBuilder;
  activityId?: string;
  lesson: ReactNode;
  tutor: ReactNode;
  onProposeConceptMap?: () => void;
}) {
  const t = useT("ActivityPreview");
  const entry = useCopilotEntry();
  return (
    <section aria-label={t("canvas")} className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2">
        <SettingsPanel label={t("lessonSettings")} icon={BookOpen}>{lesson}</SettingsPanel>
        <SettingsPanel label={t("materialsSettings")} icon={Paperclip}>
          <MaterialsSection materials={builder.materials} onChange={builder.setMaterials} activityId={activityId} showHeading={false} />
        </SettingsPanel>
        {entry?.registered && (
          <button type="button" className="inline-flex items-center gap-2 rounded-md px-2 py-2 text-sm font-medium text-primary" onClick={() => entry.registered?.open(t("helperPrompt"))}>
            <Sparkles aria-hidden="true" className="h-4 w-4" />{t("helper")}
          </button>
        )}
      </div>
      <div className="grid items-start gap-4 md:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
        <section className="flex min-w-0 flex-col items-start gap-3 rounded-lg border border-border p-4">
          <h2 className="font-semibold">{t("conversation")}</h2>
          <p className="whitespace-pre-wrap text-sm text-muted-foreground">
            {builder.openingByTeacher ? t("inClass") : builder.studentOpening.trim() || t("defaultOpening")}
          </p>
          {builder.starterPrompts.some((p) => p.trim()) && <ul className="list-disc pl-5 text-sm">{builder.starterPrompts.filter((p) => p.trim()).map((p, i) => <li key={i}>{p}</li>)}</ul>}
          <SettingsPanel label={t("tutorSettings")} icon={GraduationCap}>{tutor}</SettingsPanel>
        </section>
        <div className="min-w-0">
          <WizardPreview builder={builder} activityId={activityId} controls={
            <div className="flex flex-wrap items-center gap-2">
              <SettingsPanel label={t("workbenchSettings")} icon={LayoutGrid}>
                <WorkspaceSection builder={builder} activityId={activityId} onProposeConceptMap={onProposeConceptMap} />
              </SettingsPanel>
              <WorkbenchTable builder={builder} />
            </div>
          } />
        </div>
      </div>
    </section>
  );
}
