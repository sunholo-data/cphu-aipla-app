"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { Check, CheckCircle2, MessageSquarePlus, ThumbsDown, ThumbsUp, X } from "lucide-react";
import { useId, useRef, useState, type FormEvent } from "react";
import { v4 as uuid } from "uuid";

import { Button } from "@/components/ui/button";
import { useEnvironment } from "@/hooks/useEnvironment";
import { useLocaleMode, useT } from "@/i18n";
import { fetchWithAuth, fetchWithTeacherAuth } from "@/lib/apiClient";
import { feedbackEnabled, TOPICS, type Feedback, type FeedbackScreen, type Rating } from "@/lib/uiFeedback";
import { cn } from "@/lib/utils";

const choices = [
  { value: "good", icon: ThumbsUp },
  { value: "bad", icon: ThumbsDown },
] as const;
type SendError = "privateError" | "slowDown" | "session" | "error";

export function UiFeedback({ screen }: { screen: FeedbackScreen }) {
  const t = useT("UiFeedback");
  const environment = useEnvironment();
  if (!feedbackEnabled(environment)) return null;

  return (
    <Dialog.Root key={screen}>
      <Dialog.Trigger asChild>
        <Button
          aria-label={t("trigger")}
          title={t("trigger")}
          variant="ghost"
          className="min-w-9 gap-1.5 px-2 text-xs text-foreground"
        >
          <MessageSquarePlus aria-hidden="true" className="h-[18px] w-[18px]" />
          <span className={cn("hidden", screen === "chat" ? "md:inline" : "min-[360px]:inline")}>{t("trigger")}</span>
        </Button>
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-[90] bg-black/40" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-[91] max-h-[92dvh] w-[calc(100%-1.5rem)] max-w-md -translate-x-1/2 -translate-y-1/2 overflow-y-auto overscroll-contain rounded-2xl border border-border bg-popover p-5 text-popover-foreground shadow-xl sm:p-6">
          <FeedbackForm screen={screen} />
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

// This form lives inside the portal so closing discards the local draft.
// Only an explicit Send makes a request. Never read the work on the page.
function FeedbackForm({ screen }: { screen: FeedbackScreen }) {
  const t = useT("UiFeedback");
  const language = useLocaleMode();
  const student = screen === "lessons" || screen === "chat";
  const [rating, setRating] = useState<Rating | null>(null);
  const [topic, setTopic] = useState<Feedback["topic"]>(null);
  const [comment, setComment] = useState("");
  const [error, setError] = useState<SendError | null>(null);
  const [state, setState] = useState<"editing" | "sending" | "sent">("editing");
  const previous = useRef<{ key: string; body: string } | null>(null);
  const noteId = useId();
  const busy = state === "sending";

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!rating || state !== "editing") return;
    setError(null);
    setState("sending");
    try {
      const fields = { screen, rating, topic, language, ...(!student && { comment: comment.trim() }) };
      const key = JSON.stringify(fields);
      // Reuse the complete envelope after a lost response, even if the device rotated.
      if (previous.current?.key !== key) {
        const viewport = window.innerWidth < 768 ? "narrow" : "wide";
        previous.current = { key, body: JSON.stringify({ ...fields, viewport, requestId: uuid() }) };
      }
      const send = student ? fetchWithAuth : fetchWithTeacherAuth;
      const response = await send("/api/proxy/api/ui-feedback", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        referrerPolicy: "no-referrer",
        body: previous.current.body,
        signal: AbortSignal.timeout(15000),
      });
      if (response.status === 204) {
        setState("sent");
        return;
      }
      setError(response.status === 400 ? "privateError" : response.status === 429 ? "slowDown"
        : response.status === 401 ? "session" : "error");
    } catch {
      setError("error");
    }
    setState("editing");
  }

  if (state === "sent") {
    return (
      <div className="flex flex-col items-center gap-3 py-3 text-center" role="status">
        <CheckCircle2 className="h-9 w-9 text-emerald-700 dark:text-emerald-400" aria-hidden="true" />
        <Dialog.Title className="text-xl font-semibold">{t("thanks")}</Dialog.Title>
        <Dialog.Description className="text-sm text-muted-foreground">{t("received")}</Dialog.Description>
        <Dialog.Close asChild>
          <Button variant="primary" className="mt-2 min-w-32" autoFocus>{t("done")}</Button>
        </Dialog.Close>
      </div>
    );
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-5">
      <div className="flex items-start justify-between gap-3">
        <div>
          <Dialog.Description className="mb-1 text-sm font-medium text-muted-foreground">{t(screen)}</Dialog.Description>
          <Dialog.Title className="text-xl font-semibold tracking-tight">{t("title")}</Dialog.Title>
        </div>
        <Dialog.Close asChild>
          <Button size="icon" variant="ghost" aria-label={t("close")}>
            <X className="h-5 w-5" aria-hidden="true" />
          </Button>
        </Dialog.Close>
      </div>
      <fieldset disabled={busy} className="grid min-w-0 grid-cols-2 gap-2">
        <legend className="sr-only">{t("title")}</legend>
        {choices.map(({ value, icon: Icon }) => (
          <label key={value} className="flex cursor-pointer">
            <input
              type="radio" name="rating" value={value} checked={rating === value}
              onChange={() => setRating(value)} required className="peer sr-only"
            />
            <span className={cn(
              "relative flex min-h-16 w-full flex-col items-center justify-center gap-1 rounded-xl border border-border px-1 py-2 text-center text-sm font-medium hover:bg-muted peer-focus-visible:outline peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-ring",
              value === "good"
                ? "peer-checked:border-emerald-600 peer-checked:bg-emerald-50 peer-checked:text-emerald-900 dark:peer-checked:bg-emerald-950 dark:peer-checked:text-emerald-200"
                : "peer-checked:border-amber-600 peer-checked:bg-amber-50 peer-checked:text-amber-950 dark:peer-checked:bg-amber-950 dark:peer-checked:text-amber-200",
            )}>
              <Icon className="h-5 w-5" aria-hidden="true" />
              {rating === value && <Check className="absolute right-2 top-2 h-4 w-4" aria-hidden="true" />}
              {t(value)}
            </span>
          </label>
        ))}
      </fieldset>
      <fieldset disabled={busy} className="min-w-0">
        <legend className="mb-2 text-sm font-medium">
          {t("what")} <span className="text-xs font-normal text-muted-foreground">{t("optional")}</span>
        </legend>
        <div className="flex flex-wrap gap-1.5">
          {TOPICS.map((item) => (
            <Button
              key={item}
              size="sm"
              aria-pressed={topic === item}
              variant={topic === item ? "primary" : "secondary"}
              className="rounded-full"
              onClick={() => setTopic(topic === item ? null : item)}
            >
              {t(item)}
            </Button>
          ))}
        </div>
      </fieldset>
      {!student && (
        <div className="space-y-1.5">
          <div className="flex items-center justify-between gap-2">
            <label htmlFor={noteId} className="text-sm font-medium">
              {t("note")} <span className="text-xs font-normal text-muted-foreground">{t("optional")}</span>
            </label>
            <span className="text-xs tabular-nums text-muted-foreground">{comment.length}/500</span>
          </div>
          <textarea
            id={noteId} maxLength={500} rows={3} value={comment} disabled={busy}
            onChange={(event) => { setComment(event.target.value); setError(null); }}
            aria-describedby={noteId + "-privacy"}
            autoComplete="off"
            placeholder={t(!rating ? "placeholder" : rating === "good" ? "positiveHint" : "negativeHint")}
            className="block w-full resize-y rounded-lg border border-input bg-background px-3 py-2 text-base outline-none focus:ring-2 focus:ring-ring sm:text-sm"
          />
          <p id={noteId + "-privacy"} className="text-xs text-muted-foreground">{t("privacy")}</p>
        </div>
      )}
      <div className="space-y-3">
        <p className="text-xs leading-relaxed text-muted-foreground">{t(student ? "studentPrivacy" : "includes")}</p>
        {error && <p role="alert" className="text-sm text-destructive">{t(error)}</p>}
        <Button type="submit" className="h-11 w-full" variant="primary" disabled={!rating} pending={busy} pendingLabel={t("sending")}>
          {t("send")}
        </Button>
      </div>
    </form>
  );
}
