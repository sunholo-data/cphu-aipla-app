"""Deterministic static compatibility analyser for imported sims (1.1.172 M1).

Design: docs/design/aipla/v2.1.0-extension/sim-import-compatibility.md

Advisory only — NOT a fifth gate tier. ``sim_gates`` decides pass/fail safety
and protocol compliance; this module inspects an imported HTML page for
features that may lose student work, clip answers sent to the tutor, crowd the
200 KiB ADR-013 budget, or belong in AIPLA workbench elements (note, writing,
checklist, table, calculator, or a hidden teacher-only context material).

Pure, fast, no model call, no browser. Every finding uses hedged language
("looks like") because static HTML/JS analysis is heuristic.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

#: ADR-013 served-HTML size cap (200 KiB).
DEFAULT_CAP_BYTES = 200 * 1024

FindingTier = Literal["automatic", "proposed", "you_decide", "info"]
BridgeStatus = Literal["present", "missing"]


@dataclass
class CompatFinding:
    detector: str
    tier: FindingTier
    summary: str
    suggestion: str
    locations: list[str] = field(default_factory=list)


@dataclass
class SizeBudget:
    total_bytes: int
    cap_bytes: int
    pct_of_cap: float
    css_bytes: int
    comment_bytes: int
    data_uri_bytes: int
    svg_bytes: int


@dataclass
class CompatReport:
    bridge_status: BridgeStatus
    size_budget: SizeBudget
    input_count: int
    emit_count: int
    has_restore_stub: bool
    findings: list[CompatFinding] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "bridgeStatus": self.bridge_status,
            "sizeBudget": asdict(self.size_budget),
            "inputCount": self.input_count,
            "emitCount": self.emit_count,
            "hasRestoreStub": self.has_restore_stub,
            "findings": [asdict(f) for f in self.findings],
        }


# ---------------------------------------------------------------------------
# Regex detectors
# ---------------------------------------------------------------------------

_BRIDGE_MARKER_RE = re.compile(r"AIPLA[_-]BRIDGE|aiplaBridge|ui/update-model-context", re.IGNORECASE)
_TEXTAREA_RE = re.compile(r"<textarea\b[^>]*>", re.IGNORECASE)
_TEXT_INPUT_RE = re.compile(
    r"<input\b[^>]*\btype\s*=\s*[\"']?(?:text|number|search)[\"']?[^>]*>",
    re.IGNORECASE,
)
_CONTENTEDITABLE_RE = re.compile(r"\bcontenteditable\s*=\s*[\"']?true[\"']?", re.IGNORECASE)
_ID_ATTR_RE = re.compile(r"\bid\s*=\s*[\"']([^\"']+)[\"']", re.IGNORECASE)
_EMIT_CALL_RE = re.compile(r"\bemit\s*\(", re.IGNORECASE)
_CLIP_RE = re.compile(r"\.slice\s*\(\s*0\s*,\s*(?:1[0-5]\d|[5-9]\d)\s*\)|\bclip\s*\(", re.IGNORECASE)
_DETAIL_KEY_RE = re.compile(r"\bdetail\s*:", re.IGNORECASE)
_INITIAL_STATE_RE = re.compile(r"\binitialState\s*\(", re.IGNORECASE)
_STORAGE_RE = re.compile(r"\b(?:localStorage|sessionStorage)\b")
_QUIZ_RE = re.compile(r"role\s*=\s*[\"']radiogroup[\"']|type\s*=\s*[\"']radio[\"']|\bquiz\b", re.IGNORECASE)
_STEPS_RE = re.compile(r"\b(?:mission|step-list|stepList|progress-bar|progressBar)\b|<progress\b", re.IGNORECASE)
_HINTS_RE = re.compile(r"\b(?:hint-btn|hint-box|hints?\s*:|class\s*=\s*[\"'][^\"']*\bhint\b)", re.IGNORECASE)
_REFERENCE_RE = re.compile(r"<math\b|\b(?:formula-card|formulaCard|constants-card|data-card|formelsamling)\b", re.IGNORECASE)
_SOLUTIONS_RE = re.compile(r"\b(?:worked[-_]?solution|facit|løsning(?:er)?|solution[-_]?key)\b", re.IGNORECASE)
_CALCULATOR_RE = re.compile(r"\b(?:calculator|lommeregner|keypad)\b", re.IGNORECASE)
_TIMER_RE = re.compile(r"\bsetInterval\s*\(", re.IGNORECASE)
_STYLE_BLOCK_RE = re.compile(r"<style\b[^>]*>(.*?)</style>", re.IGNORECASE | re.DOTALL)
_SVG_BLOCK_RE = re.compile(r"<svg\b[^>]*>.*?</svg>", re.IGNORECASE | re.DOTALL)
_DATA_URI_RE = re.compile(r"data:[a-zA-Z0-9/+.-]+;base64,[A-Za-z0-9+/=]+")
_JS_COMMENT_RE = re.compile(r"/\*[\s\S]*?\*/|(?<!:)//[^\n]*")


def _line_number(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def _locations(text: str, pattern: re.Pattern[str], *, cap: int = 8) -> list[str]:
    out: list[str] = []
    for m in pattern.finditer(text):
        line = _line_number(text, m.start())
        id_match = _ID_ATTR_RE.search(m.group(0))
        if id_match:
            out.append(f"#{id_match.group(1)} (line {line})")
        else:
            out.append(f"line {line}")
        if len(out) >= cap:
            break
    return out


def _measure_size(html: str, cap_bytes: int) -> SizeBudget:
    total_bytes = len(html.encode("utf-8"))
    css_bytes = sum(len(m.group(1).encode("utf-8")) for m in _STYLE_BLOCK_RE.finditer(html))
    svg_bytes = sum(len(m.group(0).encode("utf-8")) for m in _SVG_BLOCK_RE.finditer(html))
    data_uri_bytes = sum(len(m.group(0).encode("utf-8")) for m in _DATA_URI_RE.finditer(html))
    comment_bytes = sum(len(m.group(0).encode("utf-8")) for m in _JS_COMMENT_RE.finditer(html))
    pct = round((total_bytes / cap_bytes) * 100.0, 1) if cap_bytes > 0 else 0.0
    return SizeBudget(
        total_bytes=total_bytes,
        cap_bytes=cap_bytes,
        pct_of_cap=pct,
        css_bytes=css_bytes,
        comment_bytes=comment_bytes,
        data_uri_bytes=data_uri_bytes,
        svg_bytes=svg_bytes,
    )


def analyze_sim_html(html: str, *, cap_bytes: int = DEFAULT_CAP_BYTES) -> CompatReport:
    """Run all deterministic static compatibility detectors on an imported sim."""
    findings: list[CompatFinding] = []
    size_budget = _measure_size(html, cap_bytes)

    # 1. Bridge presence
    has_bridge = bool(_BRIDGE_MARKER_RE.search(html))
    bridge_status: BridgeStatus = "present" if has_bridge else "missing"
    if not has_bridge:
        findings.append(
            CompatFinding(
                detector="bridge",
                tier="proposed",
                summary="Looks like the page has no AIPLA bridge markers.",
                suggestion="Add the standard AIPLA bridge so the sim can report state and actions to the tutor.",
            )
        )

    # 2. Student text/numeric inputs
    input_locs = (
        _locations(html, _TEXTAREA_RE)
        + _locations(html, _TEXT_INPUT_RE)
        + _locations(html, _CONTENTEDITABLE_RE)
    )
    input_count = (
        len(_TEXTAREA_RE.findall(html))
        + len(_TEXT_INPUT_RE.findall(html))
        + len(_CONTENTEDITABLE_RE.findall(html))
    )

    # 3. Emits & label clipping
    emit_count = len(_EMIT_CALL_RE.findall(html))
    clip_locs = _locations(html, _CLIP_RE)
    if clip_locs and not _DETAIL_KEY_RE.search(html):
        findings.append(
            CompatFinding(
                detector="emits",
                tier="proposed",
                summary="Looks like student answers are clipped before reaching the tutor, with no full `detail` field.",
                suggestion="Send the full student text in `detail` beside the short `label` so the tutor sees the complete answer.",
                locations=clip_locs,
            )
        )

    # 4. State restore across close / reopen
    initial_state_calls = _INITIAL_STATE_RE.findall(html)
    has_restore_stub = len(initial_state_calls) >= 2 or (
        len(initial_state_calls) == 1 and "function initialState" not in html
    )
    if input_count > 0 and not has_restore_stub:
        findings.append(
            CompatFinding(
                detector="restore",
                tier="proposed",
                summary=f"Looks like {input_count} student input field(s) will not restore after closing and reopening the sim.",
                suggestion="Restore saved input values from `initialState()` on load so student text survives reload (1.1.160).",
                locations=input_locs[:8],
            )
        )
    storage_locs = _locations(html, _STORAGE_RE)
    if storage_locs:
        findings.append(
            CompatFinding(
                detector="restore",
                tier="info",
                summary="Looks like the sim reads or writes browser storage (`localStorage`/`sessionStorage`), which does not follow a group across devices.",
                suggestion="Persist student work through the AIPLA bridge state instead of browser-only storage.",
                locations=storage_locs,
            )
        )

    # 5. Embedded quiz
    quiz_locs = _locations(html, _QUIZ_RE)
    if quiz_locs:
        findings.append(
            CompatFinding(
                detector="quiz",
                tier="you_decide",
                summary="Looks like an embedded multiple-choice quiz.",
                suggestion="Keep bridged with a `complete` event (`tier`/`maxTier`) until the workbench question-set element ships.",
                locations=quiz_locs,
            )
        )

    # 6. Step lists / missions
    steps_locs = _locations(html, _STEPS_RE)
    if steps_locs:
        findings.append(
            CompatFinding(
                detector="steps",
                tier="you_decide",
                summary="Looks like a step list or mission tracker inside the sim.",
                suggestion="If the steps only guide the lesson (without changing the sim scene), consider moving them to the workbench Checklist element.",
                locations=steps_locs,
            )
        )

    # 7. Built-in hints
    hint_locs = _locations(html, _HINTS_RE)
    if hint_locs:
        findings.append(
            CompatFinding(
                detector="hints",
                tier="you_decide",
                summary="Looks like built-in hint text inside the sim.",
                suggestion="Fixed hints usually belong in the tutor's instructions rather than inside the sim so the tutor can scaffold them.",
                locations=hint_locs,
            )
        )

    # 8. Formula / constants reference
    ref_locs = _locations(html, _REFERENCE_RE)
    if ref_locs:
        findings.append(
            CompatFinding(
                detector="reference",
                tier="you_decide",
                summary="Looks like a formula or constants reference card inside the sim.",
                suggestion="Consider moving static formulas/constants to a workbench Note element to keep the sim focused and save bytes.",
                locations=ref_locs,
            )
        )

    # 9. Worked solutions
    sol_locs = _locations(html, _SOLUTIONS_RE)
    if sol_locs:
        findings.append(
            CompatFinding(
                detector="solutions",
                tier="you_decide",
                summary="Looks like worked solutions or answer keys are referenced in the sim.",
                suggestion="Worked solutions should never live on the student page — attach them as a hidden teacher-only `context` material on the activity.",
                locations=sol_locs,
            )
        )

    # 10. Calculator
    calc_locs = _locations(html, _CALCULATOR_RE)
    if calc_locs:
        findings.append(
            CompatFinding(
                detector="calculator",
                tier="you_decide",
                summary="Looks like an embedded calculator.",
                suggestion="Move a fixed-formula calculator to the workbench Calculator element, or remove a free keypad calculator.",
                locations=calc_locs,
            )
        )

    # 11. Timers
    timer_locs = _locations(html, _TIMER_RE)
    if timer_locs:
        findings.append(
            CompatFinding(
                detector="timers",
                tier="info",
                summary="Looks like the sim uses `setInterval` (instrument clock or countdown).",
                suggestion="Keep instrument stopwatches; consider removing lesson countdown timers.",
                locations=timer_locs,
            )
        )

    # 12. Size budget (> 90% of ADR-013 200 KiB cap)
    if size_budget.pct_of_cap >= 90.0:
        findings.append(
            CompatFinding(
                detector="size",
                tier="you_decide",
                summary=(
                    f"Page is {size_budget.total_bytes:,} bytes ({size_budget.pct_of_cap}% of the "
                    f"{size_budget.cap_bytes:,}-byte ADR-013 cap)."
                ),
                suggestion=(
                    f"Largest reducible parts: ~{size_budget.comment_bytes:,} B comments, "
                    f"~{size_budget.css_bytes:,} B CSS, ~{size_budget.data_uri_bytes:,} B inline images."
                ),
            )
        )

    return CompatReport(
        bridge_status=bridge_status,
        size_budget=size_budget,
        input_count=input_count,
        emit_count=emit_count,
        has_restore_stub=has_restore_stub,
        findings=findings,
    )
