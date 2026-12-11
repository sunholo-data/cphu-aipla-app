"""Zero-overhead ContextVar provenance recorder for prompt composition (1.1.171 M1).

Every prompt builder can call ``record_fragment(source_id, text)`` on the text
it contributes. When no recorder is active (every real student turn), this is a
single ContextVar read and returns immediately — changing zero bytes of any
prompt (the passthrough guarantee).
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass


@dataclass(frozen=True)
class Fragment:
    source_id: str
    text: str


_active_recorder: ContextVar[list[Fragment] | None] = ContextVar(
    "prompt_audit_recorder", default=None
)


def record_fragment(source_id: str, text: str | None) -> None:
    """Record a prompt fragment if a provenance audit is active on this task."""
    buf = _active_recorder.get()
    if buf is None or not text:
        return
    buf.append(Fragment(source_id=source_id, text=text))


@contextmanager
def recording_prompt() -> Iterator[list[Fragment]]:
    """Capture all ``record_fragment`` calls made within this context."""
    buf: list[Fragment] = []
    token = _active_recorder.set(buf)
    try:
        yield buf
    finally:
        _active_recorder.reset(token)
