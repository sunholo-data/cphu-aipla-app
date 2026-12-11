"""Group recording coordination M1/M2/M4 — one device per group, takeover keeps in-flight segment.

Uses REAL anonymous-group JWTs for two devices in ONE group through the REAL
``get_current_user`` dispatcher (no dependency override).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from adk.group_talk_context import dedupe_recording_docs, estimate_audio_seconds, pick_segments
from auth.group_id_auth import AnonymousGroupAuth, join_group
from auth.group_routes import router as group_auth_router
from db import firestore as fs_module
from db.classes import create_class, mint_group_codes_under_class
from db.firestore import set_document
from db.group_work import _reset_throttle_for_tests, acquire_recording_lock
from db.models.class_ import Class
from protocols.recording_routes import _transcript_for_group
from protocols.recording_routes import router as recording_router
from reports.session_summary import _voice_transcript_for_group

TEACHER_UID = "teacher-rec-owner"


@pytest.fixture(autouse=True)
def _local_mode(monkeypatch):
    monkeypatch.setenv("LOCAL_MODE", "1")
    monkeypatch.setenv("GROUP_AUTH_SIGNING_SECRET", "test-secret-32-chars-long-enough-x")
    fs_module._reset_client_for_testing()
    AnonymousGroupAuth.reset_for_tests()
    _reset_throttle_for_tests()
    yield
    fs_module._reset_client_for_testing()


@pytest.fixture()
def app() -> FastAPI:
    app = FastAPI()
    app.include_router(group_auth_router)
    app.include_router(recording_router)
    return app


@pytest.fixture()
def client(app: FastAPI) -> TestClient:
    return TestClient(app)


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _setup_recording_group() -> tuple[str, str, str]:
    """Create a recording-enabled class and mint two real tokens for ONE group."""
    cls = Class.create_for_teacher(
        name="Fysik 2g",
        owner_uid=TEACHER_UID,
    )
    cls.lessons = ["concept-dialogue"]
    cls.recording_enabled = True
    create_class(cls)
    codes = mint_group_codes_under_class(cls.class_id, count=1)
    group_code = codes[0]
    tok_a = join_group(group_code, client_ip="203.0.113.1").token
    tok_b = join_group(group_code, client_ip="203.0.113.2").token
    return group_code, tok_a, tok_b


def _fake_store() -> MagicMock:
    store = MagicMock()
    store.object_path.side_effect = lambda cid, gid, rid, mime: f"{cid}/{gid}/{rid}.wav"
    store.write = AsyncMock(side_effect=lambda path, raw, mime: f"gs://test-bucket/{path}")
    return store


def test_two_devices_one_lock_and_pulse_status(client: TestClient) -> None:
    _group_code, tok_a, tok_b = _setup_recording_group()
    store = _fake_store()

    # Device A claims the lock.
    r1 = client.post(
        "/api/voice/recording/lock",
        json={"deviceId": "dev-a"},
        headers=_headers(tok_a),
    )
    assert r1.status_code == 200
    assert r1.json()["status"] == "this_device"

    # Pulse reflects holder vs non-holder.
    pulse_a = client.get("/api/auth/group/pulse?device=dev-a", headers=_headers(tok_a))
    pulse_b = client.get("/api/auth/group/pulse?device=dev-b", headers=_headers(tok_b))
    assert pulse_a.status_code == 200 and pulse_a.json()["recording"] == "this_device"
    assert pulse_b.status_code == 200 and pulse_b.json()["recording"] == "another_device"

    # Device B cannot acquire without takeover, and its upload is refused (409).
    r2 = client.post(
        "/api/voice/recording/lock",
        json={"deviceId": "dev-b"},
        headers=_headers(tok_b),
    )
    assert r2.status_code == 409
    assert r2.json()["detail"]["error"] == "recording_locked"

    with (
        patch("protocols.recording_routes._get_store", return_value=store),
        patch("protocols.recording_routes._transcribe_segment_in_background"),
    ):
        up_b = client.post(
            "/api/voice/recording",
            files={"audio": ("seg.wav", b"RIFF" + b"\x00" * 100, "audio/wav")},
            data={"durationMs": "5000", "seq": "0", "lang": "da", "deviceId": "dev-b"},
            headers=_headers(tok_b),
        )
        assert up_b.status_code == 409
        assert up_b.json()["detail"]["error"] == "recording_locked"

        # Device A uploads cleanly.
        up_a = client.post(
            "/api/voice/recording",
            files={"audio": ("seg.wav", b"RIFF" + b"\x00" * 100, "audio/wav")},
            data={"durationMs": "5000", "seq": "0", "lang": "da", "deviceId": "dev-a"},
            headers=_headers(tok_a),
        )
        assert up_a.status_code == 200
        assert "lockLost" not in up_a.json()


def test_stale_holder_loses_lock(client: TestClient) -> None:
    group_code, _tok_a, tok_b = _setup_recording_group()

    # Seed a lock whose heartbeat expired 90 seconds ago (> 60s TTL).
    stale_time = datetime.now(UTC) - timedelta(seconds=90)
    acquire_recording_lock(group_code, "dev-a", now=stale_time)

    # Device B can now claim the lock without takeover.
    r = client.post(
        "/api/voice/recording/lock",
        json={"deviceId": "dev-b"},
        headers=_headers(tok_b),
    )
    assert r.status_code == 200
    assert r.json()["status"] == "this_device"


def test_takeover_keeps_one_in_flight_segment_then_stops_old_holder(client: TestClient) -> None:
    _group_code, tok_a, tok_b = _setup_recording_group()
    store = _fake_store()

    # Device A starts recording.
    assert (
        client.post(
            "/api/voice/recording/lock",
            json={"deviceId": "dev-a"},
            headers=_headers(tok_a),
        ).status_code
        == 200
    )

    # Device B explicitly takes over.
    r_takeover = client.post(
        "/api/voice/recording/lock",
        json={"deviceId": "dev-b", "takeover": True},
        headers=_headers(tok_b),
    )
    assert r_takeover.status_code == 200

    with (
        patch("protocols.recording_routes._get_store", return_value=store),
        patch("protocols.recording_routes._transcribe_segment_in_background"),
    ):
        # Device A's in-flight segment is accepted (audio is research data) with lockLost.
        in_flight = client.post(
            "/api/voice/recording",
            files={"audio": ("seg.wav", b"RIFF" + b"\x00" * 100, "audio/wav")},
            data={"durationMs": "5000", "seq": "1", "lang": "da", "deviceId": "dev-a"},
            headers=_headers(tok_a),
        )
        assert in_flight.status_code == 200
        assert in_flight.json()["lockLost"] == "true"

        # Device A's NEXT segment is refused with 409.
        after_tail = client.post(
            "/api/voice/recording",
            files={"audio": ("seg.wav", b"RIFF" + b"\x00" * 100, "audio/wav")},
            data={"durationMs": "5000", "seq": "2", "lang": "da", "deviceId": "dev-a"},
            headers=_headers(tok_a),
        )
        assert after_tail.status_code == 409


def test_readers_dedupe_two_device_group_and_use_size_bytes_for_duration() -> None:
    group_code = "ivory-valley-81"
    base = datetime(2026, 11, 25, 9, 0, 0, tzinfo=UTC)

    # Device A recorded 3 segments; Device B overlapped with 2 segments.
    # Also simulate a slept laptop: durationMs = 246 minutes, sizeBytes = ~19 s WAV.
    docs = [
        {
            "recordingId": "a0",
            "groupId": group_code,
            "deviceId": "dev-a",
            "seq": 0,
            "createdAt": (base + timedelta(seconds=50)).isoformat(),
            "durationMs": 50_000,
            "sizeBytes": 44 + 50 * 32_000,
            "transcript": "Device A first.",
        },
        {
            "recordingId": "b0",
            "groupId": group_code,
            "deviceId": "dev-b",
            "seq": 0,
            "createdAt": (base + timedelta(seconds=52)).isoformat(),
            "durationMs": 50_000,
            "sizeBytes": 44 + 50 * 32_000,
            "transcript": "Device B duplicate first.",
        },
        {
            "recordingId": "a1",
            "groupId": group_code,
            "deviceId": "dev-a",
            "seq": 1,
            "createdAt": (base + timedelta(seconds=100)).isoformat(),
            "durationMs": 50_000,
            "sizeBytes": 44 + 50 * 32_000,
            "transcript": "Device A second.",
        },
        {
            "recordingId": "b1",
            "groupId": group_code,
            "deviceId": "dev-b",
            "seq": 1,
            "createdAt": (base + timedelta(seconds=102)).isoformat(),
            "durationMs": 50_000,
            "sizeBytes": 44 + 50 * 32_000,
            "transcript": "Device B duplicate second.",
        },
        {
            "recordingId": "a2",
            "groupId": group_code,
            "deviceId": "dev-a",
            "seq": 2,
            "createdAt": (base + timedelta(seconds=120)).isoformat(),
            "durationMs": 246 * 60 * 1000,  # slept laptop clock!
            "sizeBytes": 44 + 19 * 32_000,  # ~19 seconds of real audio
            "transcript": "Device A third.",
        },
    ]
    for d in docs:
        set_document("recordings", d["recordingId"], d)

    # 1. dedupe_recording_docs keeps Device A's 3 segments and drops overlapping Device B.
    chosen = dedupe_recording_docs(docs)
    assert [d["recordingId"] for d in chosen] == ["a0", "a1", "a2"]
    assert pytest.approx(estimate_audio_seconds(docs[-1]), abs=0.1) == 19.0

    # 2. _transcript_for_group does not interleave Device B.
    tr = _transcript_for_group(group_code)
    assert tr["text"] == "Device A first. Device A second. Device A third."
    assert len(tr["segments"]) == 3

    # 3. _voice_transcript_for_group uses sizeBytes (~119s ≈ 2.0 min, NOT 248 min).
    text, minutes, seg_count = _voice_transcript_for_group(group_code)
    assert text == "Device A first. Device A second. Device A third."
    assert seg_count == 3
    assert minutes == 2.0

    # 4. pick_segments (group-talk-to-tutor) also keeps only Device A's run.
    picked = pick_segments(docs, now=(base + timedelta(seconds=130)).timestamp())
    assert [s["text"] for s in picked] == ["Device A first.", "Device A second.", "Device A third."]
