"""1.1.171 M1-M2 — prompt provenance recorder and deterministic contradiction rules.

One clean fixture passes every rule; one broken fixture per rule trips that
exact rule (and proves the rule actually fires).
"""

from __future__ import annotations

from prompt_audit import PromptFacts, audit_prompt, record_fragment, recording_prompt

CLEAN_PROMPT = (
    "You are a physics tutor helping students explore Bohr's model. "
    "Keep replies concise and supportive. Always respond in Danish."
)


def test_recorder_captures_fragments_only_when_active() -> None:
    # Outside context: no-op.
    record_fragment("outside", "ignored")

    with recording_prompt() as frags:
        record_fragment("skill", "Body text")
        record_fragment("empty", "")
        record_fragment("approach", "ESRU moves")

    assert [(f.source_id, f.text) for f in frags] == [
        ("skill", "Body text"),
        ("approach", "ESRU moves"),
    ]


def test_clean_fixture_passes_all_rules() -> None:
    assert audit_prompt(CLEAN_PROMPT, facts=PromptFacts(language="da")) == []


def test_notes_withheld_fires() -> None:
    findings = audit_prompt(
        CLEAN_PROMPT,
        facts=PromptFacts(tutor_notes="Let them explore", framework_id="esru"),
    )
    assert [f.rule_id for f in findings] == ["notes-withheld"]


def test_notes_and_approach_both_missing_fires() -> None:
    findings = audit_prompt(
        CLEAN_PROMPT,
        facts=PromptFacts(framework_id="esru", framework_rendered_empty=True),
    )
    assert [f.rule_id for f in findings] == ["notes-and-approach-both-missing"]


def test_register_vs_moves_fires() -> None:
    findings = audit_prompt(
        CLEAN_PROMPT,
        facts=PromptFacts(register="concise", ask_move_ratio=0.55),
    )
    assert [f.rule_id for f in findings] == ["register-vs-moves"]


def test_task_kind_fires() -> None:
    broken = (
        CLEAN_PROMPT
        + " Unlike a problem-set tutor, you are NOT working a numbered exercise. "
        + "Today's activity is not open-ended — the teacher has set it."
    )
    findings = audit_prompt(broken)
    assert [f.rule_id for f in findings] == ["task-kind"]


def test_language_follow_vs_fixed_fires() -> None:
    broken = (
        CLEAN_PROMPT
        + " Always match the student's language. Change language only if the student asks."
    )
    findings = audit_prompt(broken)
    assert [f.rule_id for f in findings] == ["language-follow-vs-fixed"]


def test_length_bounds_fires() -> None:
    broken = CLEAN_PROMPT + " Maximum 3 sentences per reply. Write 3-5 sentences with context."
    findings = audit_prompt(broken)
    assert [f.rule_id for f in findings] == ["length-bounds"]


def test_question_ending_fires() -> None:
    broken = (
        CLEAN_PROMPT
        + " Every response must end with a question. Do not end with a follow-up question."
    )
    findings = audit_prompt(broken)
    assert [f.rule_id for f in findings] == ["question-ending"]


def test_greet_topic_fires() -> None:
    broken = (
        CLEAN_PROMPT
        + " Ask what concept they want to explore. Do NOT ask what they would like to explore."
    )
    findings = audit_prompt(broken, facts=PromptFacts(is_greet_turn=True))
    assert [f.rule_id for f in findings] == ["greet-topic"]


def test_unsubstituted_placeholder_fires() -> None:
    broken = CLEAN_PROMPT + " Context: {teacher_focus}"
    findings = audit_prompt(broken)
    assert [f.rule_id for f in findings] == ["unsubstituted-placeholder"]


def test_decimal_comma_english_fires() -> None:
    broken = CLEAN_PROMPT + " Danish decimals use a comma (e.g. 9,82)."
    findings = audit_prompt(broken, facts=PromptFacts(language="en"))
    assert [f.rule_id for f in findings] == ["decimal-comma-english"]
