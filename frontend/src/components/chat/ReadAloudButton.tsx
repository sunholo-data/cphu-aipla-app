"use client";

/**
 * ReadAloudButton — browser-native TTS button for tutor messages.
 *
 * Sprint 1.H-TTS (proactive-tutor design Part 1). Each tutor turn in
 * the chat renders one of these next to the timestamp. Click to have
 * the OS speak the message text via Web Speech API
 * (`window.speechSynthesis`); click again to cancel.
 *
 * Why browser TTS and not Gemini Live / ADK LiveRunner:
 *  - Zero backend changes (LiveRunner is a stub at backend/adk/live_agent.py)
 *  - No streaming complexity — the message is already fully rendered
 *  - No per-turn token cost
 *  - Works offline / with intermittent network
 *  - W3C standard, broad browser support (incl. mobile Safari)
 *
 * Tradeoffs:
 *  - Voice quality varies by OS (macOS Danish voice is excellent;
 *    Linux Danish coverage is patchier; Chrome OS uses Google voices).
 *  - No live streaming (audio plays after text fully renders — fine
 *    for tutor turns that arrive complete via AG-UI).
 *
 * If we ever need conversational voice in / voice out, that's the
 * separate Gemini Live sprint (audio-capture-and-tts.md Part 2 +
 * a future LiveRunner enablement).
 */

import { Volume2, VolumeX } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useT } from "@/i18n";
import { fetchWithAuth } from "@/lib/apiClient";
import { rulesForLang } from "@/lib/voice-pronunciation";
import { stripCitationMarkers } from "@/lib/citationMarkers";

interface ReadAloudButtonProps {
  /** Text to speak. Stripped of markdown / HTML before utterance. */
  text: string;
  /** BCP-47 language tag (e.g. "da", "en"). Defaults to "en". */
  lang?: string;
  /** Voice provider. `"browser"` (default) uses window.speechSynthesis.
   * `"gcp_wavenet"`, `"gcp_neural2"`, etc. POST to /api/voice/tts/synthesize
   * and play the returned audio blob. From useVoiceConfig in
   * MessageBubble. */
  provider?: string;
  /** Optional provider-specific voice name (e.g. `"da-DK-Wavenet-A"`).
   * Only used when provider is a non-browser tier. */
  voice?: string | null;
  /** Optional skill id passed through to the synthesize endpoint so
   * server-side cost spans tag the right skill. */
  skillId?: string;
  /** Optional activity id (1.1.63 M4). /synthesize re-resolves the voice
   * server-side, so it needs the same activity /config was asked about —
   * otherwise the advertised voice and the spoken one disagree. */
  activityId?: string | null;
  /** Optional className to control sizing / colour from the parent. */
  className?: string;
  /** 1.1.11 auto-read: when true, the button auto-fires once on mount.
   * Used by MessageBubble when the student has the auto-read toggle on,
   * so the assistant turn is spoken automatically. */
  autoSpeakOnMount?: boolean;
}

function isSpeechSynthesisAvailable(): boolean {
  if (typeof window === "undefined") return false;
  // mobile Safari has the property but speak() may no-op without a
  // user gesture; we ship the button anyway and let the gesture work.
  // Check the value (not just the property's existence) — tests stub
  // `window.speechSynthesis = undefined` to simulate older browsers.
  return (
    Boolean((window as Window & { speechSynthesis?: unknown }).speechSynthesis) &&
    typeof window.SpeechSynthesisUtterance !== "undefined"
  );
}

/** Module-level "have we already auto-read this text" tracker.
 *
 *  Each entry is the final text of an assistant turn that the auto-read
 *  has already attempted (or completed). Lives outside any React tree,
 *  so it survives MessageBubble unmount/remount cycles. The previous
 *  per-instance useRef guard didn't survive remounts (which happen when
 *  a new assistant message arrives and the list re-renders), so the
 *  "previous turn replays during Thinking" bug kept reappearing.
 *
 *  Bounded to MAX_MARKERS entries with simple FIFO eviction so a long
 *  conversation doesn't grow the Set unboundedly. 200 is comfortably
 *  more than any single chat session's distinct messages.
 */
const SPOKEN_MARKERS = new Set<string>();
const MAX_MARKERS = 200;

function tryMarkSpoken(text: string): boolean {
  if (SPOKEN_MARKERS.has(text)) return false;
  SPOKEN_MARKERS.add(text);
  if (SPOKEN_MARKERS.size > MAX_MARKERS) {
    const first = SPOKEN_MARKERS.values().next().value;
    if (first !== undefined) SPOKEN_MARKERS.delete(first);
  }
  return true;
}

