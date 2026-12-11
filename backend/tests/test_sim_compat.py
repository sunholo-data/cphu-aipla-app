"""1.1.172 M1 — static compatibility analyser tests."""

from __future__ import annotations

from pathlib import Path

from sim_authoring.compat import analyze_sim_html


def test_clean_bridged_sim_produces_no_warnings() -> None:
    html = """<!doctype html>
    <html>
      <body>
        <canvas id="scene"></canvas>
        <script>
          // AIPLA_BRIDGE
          function init() {
            const saved = initialState();
            emit("sim.run", { label: "Ran", detail: "Ran experiment", state: { v: 1 } });
          }
        </script>
      </body>
    </html>
    """
    report = analyze_sim_html(html)
    assert report.bridge_status == "present"
    assert report.input_count == 0
    assert report.emit_count == 1
    assert report.findings == []


def test_detects_missing_bridge_clipped_emits_unrestored_inputs_and_workbench_candidates() -> None:
    html = """<!doctype html>
    <html>
      <body>
        <textarea id="prediction" maxlength="500"></textarea>
        <div class="hint">Try increasing n.</div>
        <div class="formula-card"><math>E = hf</math></div>
        <div id="facit">Worked solution here</div>
        <div role="radiogroup"><input type="radio" name="q1" /></div>
        <script>
          localStorage.setItem("ans", "x");
          emit("sim.answer", { label: text.slice(0, 140), state: { a: text } });
        </script>
      </body>
    </html>
    """
    report = analyze_sim_html(html)
    detectors = {f.detector for f in report.findings}
    assert report.bridge_status == "missing"
    assert report.input_count == 1
    assert report.has_restore_stub is False
    assert {"bridge", "emits", "restore", "hints", "reference", "solutions", "quiz"} <= detectors


def test_flags_size_when_over_90_percent_of_cap() -> None:
    html = "<!-- AIPLA_BRIDGE -->" + ("/* comment */\n" * 100) + ("x" * 950)
    report = analyze_sim_html(html, cap_bytes=2000)
    assert report.size_budget.pct_of_cap >= 90.0
    assert any(f.detector == "size" for f in report.findings)


def test_bohr_spektrum_fixture_if_present() -> None:
    fixture = Path(__file__).resolve().parent / "fixtures" / "sim_imports" / "bohr-spektrum" / "portable.html"
    if not fixture.exists():
        return
    report = analyze_sim_html(fixture.read_text(encoding="utf-8"))
    detectors = {f.detector for f in report.findings}
    assert report.input_count >= 1
    assert {"emits", "hints", "reference", "size"} <= detectors
