"""1.1.131 — a slow BigQuery-backed route must not freeze the event loop.

On 2026-09-22 a researcher opened ``/api/insights/compare?scope=all``. The
route was ``async def`` and ran synchronous BigQuery inline; with one uvicorn
worker, that blocked the loop for 59 s and a student's tutor reply sat
undelivered for the whole minute.

Drive the real routes through ASGI. Hold the fake synchronous query open
until /ping responds. This tests the order of the two requests even on a
busy CI worker where starting either request can take hundreds of milliseconds.
"""

from __future__ import annotations

import asyncio
import logging
import threading

import httpx
import pytest
from fastapi import FastAPI, Request

from auth import User, build_access_context, get_current_user
from db import bigquery
from db import firestore as fs_module
from insights.cache import CACHE
from protocols.insights_routes import router as insights_router
from protocols.research_logs_routes import router as research_logs_router

# Deadlock protection only. The assertion is about overlap, independent of CPU speed.
TIMEOUT_S = 10


class _QueryProbe:
    def __init__(self) -> None:
        self.loop = asyncio.get_running_loop()
        self.loop_thread = threading.get_ident()
        self.started = asyncio.Event()
        self.release = threading.Event()
        self.inline = False
        self.expired = False

    def block(self) -> None:
        # Record even a later inline call on a multi-query path. Never wait on
        # the loop itself or rely on a route propagating a query exception.
        if threading.get_ident() == self.loop_thread:
            self.inline = True
            return
        self.loop.call_soon_threadsafe(self.started.set)
        if not self.release.wait(TIMEOUT_S):
            self.expired = True

    async def assert_responsive(self, app: FastAPI, path: str) -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as client:
            slow = asyncio.create_task(client.get(path))
            started = asyncio.create_task(self.started.wait())
            try:
                # A skipped query or early HTTP error should fail immediately.
                await asyncio.wait((slow, started), timeout=TIMEOUT_S, return_when=asyncio.FIRST_COMPLETED)
                assert not self.inline, f"{path} ran a blocking query on the event loop"
                assert self.started.is_set(), f"{path} never reached the query"
                ping = await asyncio.wait_for(client.get("/ping"), timeout=TIMEOUT_S)
                assert ping.status_code == 200
                assert not slow.done(), f"{path} completed before /ping"
            finally:
                self.release.set()
                started.cancel()
                response = await asyncio.wait_for(slow, timeout=TIMEOUT_S)
            assert response.status_code == 200, response.text
            assert not self.inline, f"{path} ran a blocking query on the event loop"
            assert not self.expired, f"{path} query timed out waiting for /ping"


@pytest.fixture(autouse=True)
def _local_state(monkeypatch):
    monkeypatch.setenv("LOCAL_MODE", "1")
    fs_module._reset_client_for_testing()
    CACHE.clear()
    yield
    fs_module._reset_client_for_testing()
    CACHE.clear()


def _app() -> FastAPI:
    app = FastAPI()
    app.include_router(insights_router)
    app.include_router(research_logs_router)

    async def _override(request: Request) -> User:
        u = User(uid="researcher-r", email="r@example.test", is_teacher=True, is_researcher=True)
        request.state.access = build_access_context(u)
        return u

    app.dependency_overrides[get_current_user] = _override

    @app.get("/ping")
    async def ping() -> dict:
        return {"ok": True}

    return app


async def test_insights_compare_does_not_block_the_loop(monkeypatch):
    probe = _QueryProbe()

    def _blocking_compare(**_kw):
        probe.block()
        return {"rows": [], "_debug": {"queries": []}}

    monkeypatch.setattr("insights.aggregates.teacher_compare", _blocking_compare)
    await probe.assert_responsive(_app(), "/api/insights/compare?since=7d&scope=all")


async def test_research_logs_do_not_block_the_loop(monkeypatch):
    probe = _QueryProbe()

    def _blocking_tabs():
        probe.block()
        return []

    monkeypatch.setattr("analytics.research_logs.framework_tabs", _blocking_tabs)
    monkeypatch.setattr("analytics.research_logs.excluded_counts", lambda: {})
    await probe.assert_responsive(_app(), "/api/research/logs/tabs")


async def test_run_query_on_the_loop_is_logged(caplog):
    with caplog.at_level(logging.ERROR, logger="db.bigquery"):
        bigquery._warn_if_on_event_loop()
    assert "run_query on the event loop" in caplog.text


def test_run_query_off_the_loop_is_silent(caplog):
    with caplog.at_level(logging.ERROR, logger="db.bigquery"):
        bigquery._warn_if_on_event_loop()
    assert caplog.text == ""


# ---------------------------------------------------------------------------
# 1.1.131 M3 — the teacher's group report. ``GET /api/reports/groups/{code}``
# is polled every few seconds by the live view; it resolved the group's latest
# session with a synchronous BigQuery query, then read the transcript with two
# more, all on the loop. The runtime guard logged 114 hits on 24 Sep.
#
# Here the REAL ``run_query`` is replaced by one that runs the real guard and
# then blocks, so the test witnesses both halves: ``/ping`` is not held up,
# AND the detector stays silent (every query on the path ran off the loop).
# ---------------------------------------------------------------------------


