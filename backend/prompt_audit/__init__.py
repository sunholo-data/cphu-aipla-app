"""Prompt provenance recorder and deterministic contradiction rules (1.1.171 M1-M2).

Design: docs/design/aipla/v2.1.0-extension/tutor-prompt-coherence.md
"""

from __future__ import annotations

from prompt_audit.recorder import Fragment, record_fragment, recording_prompt
from prompt_audit.rules import ALL_RULES, PromptFacts, RuleFinding, audit_prompt

__all__ = [
    "ALL_RULES",
    "Fragment",
    "PromptFacts",
    "RuleFinding",
    "audit_prompt",
    "record_fragment",
    "recording_prompt",
]
