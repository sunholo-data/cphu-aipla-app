"""Deterministic prompt contradiction rules (1.1.171 M2).

Design: docs/design/aipla/v2.1.0-extension/tutor-prompt-coherence.md (§2)

Two kinds of rules:
  - Fact rules: inspect structured inputs (activity fields, resolved teaching)
    without composing a prompt.
  - Text rules: inspect a composed prompt string for contradictory directives.

Every rule is tested with one clean fixture that passes all rules and one
broken fixture that trips that exact rule (``tests/test_prompt_audit_rules.py``).
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal

RuleSeverity = Literal["error", "warning"]
RuleKind = Literal["fact", "text"]


@dataclass(frozen=True)
class PromptFacts:
    """Structured inputs available alongside a composed prompt."""

    tutor_notes: str = ""
    framework_id: str | None = None
    framework_rendered_empty: bool = False
    register: str | None = None
    ask_move_ratio: float | None = None  # share of framework moves that ask questions (0..1)
    language: str = "da"
    is_greet_turn: bool = False
    has_solution_element: bool = False


@dataclass(frozen=True)
class RuleFinding:
    rule_id: str
    kind: RuleKind
    severity: RuleSeverity
    message: str
    evidence: tuple[str, ...] = field(default_factory=tuple)
    teacher_fixable: bool = False


# ---------------------------------------------------------------------------
# Patterns
# ---------------------------------------------------------------------------

_NOT_NUMBERED_EXERCISE_RE = re.compile(
    r"NOT working a numbered exercise|no single right answer", re.IGNORECASE
)
_NOT_OPEN_ENDED_RE = re.compile(r"activity is not open-ended", re.IGNORECASE)

_MATCH_STUDENT_LANG_RE = re.compile(
    r"match the student'?s language|respond in the language the student uses", re.IGNORECASE
)
_FIXED_LANG_DIRECTIVE_RE = re.compile(
    r"change language only if the student|always respond in (?:Danish|English)|language directive",
    re.IGNORECASE,
)

_MAX_3_SENTENCES_RE = re.compile(r"maximum\s+3\s+sentences|at most\s+3\s+sentences", re.IGNORECASE)
_LONGER_REPLY_LICENSE_RE = re.compile(
    r"3\s*[\u2013-]\s*5\s+sentences|two or three sentences[^.\n]*example[^.\n]*question",
    re.IGNORECASE,
)

_MUST_END_QUESTION_RE = re.compile(r"must end with a question|always end with a question", re.IGNORECASE)
_NO_FOLLOWUP_QUESTION_RE = re.compile(
    r"do not end with a follow-up question|don'?t end with a follow-up question",
    re.IGNORECASE,
)

_ASK_WHAT_TO_EXPLORE_RE = re.compile(r"ask what concept[^.\n]*explore", re.IGNORECASE)
_DO_NOT_ASK_WHAT_TO_EXPLORE_RE = re.compile(
    r"do NOT ask[^.\n]*what they would like to explore", re.IGNORECASE
)

_PLACEHOLDER_RE = re.compile(r"\{[a-z][a-z0-9_]{2,}\}")
_DANISH_DECIMAL_COMMA_RE = re.compile(r"Danish decimals use a comma", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Fact rules
# ---------------------------------------------------------------------------


def rule_notes_withheld(_prompt: str, facts: PromptFacts) -> RuleFinding | None:
    if (facts.tutor_notes or "").strip() and facts.framework_id:
        return RuleFinding(
            rule_id="notes-withheld",
            kind="fact",
            severity="warning",
            message=(
                f"Tutor notes are non-empty, but approach '{facts.framework_id}' is active "
                "so tutor notes are withheld by 1.1.141 precedence."
            ),
            evidence=("activities.tutorNotes", f"framework={facts.framework_id}"),
            teacher_fixable=True,
        )
    return None


def rule_notes_and_approach_both_missing(_prompt: str, facts: PromptFacts) -> RuleFinding | None:
    if facts.framework_id and facts.framework_rendered_empty:
        return RuleFinding(
            rule_id="notes-and-approach-both-missing",
            kind="fact",
            severity="error",
            message=(
                f"Approach '{facts.framework_id}' resolved (withholding tutor notes) "
                "but rendered empty instructions."
            ),
            evidence=(f"framework={facts.framework_id}", "rendered_empty=True"),
        )
    return None


def rule_register_vs_moves(_prompt: str, facts: PromptFacts) -> RuleFinding | None:
    if (
        facts.register in ("concise", "warm")
        and facts.ask_move_ratio is not None
        and facts.ask_move_ratio >= 0.4
    ):
        return RuleFinding(
            rule_id="register-vs-moves",
            kind="fact",
            severity="warning",
            message=(
                f"Register '{facts.register}' conflicts with an ask-heavy approach "
                f"({facts.ask_move_ratio:.0%} ask moves)."
            ),
            evidence=(f"register={facts.register}", f"ask_move_ratio={facts.ask_move_ratio:.2f}"),
        )
    return None


# ---------------------------------------------------------------------------
# Text rules
# ---------------------------------------------------------------------------


def rule_task_kind(prompt: str, facts: PromptFacts) -> RuleFinding | None:
    not_ex = _NOT_NUMBERED_EXERCISE_RE.search(prompt)
    not_open = _NOT_OPEN_ENDED_RE.search(prompt)
    if not_ex and not_open:
        return RuleFinding(
            rule_id="task-kind",
            kind="text",
            severity="warning",
            message="Prompt tells the tutor both 'not a numbered exercise' and 'not open-ended'.",
            evidence=(not_ex.group(0), not_open.group(0)),
        )
    if not_ex and facts.has_solution_element:
        return RuleFinding(
            rule_id="task-kind",
            kind="text",
            severity="warning",
            message="Prompt says 'not a numbered exercise' on an activity with a solution element.",
            evidence=(not_ex.group(0), "has_solution_element=True"),
            teacher_fixable=True,
        )
    return None


def rule_language_follow_vs_fixed(prompt: str, _facts: PromptFacts) -> RuleFinding | None:
    follow = _MATCH_STUDENT_LANG_RE.search(prompt)
    fixed = _FIXED_LANG_DIRECTIVE_RE.search(prompt)
    if follow and fixed:
        return RuleFinding(
            rule_id="language-follow-vs-fixed",
            kind="text",
            severity="error",
            message="Prompt tells the tutor both to match the student's language and to keep a fixed language.",
            evidence=(follow.group(0), fixed.group(0)),
        )
    return None


def rule_length_bounds(prompt: str, _facts: PromptFacts) -> RuleFinding | None:
    max3 = _MAX_3_SENTENCES_RE.search(prompt)
    longer = _LONGER_REPLY_LICENSE_RE.search(prompt)
    if max3 and longer:
        return RuleFinding(
            rule_id="length-bounds",
            kind="text",
            severity="warning",
            message="Prompt states conflicting reply-length rules.",
            evidence=(max3.group(0), longer.group(0)),
        )
    return None


def rule_question_ending(prompt: str, _facts: PromptFacts) -> RuleFinding | None:
    must_q = _MUST_END_QUESTION_RE.search(prompt)
    no_q = _NO_FOLLOWUP_QUESTION_RE.search(prompt)
    if must_q and no_q:
        return RuleFinding(
            rule_id="question-ending",
            kind="text",
            severity="error",
            message="Prompt says both 'must end with a question' and 'do not end with a follow-up question'.",
            evidence=(must_q.group(0), no_q.group(0)),
        )
    return None


def rule_greet_topic(prompt: str, facts: PromptFacts) -> RuleFinding | None:
    if not facts.is_greet_turn:
        return None
    ask = _ASK_WHAT_TO_EXPLORE_RE.search(prompt)
    dont = _DO_NOT_ASK_WHAT_TO_EXPLORE_RE.search(prompt)
    if ask and dont:
        return RuleFinding(
            rule_id="greet-topic",
            kind="text",
            severity="warning",
            message="Greet prompt tells the tutor both to ask what concept to explore and NOT to ask.",
            evidence=(ask.group(0), dont.group(0)),
        )
    return None


def rule_unsubstituted_placeholder(prompt: str, _facts: PromptFacts) -> RuleFinding | None:
    matches = sorted(set(_PLACEHOLDER_RE.findall(prompt)))
    if matches:
        return RuleFinding(
            rule_id="unsubstituted-placeholder",
            kind="text",
            severity="error",
            message=f"Final prompt contains unsubstituted placeholder(s): {', '.join(matches)}.",
            evidence=tuple(matches[:8]),
        )
    return None


def rule_decimal_comma_english(prompt: str, facts: PromptFacts) -> RuleFinding | None:
    if (facts.language or "").lower().startswith("en"):
        m = _DANISH_DECIMAL_COMMA_RE.search(prompt)
        if m:
            return RuleFinding(
                rule_id="decimal-comma-english",
                kind="text",
                severity="warning",
                message="English activity prompt includes Danish decimal-comma house-style rule.",
                evidence=(f"language={facts.language}", m.group(0)),
            )
    return None


RuleFn = Callable[[str, PromptFacts], RuleFinding | None]

ALL_RULES: tuple[RuleFn, ...] = (
    rule_notes_withheld,
    rule_notes_and_approach_both_missing,
    rule_register_vs_moves,
    rule_task_kind,
    rule_language_follow_vs_fixed,
    rule_length_bounds,
    rule_question_ending,
    rule_greet_topic,
    rule_unsubstituted_placeholder,
    rule_decimal_comma_english,
)


def audit_prompt(prompt: str, *, facts: PromptFacts | None = None) -> list[RuleFinding]:
    """Run all deterministic contradiction rules against ``prompt`` and ``facts``."""
    f = facts or PromptFacts()
    findings: list[RuleFinding] = []
    for rule in ALL_RULES:
        finding = rule(prompt, f)
        if finding is not None:
            findings.append(finding)
    return findings
