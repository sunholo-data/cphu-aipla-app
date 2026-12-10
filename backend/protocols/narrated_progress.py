"""Opt-in SSE for slow operations that already return a JSON result.

Each milestone starts a real operation stage: `progress` carries a stable
`stage` key and optional interpolation `params`. The stream ends with either
`result` (the normal JSON payload) or `error` (an HTTP-equivalent `status`).
Callers should validate authentication and inputs before opening the stream.
"""

import asyncio
import json
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import suppress
from typing import Any, Protocol

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from fastapi.responses import StreamingResponse

log = logging.getLogger(__name__)


class ProgressReporter(Protocol):
    def __call__(self, stage: str, **params: str | int) -> None: ...


def _frame(event: str, data: Any) -> str:
    return f"event: {event}\ndata: {json.dumps(jsonable_encoder(data))}\n\n"


def stream_progress(
    operation: Callable[[ProgressReporter], Awaitable[Any]], *, initial_stage: str
) -> StreamingResponse:
    async def events() -> AsyncIterator[str]:
        yield _frame("progress", {"stage": initial_stage, "params": {}})
        queue: asyncio.Queue[tuple[str, str]] = asyncio.Queue()

        def report(stage: str, **params: str | int) -> None:
            queue.put_nowait(("progress", _frame("progress", {"stage": stage, "params": params})))

        async def run() -> None:
            try:
                frame = _frame("result", await operation(report))
            except HTTPException as exc:
                queue.put_nowait(("error", _frame("error", {"status": exc.status_code})))
            except Exception:
                log.exception("Narrated operation failed")
                queue.put_nowait(("error", _frame("error", {"status": 500})))
            else:
                queue.put_nowait(("result", frame))

        task = asyncio.create_task(run())
        try:
            while True:
                event, frame = await queue.get()
                yield frame
                if event != "progress":
                    break
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
