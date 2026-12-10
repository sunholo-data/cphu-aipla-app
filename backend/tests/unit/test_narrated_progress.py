"""The SSE helper emits milestones while the operation is still pending."""

import asyncio
from contextlib import aclosing

import pytest

from protocols.narrated_progress import ProgressReporter, stream_progress


@pytest.mark.asyncio
async def test_milestones_arrive_before_the_result():
    finish = asyncio.Event()

    async def operation(report: ProgressReporter) -> dict[str, int]:
        report("processing", count=22)
        await finish.wait()
        return {"count": 22}

    async with aclosing(stream_progress(operation, initial_stage="reading").body_iterator) as events:
        assert await anext(events) == 'event: progress\ndata: {"stage": "reading", "params": {}}\n\n'
        stage = await asyncio.wait_for(anext(events), timeout=1)
        assert stage == 'event: progress\ndata: {"stage": "processing", "params": {"count": 22}}\n\n'

        finish.set()
        assert await anext(events) == 'event: result\ndata: {"count": 22}\n\n'
        with pytest.raises(StopAsyncIteration):
            await anext(events)


@pytest.mark.asyncio
async def test_closing_stream_cancels_pending_operation():
    cancelled = asyncio.Event()

    async def operation(report: ProgressReporter) -> None:
        try:
            report("processing")
            await asyncio.Future()
        finally:
            cancelled.set()

    async with aclosing(stream_progress(operation, initial_stage="reading").body_iterator) as events:
        await anext(events)
        await asyncio.wait_for(anext(events), timeout=1)

    assert cancelled.is_set()
