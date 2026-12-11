"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { useState } from "react";
import { TableEditor, newTable, type TableEditorValue } from "./TableEditor";
import type { ActivityBuilder } from "@/hooks/useActivityBuilder";
import { useT } from "@/i18n";

export function previewTableEnabled(editor: string | null): boolean {
  const project = process.env.NEXT_PUBLIC_FIREBASE_PROJECT_ID;
  return editor === "preview" && (project === "aipla-dev-2026" || project === "aipla-test-2026");
}

export type PreviewTableBuilder = Pick<ActivityBuilder, "table" | "setTable" | "nextElementKey">;

export function PreviewTableAction({ builder }: { builder: PreviewTableBuilder }) {
  const t = useT("ActivityPreview");
  const [draft, setDraft] = useState<TableEditorValue[] | null>(null);
  const title = builder.table.length ? t("editTables") : t("addTable");
  const valid = draft?.every((table) => table.columns.some((column) => column.label.trim()));
  const button = "rounded-md border border-border bg-background px-3 py-2 text-sm";
  return (
    <div className="flex flex-wrap justify-between gap-2 p-3">
      <Dialog.Root open={draft !== null} onOpenChange={(open) => {
        setDraft(open ? (builder.table.length ? builder.table : [newTable(builder.nextElementKey)]) : null);
      }}>
        <Dialog.Trigger type="button" className={button}>{title}</Dialog.Trigger>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-black/40" />
          <Dialog.Content aria-describedby={undefined} className="fixed inset-x-0 bottom-0 z-50 flex max-h-[90dvh] flex-col gap-4 rounded-t-lg bg-background p-4 shadow-xl sm:inset-y-0 sm:left-auto sm:w-[30rem] sm:max-h-none">
            <Dialog.Title className="text-lg font-semibold">{title}</Dialog.Title>
            <div className="min-h-0 flex-1 overflow-y-auto">
              <TableEditor value={draft ?? []} onChange={setDraft} nextKey={builder.nextElementKey} />
            </div>
            {!valid && <p className="text-sm text-muted-foreground">{t("labelColumn")}</p>}
            <div className="flex justify-end gap-2">
              <Dialog.Close type="button" className={button}>{t("close")}</Dialog.Close>
              <button type="button" disabled={!valid} className="rounded-md bg-primary px-3 py-2 text-sm text-primary-foreground disabled:opacity-50" onClick={() => {
                if (draft && valid) {
                  builder.setTable(draft);
                  setDraft(null);
                }
              }}>{t("applyTables")}</button>
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
      <button type="button" className="text-sm underline" onClick={() => {
        const url = new URL(window.location.href);
        url.searchParams.delete("editor");
        window.history.replaceState(null, "", url);
      }}>{t("standardEditor")}</button>
    </div>
  );
}
