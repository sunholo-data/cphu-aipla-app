// 1.1.169 — deterministic readability scoring for student-facing instructions.
//
// TypeScript twin of `backend/analytics/readability.py` (1.1.171 M4). Pure,
// zero model calls, handles Danish (\u00e6\u00f8\u00e5) and English, strips Markdown and
// LaTeX, ignores numbers as words, and protects decimals / common abbreviations.

export const DEFAULT_LIX_MIN_WORDS = 40;
export const LIX_HARD_THRESHOLD = 45;
export const LONG_SENTENCE_WORDS = 25;

export interface ReadabilityStats {
  words: number;
  sentences: number;
  longWords: number;
  longestSentenceWords: number;
  lix: number | null;
}

const DISPLAY_EQ_RE = /\$\$[\s\S]*?\$\$/g;
const INLINE_MATH_RE = /(?<!\$)\$(?!\$)[^$\n]+?\$(?!\$)/g;
const CODE_FENCE_RE = /```[\s\S]*?```/g;
const INLINE_CODE_RE = /`[^`\n]+`/g;
const MD_LINK_RE = /\[([^\]]+)\]\([^)]+\)/g;
const MD_HEADING_RE = /^\s*#{1,6}\s+/gm;
const MD_LIST_ITEM_RE = /^\s*(?:[-*+]|\d+\.)\s+/gm;
const MD_EMPHASIS_RE = /[*_~]+/g;
const DECIMAL_RE = /(?<=\d)[.,](?=\d)/g;
const ABBREV_RE =
  /\b(?:f\.eks|bl\.a|dvs|osv|ca|kl|nr|mio|mia|e\.g|i\.e|etc|vs|dr|mr|mrs|ms)\./gi;
const WORD_RE = /[\p{L}]+(?:-[\p{L}]+)*/gu;
const SENTENCE_SPLIT_RE = /[.!?]+(?:\s+|$)|\n{2,}/;

function cleanText(raw: string): string {
  return (raw || "")
    .replace(DISPLAY_EQ_RE, "\n\n")
    .replace(CODE_FENCE_RE, " ")
    .replace(INLINE_MATH_RE, " ")
    .replace(INLINE_CODE_RE, " ")
    .replace(MD_LINK_RE, "$1")
    .replace(MD_HEADING_RE, "")
    .replace(MD_LIST_ITEM_RE, "")
    .replace(MD_EMPHASIS_RE, "")
    .trim();
}

function letterCount(word: string): number {
  let n = 0;
  for (const ch of word) {
    if (/\p{L}/u.test(ch)) n += 1;
  }
  return n;
}

/**
 * Score student-facing instruction text with Björnsson's LIX and sentence length.
 * `lix` is `null` when fewer than `minWords` words are present.
 */
export function scoreReadability(
  text: string,
  minWords = DEFAULT_LIX_MIN_WORDS,
): ReadabilityStats {
  const cleaned = cleanText(text);
  if (!cleaned) {
    return { words: 0, sentences: 0, longWords: 0, longestSentenceWords: 0, lix: null };
  }

  const safe = cleaned
    .replace(DECIMAL_RE, "")
    .replace(ABBREV_RE, (m) => m.replace(/\./g, ""));

  const chunks = safe
    .split(SENTENCE_SPLIT_RE)
    .map((s) => s.trim())
    .filter(Boolean);

  let words = 0;
  let sentences = 0;
  let longWords = 0;
  let longestSentenceWords = 0;

  for (const chunk of chunks) {
    const found = chunk.match(WORD_RE);
    if (!found || found.length === 0) continue;
    sentences += 1;
    words += found.length;
    if (found.length > longestSentenceWords) longestSentenceWords = found.length;
    for (const w of found) {
      if (letterCount(w) > 6) longWords += 1;
    }
  }

  const lix =
    words >= minWords && sentences > 0
      ? Math.round((words / sentences + (100 * longWords) / words) * 10) / 10
      : null;

  return { words, sentences, longWords, longestSentenceWords, lix };
}
