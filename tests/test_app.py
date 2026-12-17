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

    for view, diagram in (("Oracle gates", "Expanded oracle circuit"),
                          ("Diffuser gates", "Expanded diffuser circuit"),
                          ("Overview", "Grover circuit diagram")):
        at.radio(key="grover_circuit_view").set_value(view).run()
        assert not at.exception
        assert f'alt="{diagram}"' in page_text(at)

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


def test_circuit_above_aer_cutoff_uses_emulator_and_hides_simulator_choice():
    at = fresh()
    open_tab(at, "Compare")
    assert any(r.label == "Grover simulator" for r in at.radio)      # offered on Easy
    at.session_state.game = Game(PRESETS["Hard"][0])
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert not any(r.label == "Grover simulator" for r in at.radio)
    assert "Oracle emulator" in page_text(at)


def test_settings_change_reruns_comparison():
    at = fresh()
    open_tab(at, "Compare")
    at.toggle[0].set_value(True).run()                   # backtracking with pruning
    assert not at.exception
    assert "Digits tried" in page_text(at)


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


def test_compare_shows_grover_runs_and_trial_spread():
    at = fresh()
    open_tab(at, "Compare")
    text = page_text(at)
    assert "Grover is probabilistic" in " ".join(c.value for c in at.caption)
    assert "Runs" in text and "Oracle queries" in text
    assert "reference: uses the brute-force solution count" in text
    assert any(e.label == "Grover runs" for e in at.expander)


def test_quantum_counting_section_estimates_solutions_on_easy():
    at = fresh()
    at.session_state.game = Game(PRESETS["Easy"][0])
    open_tab(at, "Experiments")
    next(b for b in at.button if b.label == "Run quantum counting").click().run()
    assert not at.exception, [e.value for e in at.exception]
    labels = [m.label for m in at.metric]
    assert "Estimated solutions" in labels and "Suggested rounds" in labels
    assert next(m for m in at.metric if m.label == "Estimated solutions").value.startswith("1")


def test_quantum_counting_section_explains_wide_circuits():
    at = fresh()
    at.session_state.game = Game(PRESETS["Medium"][0])
    open_tab(at, "Experiments")
    assert "too wide for quantum counting" in " ".join(c.value for c in at.caption)


def test_query_scaling_section_plots_fitted_exponents():
    at = fresh()
    open_tab(at, "Experiments")
    next(b for b in at.button if b.label == "Run scaling experiment").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert "Grover's advantage is over unstructured search" in " ".join(c.value for c in at.caption)
    assert any(m.label == "Grover exponent" for m in at.metric)


def test_device_section_runs_on_a_hard_board():
    at = fresh()
    at.session_state.game = Game(PRESETS["Hard"][0])
    open_tab(at, "Experiments")
    next(b for b in at.button if b.label == "Run on IBM device model").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert "IBM device model" in " ".join(str(t.value.columns.tolist()) for t in at.table)
    assert "fake_brisbane" in " ".join(c.value for c in at.caption)


def test_counting_slider_starts_at_enough_qubits_to_resolve_one_solution():
    at = fresh()
    at.session_state.game = Game(PRESETS["Easy"][0])
    open_tab(at, "Experiments")
    slider = next(s for s in at.slider if s.label == "Counting qubits t")
    assert slider.min == 6 and slider.value == 6


def test_compare_shows_grover_simulated_time_next_to_backtracking_time():
    at = fresh()
    open_tab(at, "Compare")
    text = page_text(at)
    assert "Time (simulated)" in text and "Time on this computer" not in text


def test_compare_shows_valid_measurements_per_run_instead_of_success_rate():
    import re
    at = fresh()
    open_tab(at, "Compare")
    text = page_text(at)
    assert "Valid measurements per run" in text and "Success rate" not in text
    assert "1 of 1 run" in text                      # backtracking: one deterministic run, always valid
    assert re.search(r"1 of \d+ runs?", text.split("Valid measurements per run")[1])
    assert "solved within the query budget in" in " ".join(c.value for c in at.caption)


def test_solver_bars_show_a_custom_value_label():
    from qsudoku.ui.render import solver_bars
    html = solver_bars([("Grover", 1 / 30, "#f80", "1 of 30 runs")])
    assert "1 of 30 runs" in html and "3.3%" in html


def test_demo_mode_still_deals_random_puzzles(monkeypatch):
    generated = new_puzzle("Easy", seed=17)
    monkeypatch.setattr("qsudoku.classical_solver.puzzle.new_puzzle",
                        lambda level, seed=None: generated if seed is None else new_puzzle(level, seed=seed))
    at = AppTest.from_file(APP, default_timeout=180)
    at.query_params["demo"] = "1"
    at.run()
    assert not at.exception
    assert at.session_state.game.puzzle == generated
    assert at.session_state.game.puzzle.grid != PRESETS["Easy"][0].grid


def test_benchmark_draws_new_random_puzzles_each_run():
    at = fresh()
    open_tab(at, "Experiments")
    run = lambda: next(b for b in at.button if b.label == "Run benchmark").click().run()
    run()
    first = at.session_state.benchmark_seed
    run()
    assert at.session_state.benchmark_seed != first
    assert "random puzzles per difficulty level" in " ".join(c.value for c in at.caption)
