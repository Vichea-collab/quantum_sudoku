import pytest

from qsudoku.classical_solver import puzzle as p
from qsudoku.quantum_algorithms.counting import quantum_count
from qsudoku.quantum_circuit.grover import SearchProblem


@pytest.mark.parametrize(("grid", "m"), [
    (p.PRESETS["Easy"][0].grid, 1),
    (p.parse(".2.4/.4.2/2143/4321"), 2),     # two swappable 1/3 rectangles
    (p.parse("2..2/2341/..23/3214"), 0),     # conflicting clues
])
def test_quantum_counting_estimates_number_of_solutions(grid, m):
    r = quantum_count(SearchProblem.from_grid(grid), t=6, seed=1)
    assert r.rounded == m and sum(r.counts.values()) == r.shots == 1024


def test_counting_suggests_the_known_round_count_for_easy():
    assert quantum_count(SearchProblem.from_grid(p.PRESETS["Easy"][0].grid), seed=1).suggested_rounds == 12


def test_counting_refuses_circuits_above_the_aer_limit():
    with pytest.raises(ValueError, match="qubits"):
        quantum_count(SearchProblem.from_grid(p.PRESETS["Medium"][0].grid), t=6)


def test_counting_refuses_a_complete_board():
    with pytest.raises(ValueError, match="blank"):
        quantum_count(SearchProblem.from_grid(p.PRESETS["Easy"][0].solution))


def test_too_few_counting_qubits_are_refused_for_easy():
    # θ/π·2^t must exceed one register step, or M=1 reads as M=2 (measured: t=5 gave 2.46).
    with pytest.raises(ValueError, match="counting qubits"):
        quantum_count(SearchProblem.from_grid(p.PRESETS["Easy"][0].grid), t=5)


def test_small_medium_boards_are_refused_rather_than_reporting_zero():
    sp = SearchProblem.from_grid(p.PRESETS["Medium"][2].grid)     # 12 qubits; needs t >= 8
    assert sp.n_qubits == 12
    with pytest.raises(ValueError):
        quantum_count(sp, t=6)


def test_minimum_counting_qubits_follow_pi_root_n():
    from qsudoku.quantum_algorithms.counting import min_counting_qubits
    assert min_counting_qubits(256) == 6 and min_counting_qubits(4096) == 8


def test_symmetric_counting_peaks_are_folded_together():
    r = quantum_count(SearchProblem.from_grid(p.PRESETS["Easy"][0].grid), t=6, seed=7)   # peak at b = 63
    assert r.best <= 2 ** (r.t - 1) and r.rounded == 1
