"""group-talk-to-tutor M0 — which recorded segments the tutor hears.

Prod had two devices recording one group at once in two lessons running
(2026-11-23, 2026-11-25). The tutor must hear that talk once, not twice.
"""

from __future__ import annotations

from datetime import UTC, datetime

from adk.group_talk_context import MAX_CHARS, WINDOW_SECONDS, build_group_talk_block, pick_segments

NOW = datetime(2026, 11, 30, 10, 0, tzinfo=UTC).timestamp()


def _doc(seq: int, seconds_ago: float, text: str, dur_s: float = 50) -> dict:
    return {
        "seq": seq,
        "transcript": text,
        "durationMs": int(dur_s * 1000),
        "createdAt": datetime.fromtimestamp(NOW - seconds_ago, UTC).isoformat(),
    }


def test_keeps_the_window_and_drops_empty_and_old():
    docs = [
        _doc(0, WINDOW_SECONDS + 30, "too old"),
        _doc(1, 200, "first"),
        _doc(2, 150, ""),
        _doc(3, 100, "second"),
    ]
    assert [s["text"] for s in pick_segments(docs, now=NOW)] == ["first", "second"]


def test_two_devices_recording_at_once_are_heard_once():
    phone = [_doc(i, 250 - 50 * i, f"phone {i}") for i in range(5)]
    laptop = [_doc(i, 230 - 50 * i, f"laptop {i}") for i in range(3)]
    picked = [s["text"] for s in pick_segments(phone + laptop, now=NOW)]
    assert picked == [f"phone {i}" for i in range(5)]


def test_two_devices_without_durations_still_heard_once():
    """Older segments, or a slept laptop, give no usable length."""
    phone = [{**_doc(i, 250 - 50 * i, f"phone {i}"), "durationMs": 0} for i in range(5)]
    laptop = [{**_doc(i, 230 - 50 * i, f"laptop {i}"), "durationMs": 0} for i in range(3)]
    assert [s["text"] for s in pick_segments(phone + laptop, now=NOW)] == [f"phone {i}" for i in range(5)]


def test_stop_then_record_again_keeps_both_runs():
    first = [_doc(i, 280 - 40 * i, f"a{i}", 40) for i in range(3)]  # 280, 240, 200
    second = [_doc(i, 120 - 40 * i, f"b{i}", 40) for i in range(3)]  # 120, 80, 40
    picked = [s["text"] for s in pick_segments(first + second, now=NOW)]
    assert picked == ["a0", "a1", "a2", "b0", "b1", "b2"]


def test_the_newest_text_is_kept_within_the_budget():
    docs = [_doc(i, 280 - 50 * i, f"{i}" * 1500) for i in range(6)]
    picked = pick_segments(docs, now=NOW)
    assert sum(len(s["text"]) for s in picked) <= MAX_CHARS
    assert picked[-1]["text"].startswith("5")


def test_block_marks_how_long_ago():
    block = build_group_talk_block(pick_segments([_doc(0, 125, "hej")], now=NOW), now=NOW)
    assert "[about 2 min ago] hej" in block
    assert build_group_talk_block([], now=NOW) == ""
