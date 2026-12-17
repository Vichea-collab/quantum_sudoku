import matplotlib

matplotlib.use("Agg")

from qsudoku.classical_solver import puzzle as p
from qsudoku.quantum_algorithms.scaling import fit_exponent, grover_trials, query_scaling
from qsudoku.ui.viz import plot_query_scaling


def test_grover_queries_grow_like_sqrt_n_and_blind_search_like_n():
    rows = query_scaling(puzzles=1, trials=10)
    spaces = [r.space for r in rows]
    assert [r.blanks for r in rows] == list(range(2, 9))
    assert 0.35 <= fit_exponent(spaces, [r.grover_mean for r in rows]) <= 0.65
    assert 0.95 <= fit_exponent(spaces, [r.blind_mean for r in rows]) <= 1.05


def test_trials_show_spread_but_always_solve_easy():
    s = grover_trials(p.PRESETS["Easy"][0].grid, trials=20)
    assert s.solved_rate == 1.0 and s.std_queries > 0 and len(s.queries) == 20


def test_trials_on_a_board_pruning_solves_cost_nothing():
    s = grover_trials(p.PRESETS["Easy"][0].grid, trials=5, prune=True)
    assert s.solved_rate == 1.0 and s.queries == (0,) * 5


def test_fit_exponent_recovers_a_power_law():
    assert abs(fit_exponent([4, 16, 64, 256], [2, 4, 8, 16]) - 0.5) < 1e-9


def test_scaling_plot_has_three_series():
    fig = plot_query_scaling(query_scaling(range(2, 4), puzzles=1, trials=3))
    assert len(fig.axes[0].get_lines()) == 3