/** Apply pronunciation rules for the given language.
 *
 *  Rules live in `frontend/src/lib/voice-pronunciation/` per 1.1.14 —
 *  one file per language plus a shared common-rules file. Editing the
 *  list happens there, not here. The DA/EN parity guard runs at
 *  module-init in `voice-pronunciation/index.ts`, so the build fails
 *  before runtime if a rule pair drifts.
 */
function applyUnitRules(text: string, lang: string): string {
  let out = text;
  for (const rule of rulesForLang(lang)) {
    out = out.replace(new RegExp(rule.pattern, "g"), rule.replacement);
  }
  return out;
}

/** Convert inline LaTeX math (`$...$`) into speakable plain text so TTS never
 *  reads raw macros/braces aloud (`$100\,000$` → `100000`, `$0\,\text{s}$` →
 *  `0 s`, `$-0{,}005x$` → `-0,005x`). */
function cleanInlineLatex(expr: string): string {
  return expr
    // Thousands thin-space between digits: `100\,000` -> `100000`
    .replace(/(\d)\\,(\d)/g, "$1$2")
    // Remaining LaTeX spacing macros (`\,`, `\;`, `\:`, `\!`, `\ `)
    .replace(/\\[,;:! ]/g, " ")
    // Danish decimal comma in math mode: `-0{,}005` -> `-0,005`
    .replace(/\{,\}/g, ",")
    // Simple fractions: `\frac{a}{b}` -> `a / b`
    .replace(/\\frac\{([^{}]+)\}\{([^{}]+)\}/g, "$1 / $2")
    // Text/unit wrappers: `\text{s}`, `\mathrm{kg}` -> `s`, `kg`
    .replace(/\\(?:text|mathrm|mathbf|mathit|operatorname)\{([^{}]+)\}/g, "$1")
    // Common math operator macros -> Unicode symbols handled by applyUnitRules
    .replace(/\\(?:cdot|times)\b/g, " × ")
    .replace(/\\pm\b/g, " ± ")
    .replace(/\\approx\b/g, " ≈ ")
    .replace(/\\neq\b/g, " ≠ ")
    .replace(/\\leq?\b/g, " ≤ ")
    .replace(/\\geq?\b/g, " ≥ ")
    .replace(/\\(?:left|right)\b/g, "")
    // Strip any remaining LaTeX command names & braces
    .replace(/\\[a-zA-Z]+/g, " ")
    .replace(/[{}]/g, "");
}

/** Map short BCP-47 tags to full region tags for Web Speech (`da` -> `da-DK`)
 *  and pick an explicit matching browser voice when available so OSes without
 *  a default match don't silently fall back to Norwegian (`nb-NO`). */
const BROWSER_LANG_DEFAULTS: Record<string, string> = {
  da: "da-DK",
  en: "en-US",
  sv: "sv-SE",
  no: "nb-NO",
  de: "de-DE",
  fr: "fr-FR",
};

function normalizeBrowserLang(lang: string): string {
  const lower = lang.trim().toLowerCase();
  return BROWSER_LANG_DEFAULTS[lower] ?? lang;
}

function pickBrowserVoice(fullLang: string): SpeechSynthesisVoice | null {
  if (typeof window === "undefined") return null;
  const voices = window.speechSynthesis?.getVoices?.();
  if (!voices || voices.length === 0) return null;
  const target = fullLang.toLowerCase();
  const prefix = target.split("-")[0];
  return (
    voices.find((v) => v.lang.toLowerCase() === target) ??
    voices.find((v) => v.lang.toLowerCase().startsWith(`${prefix}-`) || v.lang.toLowerCase() === prefix) ??
    null
  );
}

/** Strip markdown / LaTeX / emoji so the TTS engine doesn't read raw
 *  syntax aloud ("**bold**" → "star star bold star star", $$ x = 5 $$
 *  → "dollar dollar x equals five dollar dollar", "👇" → "down finger").
 *
 *  Also substitutes common physics units + math symbols (m/s², 9,82,
 *  ²/³, ±, etc.) into spelled-out language-appropriate text so Cloud
 *  TTS produces natural-sounding physics narration instead of letter-
 *  by-letter spelling.
 *
 *  Aggressive enough to fix the demo bugs the teacher saw; conservative
 *  enough to keep math VALUES readable.
 */
