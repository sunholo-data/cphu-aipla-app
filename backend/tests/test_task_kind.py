"""1.1.168 M1 — task_kind field and prompt block tests."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace

from adk.task_kind import build_task_kind_block
from db.models.activity_config import ActivityConfig


def test_unset_task_kind_is_empty_passthrough() -> None:
    assert build_task_kind_block(None) == ""
    assert build_task_kind_block(SimpleNamespace(task_kind=None)) == ""
    cfg = ActivityConfig(
        activityId="act-1",
        classId="cls-1",
        teacherUid="t1",
        updatedAt=datetime.now(UTC),
    )
    assert cfg.task_kind is None
    assert build_task_kind_block(cfg) == ""


def test_explore_and_solve_blocks_are_distinct() -> None:
    explore = build_task_kind_block(SimpleNamespace(task_kind="explore"))
    solve = build_task_kind_block(SimpleNamespace(task_kind="solve"))
    assert "Exploration" in explore
    assert "not a numerical exercise" in explore
    assert "Problem to solve" in solve
    assert "concrete result" in solve