def _report_app() -> FastAPI:
    from protocols.reports_routes import router as reports_router

    app = FastAPI()
    app.include_router(reports_router)

    async def _override(request: Request) -> User:
        u = User(uid="teacher-t", email="t@example.test", is_teacher=True)
        request.state.access = build_access_context(u)
        return u

    app.dependency_overrides[get_current_user] = _override

    @app.get("/ping")
    async def ping() -> dict:
        return {"ok": True}

    return app


def _turn_row(role: str, content: str) -> dict:
    from datetime import UTC, datetime

    return {
        "ts": datetime(2026, 9, 24, 10, 0, tzinfo=UTC),
        "group_id": "bold-kazoo-64",
        "skill_id": "act-1",
        "role": role,
        "content": content,
        "turn_index": 0,
        "framework_id": None,
        "tutor_id": None,
    }


def _blocking_run_query_for_reports(probe: _QueryProbe):
    def _run_query(sql: str, params=None):
        bigquery._warn_if_on_event_loop()  # the real detector, on whatever thread we are on
        probe.block()
        if "GROUP BY session_id" in sql:
            return [{"session_id": "sess-1", "last_ts": None}]
        if "jsonPayload.role" in sql:
            return [_turn_row("student", "hej")]
        return []  # workbench events

    return _run_query


async def test_group_report_does_not_block_the_loop(monkeypatch, caplog):
    from unittest.mock import AsyncMock

    probe = _QueryProbe()

    # The route makes three queries (latest session, turns, workbench events).
    # Ownership is not under test here (test_reports_routes.py owns it); this
    # teacher owns no class, so admit them and exercise the report queries.
    monkeypatch.setattr("protocols.reports_routes._can_read_group", lambda _u, _g: True)
    monkeypatch.setattr(bigquery, "run_query", _blocking_run_query_for_reports(probe))
    monkeypatch.setattr("protocols.reports_routes.resolve_narrative", AsyncMock(return_value=None))
    monkeypatch.setattr("protocols.reports_routes._fidelity_for", AsyncMock(return_value=None))

    with caplog.at_level(logging.ERROR, logger="db.bigquery"):
        await probe.assert_responsive(_report_app(), "/api/reports/groups/bold-kazoo-64")

    assert "run_query on the event loop" not in caplog.text, caplog.text


async def test_session_report_bq_does_not_block_the_loop(monkeypatch, caplog):
    """``?source=bq`` (``aiplatform logs verify``) reads the same two transcript queries."""
    probe = _QueryProbe()
    # Ownership is not under test here (test_reports_routes.py owns it); this
    # teacher owns no class, so admit them and exercise the report queries.
    monkeypatch.setattr("protocols.reports_routes._can_read_group", lambda _u, _g: True)
    monkeypatch.setattr(bigquery, "run_query", _blocking_run_query_for_reports(probe))

    with caplog.at_level(logging.ERROR, logger="db.bigquery"):
        await probe.assert_responsive(_report_app(), "/api/reports/sessions/sess-1?source=bq")

    assert "run_query on the event loop" not in caplog.text, caplog.text


# ── 1.1.161 / 1.1.163 — the class page's live poll and a group's recent window ──
# The live poll runs every 10 s on every open class page, and since 1.1.161 it
# reads one work stamp per group; the recent window reads BigQuery.


def _class_app_with_code() -> tuple[FastAPI, str]:
    from datetime import UTC, datetime

    from db.classes import create_class, mint_group_codes_under_class
    from db.models.class_ import Class
    from protocols.classes_routes import router as classes_router

    now = datetime.now(UTC)
    create_class(
        Class(
            classId="cls-loop",
            ownerUid="teacher-t",
            name="Fysik",
            tagNamespace="class:teacher-t:cls-loop",
            createdAt=now,
            updatedAt=now,
        )
    )
    code = mint_group_codes_under_class("cls-loop", count=1)[0]
    app = _app()
    app.include_router(classes_router)
    return app, code


async def test_class_live_poll_does_not_block_the_loop(monkeypatch):
    probe = _QueryProbe()
    monkeypatch.setenv("GROUP_AUTH_SIGNING_SECRET", "test-secret-32-chars-long-enough-x")
    app, _code = _class_app_with_code()

    def _blocking_signals(_codes):
        probe.block()
        return []

    monkeypatch.setattr("analytics.live_class.compute_group_signals", _blocking_signals)
    await probe.assert_responsive(app, "/api/classes/cls-loop/live")


async def test_group_recent_window_does_not_block_the_loop(monkeypatch):
    probe = _QueryProbe()
    monkeypatch.setenv("GROUP_AUTH_SIGNING_SECRET", "test-secret-32-chars-long-enough-x")
    app, code = _class_app_with_code()
    from datetime import UTC, datetime

    from analytics.group_window import GroupWindow

    def _blocking_window(group_code, minutes):
        probe.block()
        now = datetime.now(UTC)
        return GroupWindow(group_code=group_code, since=now, until=now)

    monkeypatch.setattr("analytics.group_window.read_group_window", _blocking_window)
    await probe.assert_responsive(app, f"/api/classes/cls-loop/groups/{code}/recent")
