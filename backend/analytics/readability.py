"""Pure readability and reply-length metrics for tutor replies (1.1.171 M4 / 1.1.169).

Design:
  - docs/design/aipla/v2.1.0-extension/tutor-prompt-coherence.md (§4, M4)
  - docs/design/aipla/v2.1.0-extension/instruction-readability-hint.md

Zero model calls, deterministic, safe on Danish (``æøåÆØÅ``) and English.
Text handling:
  - Display equations (``$$...$$``) count as one sentence of zero words.
  - Inline LaTeX (``$...$``) and Markdown formatting are stripped.
  - Numbers (``9.82``, ``42``) are not counted as words and do not end sentences.
  - Common abbreviations (``f.eks.``, ``ca.``, ``bl.a.``, ``e.g.``, ``i.e.``) do
    not end sentences.
  - LIX (Björnsson, 1968) = ``words / sentences + 100 * long_words / words``,
    where a long word has > 6 letters. Returns ``None`` under 40 words (use
    ``pooled_lix`` across a session or arm for tutor replies).
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

#: Minimum words required for a meaningful LIX score (1.1.171 M4).
DEFAULT_LIX_MIN_WORDS = 40

_DISPLAY_EQ_RE = re.compile(r"\$\$[\s\S]*?\$\$")
_INLINE_MATH_RE = re.compile(r"(?<!\$)\$(?!\$)[^$\n]+?\$(?!\$)")
_CODE_FENCE_RE = re.compile(r"```[\s\S]*?```")
_INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_MD_HEADING_RE = re.compile(r"^\s*#{1,6}\s+", re.MULTILINE)
_MD_LIST_ITEM_RE = re.compile(r"^\s*(?:[-*+]|\d+\.)\s+", re.MULTILINE)
_MD_EMPHASIS_RE = re.compile(r"[*_~]+")
_DECIMAL_RE = re.compile(r"(?<=\d)[.,](?=\d)")
_ABBREV_RE = re.compile(
    r"\b(?:f\.eks|bl\.a|dvs|osv|ca|kl|nr|mio|mia|e\.g|i\.e|etc|vs|dr|mr|mrs|ms)\.",
    re.IGNORECASE,
)
_WORD_RE = re.compile(r"[^\W\d_]+(?:-[^\W\d_]+)*", re.UNICODE)
_SENTENCE_SPLIT_RE = re.compile(r"[.!?]+(?:\s+|$)|\n{2,}")


@dataclass(frozen=True)
class ReplyMetrics:
    words: int
    sentences: int
    longest_sentence_words: int
    long_words: int
    questions: int
    ends_with_question: bool
    list_items: int
    display_equations: int


def _letter_count(word: str) -> int:
    return sum(1 for ch in word if ch.isalpha())


def _clean_for_metrics(text: str) -> tuple[str, int, int]:
    """Strip Markdown/LaTeX and return ``(cleaned_text, list_items, display_equations)``."""
    raw = text or ""
    display_equations = len(_DISPLAY_EQ_RE.findall(raw))
    list_items = len(_MD_LIST_ITEM_RE.findall(raw))

    cleaned = _DISPLAY_EQ_RE.sub("\n\n", raw)
    cleaned = _CODE_FENCE_RE.sub(" ", cleaned)
    cleaned = _INLINE_MATH_RE.sub(" ", cleaned)
    cleaned = _INLINE_CODE_RE.sub(" ", cleaned)
    cleaned = _MD_LINK_RE.sub(r"\1", cleaned)
    cleaned = _MD_HEADING_RE.sub("", cleaned)
    cleaned = _MD_LIST_ITEM_RE.sub("", cleaned)
    cleaned = _MD_EMPHASIS_RE.sub("", cleaned)
    return cleaned.strip(), list_items, display_equations


def reply_metrics(text: str, language: str = "da") -> ReplyMetrics:
    """Compute deterministic length and structure metrics for one reply."""
    _ = language  # Reserved for future language-specific abbreviation tables.
    cleaned, list_items, display_equations = _clean_for_metrics(text)
    questions = cleaned.count("?")
    ends_with_question = cleaned.rstrip().endswith("?") if cleaned else False

    # Protect decimal numbers and common abbreviations before splitting sentences.
    safe = _DECIMAL_RE.sub("", cleaned)
    safe = _ABBREV_RE.sub(lambda m: m.group(0).replace(".", ""), safe)

    sentence_chunks = [s.strip() for s in _SENTENCE_SPLIT_RE.split(safe) if s.strip()]
    word_counts: list[int] = []
    total_words = 0
    long_words = 0

    for chunk in sentence_chunks:
        words = _WORD_RE.findall(chunk)
        if not words:
            continue
        word_counts.append(len(words))
        total_words += len(words)
        long_words += sum(1 for w in words if _letter_count(w) > 6)

    sentences = len(word_counts) + display_equations
    longest_sentence_words = max(word_counts) if word_counts else 0

    return ReplyMetrics(
        words=total_words,
        sentences=sentences,
        longest_sentence_words=longest_sentence_words,
        long_words=long_words,
        questions=questions,
        ends_with_question=ends_with_question,
        list_items=list_items,
        display_equations=display_equations,
    )


def lix(text: str, *, min_words: int = DEFAULT_LIX_MIN_WORDS) -> float | None:
    """Compute Björnsson's LIX readability score, or ``None`` if under ``min_words``."""
    m = reply_metrics(text)
    if m.words < min_words or m.sentences <= 0:
        return None
    score = (m.words / m.sentences) + (100.0 * m.long_words / m.words)
    return round(score, 1)


def pooled_lix(texts: Iterable[str], *, min_words: int = DEFAULT_LIX_MIN_WORDS) -> float | None:
    """Compute pooled LIX across a collection of replies (session or arm)."""
    total_words = 0
    total_sentences = 0
    total_long_words = 0
    for text in texts:
        m = reply_metrics(text)
        total_words += m.words
        total_sentences += m.sentences
        total_long_words += m.long_words
    if total_words < min_words or total_sentences <= 0:
        return None
    score = (total_words / total_sentences) + (100.0 * total_long_words / total_words)
    return round(score, 1)
