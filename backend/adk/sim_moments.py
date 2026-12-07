"""The student's recent card moments in a sim, kept for the tutor.

Every sim push lands on ONE latest-value key (``mcp_app_context.<sim>.<tool>``),
so each push replaces the last. That is fine for "what is on screen now" and
wrong for "what did the student just do": on prod 2026-12-07 a group finished
Mission 1 of ``sol-jord-maane`` with a written answer, the sim started Mission 2
1.5 s later, and the M2 push replaced the M1 completion — answer included —
before anyone typed. Asked "what do you think about our response to Mission 1",
the tutor said "you haven't told me what you wrote yet". The student had been
shown a "shared with the AI" card for exactly that answer.

1.1.155's ledger (``sim_ledger``) solved the same shape for measurement sims,
but only for a sim that declares ``record:`` (one does), and it keeps only an
event's kind, never its content.

So: every push that carries a card ``label`` — the moments the student was told
were shared — is also appended here, label plus the push's ``detail``, for
EVERY sim and with no catalogue opt-in. Bounded in count and in size, so session
state cannot grow with the lesson. Unlabelled pushes (state syncs, data bursts)
never touch it, so a sync racing a card moment cannot erase the moment.
"""

from __future__ import annotations

import json
from typing import Any

MOMENTS_PREFIX = "mcp_app_moments."
#: Enough for a lesson's missions + quiz; old ones roll off.
MAX_MOMENTS = 12
#: Per moment. A mission answer is a few sentences; this keeps a pasted essay or
#: a sim that puts its whole state in ``detail`` from flooding every turn.
DETAIL_CHAR_CAP = 1500


def moments_key(server_id: str) -> str:
    return f"{MOMENTS_PREFIX}{server_id}"


def _capped_detail(detail: Any) -> Any:
    if detail is None:
        return None
    try:
        text = json.dumps(detail, ensure_ascii=False, default=str, sort_keys=True)
    except (TypeError, ValueError):
        text = str(detail)
    if len(text) <= DETAIL_CHAR_CAP:
        return detail
    return text[:DETAIL_CHAR_CAP] + " …(shortened)"


def append(
    existing: Any,
    *,
    label: str,
    structured_content: Any,
    at: float,
) -> list[dict[str, Any]]:
    """Return a NEW moments list with this card moment added. Never mutates."""
    old = [m for m in existing if isinstance(m, dict)] if isinstance(existing, list) else []
    sc = structured_content if isinstance(structured_content, dict) else {}
    moment: dict[str, Any] = {"at": at, "label": label}
    kind = sc.get("kind") or sc.get("lastEvent")
    if isinstance(kind, str) and kind:
        moment["kind"] = kind
    detail = _capped_detail(sc.get("detail"))
    if detail is not None:
        moment["detail"] = detail
    return [*old, moment][-MAX_MOMENTS:]


def render(moments: Any, *, since: float | None) -> str | None:
    """The moments as prose for the tutor, oldest first, or None if there are none.

    ``since`` is the tutor's last text reply; moments after it are marked NEW so
    the tutor knows which ones it has not responded to yet.
    """
    if not isinstance(moments, list):
        return None
    rows = [m for m in moments if isinstance(m, dict) and m.get("label")]
    if not rows:
        return None
    lines = [
        "What the student DID in this sim, oldest first (each was shown to them as "
        "shared with you). The current state above may already have moved on — "
        "use these for questions about earlier steps, answers or results:"
    ]
    for m in rows:
        new = since is not None and isinstance(m.get("at"), (int, float)) and m["at"] > since
        line = f"- {'[NEW since your last reply] ' if new else ''}{m['label']}"
        detail = m.get("detail")
        if detail is not None:
            shown = detail if isinstance(detail, str) else json.dumps(detail, ensure_ascii=False, default=str)
            line += f"\n  detail: {shown}"
        lines.append(line)
    return "\n".join(lines)


__all__ = ["DETAIL_CHAR_CAP", "MAX_MOMENTS", "MOMENTS_PREFIX", "append", "moments_key", "render"]
