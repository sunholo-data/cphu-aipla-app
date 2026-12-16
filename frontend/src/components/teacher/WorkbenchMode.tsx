"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { Table2 } from "lucide-react";
import { useState } from "react";

import { newTable, TableEditor, type TableEditorValue } from "@/components/teacher/TableEditor";
import { Button } from "@/components/ui/button";
import type { ActivityBuilder } from "@/hooks/useActivityBuilder";
import { useT } from "@/i18n";

/** Both layouts edit the same builder, including when a draft already has tools. */
export function WorkbenchModeToggle({ canvas, onToggle }: { canvas: boolean; onToggle: () => void }) {
  const t = useT("WorkbenchMode");
  return (
    <Button type="button" variant="secondary" size="sm" onClick={onToggle}>
      {t(canvas ? "full" : "simple")}
    </Button>
  );
}

export function WorkbenchTable({ builder }: { builder: ActivityBuilder }) {
  const t = useT("WorkbenchMode");
  if (builder.table.length > 1) {
    return <p className="text-sm text-muted-foreground">{t("multiple")}</p>;
  }
  return <TableDrawer builder={builder} />;
}

function TableDrawer({ builder }: { builder: ActivityBuilder }) {
  const t = useT("WorkbenchMode");
  // TableEditor updates immutably. Escape and Cancel discard the local copy
  // without triggering chart reconciliation in the shared builder.
  const [draft, setDraft] = useState<TableEditorValue[]>([]);
  const title = t(builder.table.length ? "edit" : "add");
  const valid = draft[0]?.columns.length > 0 && draft[0].columns.every((c) => c.label.trim());

  return (
    <Dialog.Root
      open={draft.length > 0}
      onOpenChange={(open) => {
        setDraft(open ? [builder.table[0] ?? newTable(builder.nextElementKey)] : []);
      }}
    >
      <Dialog.Trigger asChild>
        <Button type="button" variant="secondary" className="h-auto whitespace-normal py-2">
          <Table2 aria-hidden="true" className="h-4 w-4 shrink-0" />
          {title}
        </Button>
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/30" />
        <Dialog.Content className="fixed inset-x-0 bottom-0 z-50 flex max-h-[90dvh] flex-col gap-3 rounded-t-xl bg-background p-4 shadow-xl sm:inset-y-0 sm:left-auto sm:w-[32rem] sm:max-h-none sm:rounded-none">
          <Dialog.Title className="text-lg font-semibold">{title}</Dialog.Title>
          <Dialog.Description className="text-sm text-muted-foreground">{t("scope")}</Dialog.Description>
          <div className="min-h-0 overflow-y-auto overscroll-contain p-1">
            <TableEditor single value={draft} onChange={setDraft} nextKey={builder.nextElementKey} />
          </div>
          <p className="text-sm text-muted-foreground">{t("hint")}</p>
          <div className="flex flex-wrap justify-end gap-2 pb-[env(safe-area-inset-bottom)]">
            <Dialog.Close asChild>
              <Button type="button" variant="secondary">{t("cancel")}</Button>
            </Dialog.Close>
            <Button
              type="button"
              disabled={!valid}
              onClick={() => {
                builder.setTable(draft);
                setDraft([]);
              }}
            >
              {t("apply")}
            </Button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
