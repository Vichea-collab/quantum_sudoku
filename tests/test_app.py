from pathlib import Path

from streamlit.testing.v1 import AppTest

from qsudoku.classical_solver.game import Game
from qsudoku.classical_solver.puzzle import PRESETS, new_puzzle
from qsudoku.ui.play import apply_action

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def fresh(*, start=True):
    at = AppTest.from_file(APP, default_timeout=180)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    if start:
        at.button(key="start_game").click().run()
        assert not at.exception, [e.value for e in at.exception]
    return at


def page_text(at):
    return " ".join(m.value for m in at.markdown)


def open_tab(at, label):
    at.session_state["app_tab"] = label
    at.run()
    assert not at.exception, [e.value for e in at.exception]


def test_tabs_only_compute_results_when_requested(monkeypatch):
    generated = new_puzzle("Easy", seed=17)

    def generate(level, seed=None):
        if level == "Easy" and seed is None:
            return generated
        return new_puzzle(level, seed=seed)

    monkeypatch.setattr("qsudoku.classical_solver.puzzle.new_puzzle", generate)
    at = fresh()
    assert at.session_state.game.puzzle == generated
    assert at.session_state.app_tab == "Play"
    assert [tab.label for tab in at.tabs] == ["Play", "Compare", "Experiments"]
    assert "Digits tried" not in page_text(at)
    assert "Grover circuit diagram" not in page_text(at)
    assert 'class="bench"' not in page_text(at)
    assert len(at.sidebar) == 0

    open_tab(at, "Compare")
    text = page_text(at)
    for heading in ("Current puzzle · Easy", "Backtracking", "Grover's search", "Digits tried"):
        assert heading in text

    open_tab(at, "Experiments")
    assert "Digits tried" not in page_text(at)
    assert "Grover circuit diagram" not in page_text(at)
    assert 'class="bench"' not in page_text(at)
    at.session_state.circuit_details = True
    at.run()
    assert not at.exception
    assert "Grover circuit diagram" in page_text(at)
    assert "Estimates for 12 rounds" in page_text(at)
    at.session_state.game = Game(PRESETS["Easy"][0])
    next(toggle for toggle in at.toggle if toggle.label == "Show oracle gates").set_value(True).run()
    assert not at.exception
    assert "Expanded oracle gate diagram" in page_text(at)
    assert at.table[0].value.loc["Helper qubits", "Value"] == "2"

    at.session_state.game = Game(PRESETS["Easy"][2])
    at.run()
    assert not at.exception
    assert at.table[0].value.loc["Helper qubits", "Value"] == "0"
    assert at.session_state.game.puzzle == PRESETS["Easy"][2]
    next(button for button in at.button if button.label == "Run benchmark").click().run()
    assert not at.exception
    assert 'class="bench"' in page_text(at)


def test_board_progress_survives_switching_tabs():
    at = fresh(start=False)
    g = at.session_state.game
    now = [0]
    g._now = lambda: now[0]
    now[0] = 30
    at.run()
    assert g.elapsed == 0
    assert at.button(key="start_game").label == "Start"
    at.button(key="start_game").click().run()
    assert not at.exception
    assert all(button.label != "Start" for button in at.button)
    now[0] = 37
    assert g.elapsed == 7
    cell = next(i for i, v in enumerate(g.values) if v == 0)
    apply_action(g, at.session_state.ui, {"type": "digit", "digit": g.puzzle.solution[cell],
                                         "sel": cell, "nonce": 1})
    open_tab(at, "Compare")
    paused_at = g.elapsed
    open_tab(at, "Experiments")
    assert g.elapsed == paused_at
    open_tab(at, "Play")
    assert at.session_state.game.puzzle == g.puzzle
    assert at.session_state.game.values[cell] == g.puzzle.solution[cell]


def test_circuit_above_aer_cutoff_uses_fast_backend_and_hides_simulator_choice():
    at = fresh()
    open_tab(at, "Compare")
    simulator = next(r for r in at.radio if r.label == "Grover simulator")
    assert simulator.options == ["Automatic", "NumPy"]
    assert "Qiskit Aer" in page_text(at)
    simulator.set_value("fast").run()
    assert not at.exception
    assert "NumPy (exact)" in page_text(at)
    next(r for r in at.radio if r.label == "Grover simulator").set_value("auto").run()
    at.session_state.game = Game(PRESETS["Hard"][0])
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert not any(r.label == "Grover simulator" for r in at.radio)
    assert "NumPy (exact)" in page_text(at)


def test_settings_change_reruns_comparison():
    at = fresh()
    at.session_state.game = Game(PRESETS["Easy"][0])
    open_tab(at, "Compare")
    at.toggle[0].set_value(True).run()                   # backtracking with pruning
    assert not at.exception
    assert "Digits tried" in page_text(at)
    next(toggle for toggle in at.toggle if toggle.label == "Prune before Grover").set_value(True).run()
    assert not at.exception
    assert not any(r.label == "Grover simulator" for r in at.radio)
    assert "Classical pruning already decided every cell" in page_text(at)


def test_replay_backtracking_step_updates_in_place():
    at = fresh()
    open_tab(at, "Compare")
    slider = next(s for s in at.slider if s.label == "Replay step")
    target = min(3, int(slider.max))
    slider.set_value(target).run()
    assert not at.exception
    assert f"Step {target} of {int(slider.max)}" in page_text(at)


def test_aer_noise_experiment_shows_transpiler_levels_and_mitigation():
    at = fresh()
    open_tab(at, "Experiments")
    next(button for button in at.button if button.label == "Run experiment").click().run()
    assert not at.exception
    assert [metric.label for metric in at.metric] == ["Ideal success", "Noisy success", "ZNE estimate"]
    assert list(at.table[-2].value.index) == [0, 1, 2, 3]
    assert list(at.table[-1].value.index) == ["1×", "3×", "5×"]
