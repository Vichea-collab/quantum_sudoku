from pathlib import Path

from streamlit.testing.v1 import AppTest

from qsudoku.game import Game
from qsudoku.play import apply_action
from qsudoku.puzzle import PRESETS, new_puzzle

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def fresh():
    at = AppTest.from_file(APP, default_timeout=180)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def page_text(at):
    return " ".join(m.value for m in at.markdown)


def test_single_page_renders_every_section_without_clicks(monkeypatch):
    generated = new_puzzle("Easy", seed=17)

    def generate(level, seed=None):
        if level == "Easy" and seed is None:
            return generated
        return new_puzzle(level, seed=seed)

    monkeypatch.setattr("qsudoku.puzzle.new_puzzle", generate)
    at = fresh()
    assert at.session_state.game.puzzle == generated
    text = page_text(at)
    for heading in ("Solver comparison", "Grover circuit", "Solver benchmark",
                    "Backtracking", "Grover's search", "Estimates for 12 rounds"):
        assert heading in text
    assert 'class="bench"' in text                      # benchmark computed automatically
    assert len(at.sidebar) == 0


def test_board_actions_change_the_game():
    at = fresh()
    g = at.session_state.game
    cell = next(i for i, v in enumerate(g.values) if v == 0)
    apply_action(g, at.session_state.ui, {"type": "digit", "digit": g.puzzle.solution[cell],
                                         "sel": cell, "nonce": 1})
    at.run()
    assert at.session_state.game.values[cell] == g.puzzle.solution[cell] and not at.exception


def test_circuit_above_aer_cutoff_uses_fast_backend_and_hides_simulator_choice():
    at = fresh()
    assert any(r.label == "Grover simulator" for r in at.radio)      # offered on Easy
    at.session_state.game = Game(PRESETS["Hard"][0])
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert not any(r.label == "Grover simulator" for r in at.radio)
    assert "NumPy (exact)" in page_text(at)


def test_settings_change_reruns_comparison():
    at = fresh()
    at.toggle[0].set_value(True).run()                   # backtracking with pruning
    assert not at.exception
    assert "Digits tried" in page_text(at)


def test_aer_noise_experiment_shows_transpiler_levels_and_mitigation():
    at = fresh()
    next(button for button in at.button if button.label == "Run experiment").click().run()
    assert not at.exception
    assert [metric.label for metric in at.metric] == ["Ideal success", "Noisy success", "ZNE estimate"]
    assert list(at.table[-2].value.index) == [0, 1, 2, 3]
    assert list(at.table[-1].value.index) == ["1×", "3×", "5×"]
