"""Activity task-kind prompt block: explore vs solve (1.1.168 M1).

Design: docs/design/aipla/v2.1.0-extension/tutor-role-explore-or-solve.md

An activity can declare ``task_kind="explore"`` or ``task_kind="solve"``.
When unset (``None``), this returns ``""`` so every existing activity composes
byte-identically to before.
"""

from __future__ import annotations

from typing import Any

from prompt_audit.recorder import record_fragment

_EXPLORE_BLOCK = (
    "\n\n## Kind of task: Exploration\n"
    "This activity is an **exploration**, not a numerical exercise with one target answer. "
    "Help students investigate patterns, test hypotheses, and explain relationships in their own words. "
    "Do not turn their questions into a formula calculation unless they explicitly ask to calculate a value.\n"
)

_SOLVE_BLOCK = (
    "\n\n## Kind of task: Problem to solve\n"
    "This activity is a **problem to solve** with a concrete result or answer to reach. "
    "Help students set up the method, check units and reasoning, and work toward a valid solution "
    "without handing them the final answer outright.\n"
)


def build_task_kind_block(cfg: Any | None) -> str:
    """Return the task-kind directive block, or ``""`` when unset."""
    kind = getattr(cfg, "task_kind", None) if cfg is not None else None
    if kind == "explore":
        record_fragment("adk/task_kind.py:explore", _EXPLORE_BLOCK)
        return _EXPLORE_BLOCK
    if kind == "solve":
        record_fragment("adk/task_kind.py:solve", _SOLVE_BLOCK)
        return _SOLVE_BLOCK
    return ""