function plainTextForSpeech(text: string, lang: string = "en"): string {
  // 0. Vertex RAG chunk labels (1.1.122) — TTS was reading them aloud.
  const stripped = stripCitationMarkers(text)
    // 1. Block LaTeX: $$...$$ and \[ ... \]
    .replace(/\$\$[\s\S]*?\$\$/g, " ")
    .replace(/\\\[[\s\S]*?\\\]/g, " ")
    // 2. Inline LaTeX: $...$ (strip delimiters + macros so TTS never reads `\text`, `\,`, `{,}`)
    .replace(/\$([^$\n]+)\$/g, (_, inner: string) => ` ${cleanInlineLatex(inner)} `)
    // 3. Code fences (```lang\n...\n```)
    .replace(/```[\s\S]*?```/g, " ")
    // 4. Inline markdown decoration
    .replace(/\*\*([^*]+)\*\*/g, "$1") // **bold**
    .replace(/__([^_]+)__/g, "$1") // __bold__
    .replace(/\*([^*]+)\*/g, "$1") // *italic*
    .replace(/_([^_]+)_/g, "$1") // _italic_
    .replace(/`([^`]+)`/g, "$1") // `code`
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1") // [link](url)
    // 5. Headings + list bullets at start of line
    .replace(/^#+\s+/gm, "")
    .replace(/^\s*[-*+]\s+/gm, "")
    .replace(/^\s*\d+\.\s+/gm, "")
    // 6. Block-quote markers + horizontal rules
    .replace(/^>\s?/gm, "")
    .replace(/^-{3,}|_{3,}|\*{3,}$/gm, "")
    // 7. Emoji + dingbats + arrows. Cloud TTS reads "👇" as "down
    //    pointing backhand index". Stripping the common pictographic
    //    BMP-supplementary planes catches almost all of them.
    .replace(/[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}\u{2190}-\u{21FF}\u{2300}-\u{23FF}]/gu, " ");

  // 8. Unit + math symbol substitutions (language-aware).
  const spoken = applyUnitRules(stripped, lang);

  // 9. Collapse whitespace.
  return spoken.replace(/\s+/g, " ").trim();
}

/** Detect the text's language from content so we don't read Danish
 *  prose with English phonemes (or vice versa).
 *
 *  Strategy:
 *  - If the text contains Danish-only chars (æøåÆØÅ), it's Danish.
 *  - Otherwise we trust the caller's `lang` prop (skill default or
 *    class override). This is conservative — we'd rather over-trust
 *    the skill than guess wrong on a short prompt.
 *
 *  Returns the BCP-47 short tag ("da" / "en") to use for synthesis.
 */
function detectLangForSpeech(text: string, fallback: string): string {
  if (/[æøåÆØÅ]/.test(text)) return "da";
  return fallback;
}

/** Minimum gap between two STARTS. Presses closer than this are a drum roll,
 *  not two decisions. Applies to starting only — stopping is always immediate,
 *  because a person pressing again to silence it must be obeyed at once and
 *  stopping costs nothing. */
const MIN_START_INTERVAL_MS = 300;

export function ReadAloudButton({
  text,
  lang = "en",
  provider = "browser",
  voice = null,
  skillId,
  activityId = null,
  className,
  autoSpeakOnMount = false,
}: ReadAloudButtonProps) {
  const t = useT("ReadAloudButton");
  const useGCP = provider !== "browser";
  // We only need Web Speech availability for the browser-native path.
  // GCP path uses the standard Audio() element which is universally
  // available on every browser we ship to.
  const [available] = useState<boolean>(() => (useGCP ? true : isSpeechSynthesisAvailable()));
  const [isSpeaking, setIsSpeaking] = useState<boolean>(false);
  const utteranceRef = useRef<SpeechSynthesisUtterance | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const audioUrlRef = useRef<string | null>(null);
  // 2026-06-05 bug fix: in-flight synthesize fetches need to be abortable
  // so a voice.cancel mid-fetch actually stops the audio that would
  // play when the fetch resolves. Without this, setting changes during
  // streaming auto-reads produced a "previous turn replays" effect —
  // the cancel landed before audioRef was populated, so stopAll() had
  // nothing to stop; the fetch resolved later and Audio.play() ran.
  const fetchAbortRef = useRef<AbortController | null>(null);
  // 2026-08-25 (M's 17 Aug notes: "hammering the voice button needs to
  // debounce"). `isSpeaking` CANNOT guard the Cloud TTS path: it is only set
  // true after `await fetchWithAuth(...)` resolves, so every click landing in
  // that window reads it as false and fires another synthesize POST. Cloud TTS
  // is billed per synthesis and metered into `aipla_voice_cost`, so a student
  // drumming the button spends real money and then hears the line several
  // times over. A ref, not state: the guard has to be readable synchronously
  // within the same click, and a state update is not.
  const synthesizeInFlightRef = useRef<boolean>(false);
  // Timestamp of the last accepted START — see MIN_START_INTERVAL_MS.
  const lastStartAtRef = useRef<number>(0);

  // Always cancel any in-flight utterance / audio when the component
  // unmounts — otherwise navigating away mid-speech leaves the OS still
  // talking or the audio element leaks the blob URL.
  useEffect(() => {
    return () => {
      if (typeof window !== "undefined" && "speechSynthesis" in window) {
        try {
          window.speechSynthesis.cancel();
        } catch {
          // No-op: some browsers throw if there's nothing to cancel.
        }
      }
      if (audioRef.current) {
        audioRef.current.pause();
        audioRef.current = null;
      }
      if (audioUrlRef.current) {
        URL.revokeObjectURL(audioUrlRef.current);
        audioUrlRef.current = null;
      }
    };
  }, []);

  // 1.1.11 — listen for the global voice.cancel event so barge-in
  // (typing, dictating, auto-read toggle off) stops in-flight audio.
  // See useAutoReadAloud for the dispatch sites.
  useEffect(() => {
    if (typeof window === "undefined") return;
    function onCancel() {
      try {
        window.speechSynthesis?.cancel();
      } catch {
        // Ignore.
      }
      if (audioRef.current) {
        audioRef.current.pause();
        audioRef.current = null;
      }
      if (audioUrlRef.current) {
        URL.revokeObjectURL(audioUrlRef.current);
        audioUrlRef.current = null;
      }
      utteranceRef.current = null;
      setIsSpeaking(false);
    }
    window.addEventListener("aipla:voice.cancel", onCancel);
    return () => window.removeEventListener("aipla:voice.cancel", onCancel);
  }, []);

  // 1.1.11 auto-read: when the parent flips this prop on (typically
  // because a new assistant message arrived AND the auto-read toggle is
  // on), fire the click once. Placed BEFORE the early return below so
  // the hook ordering stays stable (react-hooks/rules-of-hooks).
  //
  // Important: we deliberately do NOT include `lang` or `voice` in the
  // dep array. Changing the read-aloud language mid-conversation
  // should NOT re-speak the current message in the new language —
  // only the NEXT message uses the new lang. The LangToggle dispatches
  // a voice.cancel event to stop any in-flight playback when switched.
  //
  // 2026-06-05 hardening (`SPOKEN_MARKERS` module-level Set):
  // Each unique text auto-reads at most ONCE per page session — even
  // across MessageBubble unmount/remount cycles. Previous attempt
  // used a per-instance useRef which got reset every time React
  // remounted the bubble (which happens when a new assistant message
  // arrives and the list re-renders, key changes between temp + final
  // message ids, etc.). The module-level Set persists across remounts.
  //
  // Debounce: streaming messages incrementally update `text` (token by
  // token). Without a delay, the FIRST token kicks off auto-read with
  // a partial sentence; the rest of the stream never gets spoken. The
  // 600ms debounce waits for streaming to settle before reading the
  // final text exactly once.
  useEffect(() => {
    if (!autoSpeakOnMount || !available || isSpeaking) return;
    if (SPOKEN_MARKERS.has(text)) return; // skip the timer entirely if already spoken
    const timer = setTimeout(() => {
      if (!tryMarkSpoken(text)) return; // someone else won the race
      handleClick();
    }, 600);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoSpeakOnMount, text]);

  if (!available) {
    return null;
  }

  function stopAll() {
    try {
      window.speechSynthesis?.cancel();
    } catch {
      // Ignore.
    }
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current = null;
    }
    if (audioUrlRef.current) {
      URL.revokeObjectURL(audioUrlRef.current);
      audioUrlRef.current = null;
    }
    if (fetchAbortRef.current) {
      // Abort any in-flight synthesize fetch so a "cancelled" turn
      // doesn't start playing after the cancel lands. The catch block
      // in speakViaGCP swallows the AbortError silently.
      fetchAbortRef.current.abort();
      fetchAbortRef.current = null;
    }
    utteranceRef.current = null;
    synthesizeInFlightRef.current = false;
    setIsSpeaking(false);
  }

  function speakWithBrowser(cleanText: string, detectedLang: string) {
    const fullLang = normalizeBrowserLang(detectedLang);
    const utt = new SpeechSynthesisUtterance(cleanText);
    utt.lang = fullLang;
    const matchedVoice = pickBrowserVoice(fullLang);
    if (matchedVoice) utt.voice = matchedVoice;
    utt.rate = 0.85;
    utt.onend = stopAll;
    utt.onerror = stopAll;
    utteranceRef.current = utt;
    window.speechSynthesis.speak(utt);
    setIsSpeaking(true);
  }

  async function speakViaGCP(): Promise<void> {
    const cleanText = plainTextForSpeech(text, lang);
    // Auto-detect language from the actual text — if the tutor responded
    // in Danish but the caller passed lang="en" (because the class is
    // English-default), reading Danish prose with English phonemes
    // sounds hilarious + broken. Detection overrides the caller's lang
    // when the text is clearly Danish.
    const detectedLang = detectLangForSpeech(cleanText, lang);
    const controller = new AbortController();
    fetchAbortRef.current = controller;
    try {
      const res = await fetchWithAuth("/api/proxy/api/voice/tts/synthesize", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          text: cleanText,
          lang: detectedLang,
          voice,
          skillId,
          activityId,
        }),
        signal: controller.signal,
      });
      if (!res.ok) throw new Error(`synthesize ${res.status}`);
      // If stopAll fired during the fetch, controller.signal.aborted is
      // true. Skip starting playback so the cancelled turn doesn't
      // suddenly begin reading after the cancel landed.
      if (controller.signal.aborted) return;
      const contentType = res.headers.get("content-type") ?? "";
      if (contentType.startsWith("application/json")) {
        // Server signalled "use browser" — fall through.
        speakWithBrowser(cleanText, detectedLang);
        return;
      }
      const blob = await res.blob();
      // Re-check after the blob() await too — same race window.
      if (controller.signal.aborted) return;
      const url = URL.createObjectURL(blob);
      audioUrlRef.current = url;
      const audio = new Audio(url);
      audioRef.current = audio;
      audio.onended = stopAll;
      audio.onerror = stopAll;
      await audio.play();
      setIsSpeaking(true);
    } catch (err) {
      // AbortError from controller.abort() is the success path here —
      // the user cancelled mid-fetch, nothing more to do.
      if (err instanceof Error && err.name === "AbortError") return;
      // Synthesize failed — degrade to browser-native so the user
      // still hears something.
      try {
        speakWithBrowser(cleanText, detectedLang);
      } catch {
        stopAll();
      }
    } finally {
      // Clear the abort handle whichever path we took so stopAll
      // doesn't try to abort a controller from a previous call.
      if (fetchAbortRef.current === controller) {
        fetchAbortRef.current = null;
      }
      synthesizeInFlightRef.current = false;
    }
  }

  function handleClick() {
    // A synthesize already in flight counts as "speaking" for this click: a
    // second press means stop, exactly as it does once audio is playing.
    // STOPPING IS NEVER DEBOUNCED — a person pressing again to shut it up must
    // be obeyed immediately, and stopping costs nothing.
    if (isSpeaking || synthesizeInFlightRef.current) {
      stopAll();
      return;
    }
    // Only STARTING is rate-limited, because only starting is expensive. This
    // is a play/stop toggle, so a drum roll alternates start/stop/start/stop
    // and every other press would buy another billed synthesis; the in-flight
    // ref alone took eight presses down to four, not one.
    const now = Date.now();
    if (now - lastStartAtRef.current < MIN_START_INTERVAL_MS) {
      return;
    }
    lastStartAtRef.current = now;
    // Barge-in: cancel any other ReadAloudButton currently speaking
    // before we start, so two bubbles can't overlap. Each instance's
    // voice.cancel listener does the actual stop work; we just fire the
    // event. The dispatch is synchronous so by the time we fall through
    // to speakViaGCP / speechSynthesis.speak, the other instance's
    // audio is already paused and its blob URL revoked.
    if (typeof window !== "undefined") {
      window.dispatchEvent(new CustomEvent("aipla:voice.cancel"));
    }
    if (useGCP) {
      synthesizeInFlightRef.current = true;
      void speakViaGCP();
      return;
    }
    const cleanText = plainTextForSpeech(text, lang);
    const detectedLang = detectLangForSpeech(cleanText, lang);
    try {
      speakWithBrowser(cleanText, detectedLang);
    } catch {
      stopAll();
    }
  }

  const label = isSpeaking ? t("stop") : t("read");
  const Icon = isSpeaking ? VolumeX : Volume2;
  return (
    <button
      type="button"
      onClick={handleClick}
      aria-label={label}
      title={label}
      className={
        className ??
        "inline-flex h-6 w-6 items-center justify-center rounded text-muted-foreground hover:bg-accent hover:text-foreground"
      }
    >
      <Icon className="h-3.5 w-3.5" aria-hidden="true" />
    </button>
  );
}
