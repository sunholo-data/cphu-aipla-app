"""1.1.162 M1 + M2 — InterjectionPolicy validation and turn-trigger classification."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from db.models.teaching_framework import (
    GroupTalkTrigger,
    IdleTrigger,
    InterjectionPolicy,
    InterjectionTriggers,
    SimEventsTrigger,
    TeachingFramework,
)
from observability.chat_log import classify_turn_trigger


def _base_framework(**overrides) -> dict:
    base = {
        "id": "test-fw",
        "label": "Test Framework",
        "layer": "tp_cycle",
        "status": "placeholder",
        "source": "yaml",
        "setting": "one_to_one",
    }
    base.update(overrides)
    return base


def test_interjection_policy_defaults_and_empty_triggers_allowed() -> None:
    fw = TeachingFramework(**_base_framework(interjection=InterjectionPolicy()))
    assert fw.interjection is not None
    assert fw.interjection.min_spacing_seconds == 90
    assert fw.interjection.triggers.sim_events is None


def test_interjection_policy_enforces_floors() -> None:
    with pytest.raises(ValidationError):
        InterjectionPolicy(min_spacing_seconds=10)
    with pytest.raises(ValidationError):
        IdleTrigger(after_seconds=60)


def test_interjection_group_talk_refused_on_one_to_one_approach() -> None:
    policy = InterjectionPolicy(
        triggers=InterjectionTriggers(
            group_talk=GroupTalkTrigger(when="A claim stated without evidence."),
        )
    )
    with pytest.raises(ValidationError, match="group_talk"):
        TeachingFramework(**_base_framework(setting="one_to_one", interjection=policy))

    # Allowed when setting == "group_talk".
    fw = TeachingFramework(**_base_framework(setting="group_talk", interjection=policy))
    assert fw.interjection is not None
    assert fw.interjection.triggers.group_talk is not None


def test_interjection_sim_events_validates_kinds() -> None:
    policy = InterjectionPolicy(
        triggers=InterjectionTriggers(
            sim_events=SimEventsTrigger(kinds=["completion", "measurement_commit"]),
        )
    )
    assert policy.triggers.sim_events is not None
    assert policy.triggers.sim_events.kinds == ["completion", "measurement_commit"]

    with pytest.raises(ValidationError):
        SimEventsTrigger(kinds=["unknown_kind"])  # type: ignore[list-item]


def test_classify_turn_trigger() -> None:
    assert classify_turn_trigger("Hvad sker der med spændingen?") == "student"
    assert classify_turn_trigger("[session_start]") == "greet"
    assert classify_turn_trigger("[event_reactive:completion]") == "sim_event"
    assert classify_turn_trigger("[event_reactive:measurement_commit]") == "sim_event"
    assert classify_turn_trigger("[event_reactive:workbench_commit]") == "workbench"
    assert classify_turn_trigger("[event_reactive:idle]") == "idle"
    assert classify_turn_trigger("[event_reactive:stuck]") == "stuck"
    assert classify_turn_trigger("[event_reactive:group_talk]") == "group_talk"
