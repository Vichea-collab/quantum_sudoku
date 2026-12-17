import numpy as np
import pytest

from qsudoku.classical_solver import puzzle as p
from qsudoku.quantum_circuit.grover import (
    SearchProblem,
    build_grover_circuit,
    build_oracle,
    optimal_iterations,
    theoretical_success,
)
from qsudoku.simulation.emulator import oracle_marks
from qsudoku.simulation.grover import simulate_emulator, statevector_probabilities
from qsudoku.simulation.noise import compare_aer_noise, run_aer_noise_lab


def test_iteration_counts_match_proposal_table():
    assert optimal_iterations(4 ** 4) == 12      # Easy   256
    assert optimal_iterations(4 ** 6) == 50      # Medium 4096
    assert optimal_iterations(4 ** 8) == 201     # Hard   65536


def test_problem_sizes_follow_levels():
    for level, n in p.LEVELS.items():
        q = p.PRESETS[level][0]
        sp = SearchProblem.from_grid(q.grid)
        assert sp.n_search == 2 * n and sp.space == 4 ** n
        assert sp.reference_n_solutions == 1
        assert sp.to_grid(sp.reference_solution_indices()[0]) == q.solution


def test_pruning_shrinks_search():
    q = p.PRESETS["Hard"][0]
    assert SearchProblem.from_grid(q.grid, prune=True).n_blanks == 0


def test_reference_mask_cache_evicts_old_puzzles():
    first = SearchProblem.from_grid(p.PRESETS["Easy"][0].grid)
    original = first.reference_solution_mask()
    for seed in range(160):
        SearchProblem.from_grid(p.new_puzzle("Easy", seed=seed).grid).reference_solution_mask()

    assert SearchProblem.reference_solution_mask.cache_info().currsize == 128
    refreshed = first.reference_solution_mask()
    assert refreshed is not original
    np.testing.assert_array_equal(refreshed, original)


@pytest.mark.parametrize(("name", "helpers"), [("Easy 1", 2), ("Easy 3", 0), ("Medium 1", 4), ("Hard 1", 14)])
def test_circuit_width_uses_only_allocated_search_wires_and_helpers(name, helpers):
    level = name.split()[0]
    puzzle = next(puzzle for puzzle in p.PRESETS[level] if puzzle.name == name)
    problem = SearchProblem.from_grid(puzzle.grid)
    circuit = build_grover_circuit(problem, 1)

    assert problem.n_search == 2 * puzzle.n_blanks
    assert problem.n_flags == helpers
    assert circuit.num_qubits == problem.n_qubits == problem.n_search + helpers
    assert {qubit for instruction in circuit.data for qubit in instruction.qubits} == set(circuit.qubits)


def test_complete_puzzle_needs_no_qubits():
    problem = SearchProblem.from_grid(p.PRESETS["Easy"][0].solution)
    assert problem.n_qubits == build_grover_circuit(problem, 0).num_qubits == 0


@pytest.mark.parametrize("name", ["Easy 1", "Easy 3"])
def test_circuit_matches_emulator_exactly(name):
    q = next(x for x in p.PRESETS["Easy"] if x.name == name)
    sp = SearchProblem.from_grid(q.grid)
    for k in (0, 1, 3, 12):
        assert np.allclose(statevector_probabilities(sp, k), simulate_emulator(sp, k), rtol=0, atol=1e-9)


def test_oracle_marks_only_solutions_and_restores_helpers():
    from qiskit import QuantumCircuit
    from qiskit.quantum_info import Statevector
    q = p.PRESETS["Easy"][1]
    sp = SearchProblem.from_grid(q.grid)
    oracle = build_oracle(sp)
    mask = sp.reference_solution_mask()
    rng = np.random.default_rng(0)
    xs = set(sp.reference_solution_indices()) | set(int(v) for v in rng.integers(0, sp.space, 40))
    for x in xs:                              # basis state |x>|flags=0>
        prep = QuantumCircuit(sp.n_qubits)
        for i in range(sp.n_search):
            if (x >> i) & 1:
                prep.x(i)
        sv0 = Statevector(prep)
        sv1 = sv0.evolve(oracle)
        overlap = np.vdot(sv0.data, sv1.data)  # +1 unchanged, -1 marked, 0 means flags left dirty
        assert np.isclose(overlap, -1.0 if mask[x] else 1.0), (x, overlap)


def test_emulator_matches_theory():
    sp = SearchProblem.from_grid(p.PRESETS["Hard"][0].grid)
    for k in (1, 50, 201, 300):
        prob = simulate_emulator(sp, k)[sp.reference_solution_mask()].sum()
        assert np.isclose(prob, theoretical_success(sp.space, 1, k))


def test_aer_noise_comparison_measures_the_same_circuit():
    q = p.PRESETS["Easy"][0]
    holes = p.blanks(q.grid)[:2]
    problem = SearchProblem.from_grid(tuple(0 if i in holes else d for i, d in enumerate(q.solution)))
    result = compare_aer_noise(problem, 0.01, shots=256, seed=8)
    assert result.cx_gates > 0 and result.iterations == 3
    assert sum(result.ideal.values()) == sum(result.noisy.values()) == result.shots
    assert result.success_rate(result.ideal) > 0.9
    assert result.success_rate(result.noisy) < 0.5


@pytest.mark.parametrize("error_rate", [0.0, 0.005])
def test_noise_lab_compares_all_levels_and_fits_scaled_cx_noise(error_rate):
    problem = SearchProblem.from_grid(p.parse("1432/2341/4..3/3214"))
    levels, mitigation = run_aer_noise_lab(problem, error_rate)
    assert [row.optimization_level for row in levels] == [0, 1, 2, 3]
    assert all(row.depth > 0 and row.success_rate(row.ideal) > 0.9 for row in levels)

    baseline = levels[1]
    assert baseline == compare_aer_noise(problem, error_rate)
    scales = [1, 3, 5]
    assert [sample.scale for sample in mitigation.samples] == scales
    assert [sample.cx_gates for sample in mitigation.samples] == [scale * baseline.cx_gates for scale in scales]
    sampled = [sample.success for sample in mitigation.samples]
    assert sampled[0] == baseline.success_rate(baseline.noisy)
    assert mitigation.estimate == pytest.approx(np.polyfit(scales, sampled, deg=1)[1])
    ideal = baseline.success_rate(baseline.ideal)
    if error_rate == 0:
        assert sampled == pytest.approx([ideal] * 3)
    else:
        assert sampled[0] > sampled[1] > sampled[2]
        assert abs(mitigation.estimate - ideal) < abs(sampled[0] - ideal)


def test_too_many_blanks_rejected_and_multiple_solutions_counted():
    g = p.parse("1.../..../..../...2")      # 14 blanks -> too big, must be rejected
    with pytest.raises(ValueError):
        SearchProblem.from_grid(g)
    g = p.parse("1234/3412/..../....")      # open puzzle with 4 valid fillings
    assert SearchProblem.from_grid(g).reference_n_solutions == len(p.all_solutions(g)) == 4


def digit_marginals(problem, iterations):
    """P(blank i holds digit d) after `iterations` rounds, from the exact emulator state."""
    from qsudoku.simulation.grover import simulate_emulator
    probs = simulate_emulator(problem, iterations)
    xs = np.arange(problem.space, dtype=np.int64)
    return np.array([np.bincount((xs >> (2 * i)) & 3, weights=probs, minlength=4)
                     for i in range(problem.n_blanks)])


def closed_form_marginals(problem, iterations):
    """The two-amplitude formula Grover's view uses in the browser (grover.jsx)."""
    from qsudoku.quantum_circuit.grover import theoretical_success
    from qsudoku.simulation.emulator import oracle_marks
    from qsudoku.simulation.grover import digit_counts
    n, m = problem.space, int(oracle_marks(problem).sum())
    sol, non = digit_counts(problem)
    if m == 0:
        return non / n
    p_sol = theoretical_success(n, m, iterations)
    return p_sol * sol / m + ((1 - p_sol) * non / (n - m) if n > m else 0)


def test_digit_marginals_start_uniform_and_converge():
    q = p.PRESETS["Easy"][0]
    sp = SearchProblem.from_grid(q.grid)
    m0 = digit_marginals(sp, 0)
    assert m0.shape == (4, 4) and np.allclose(m0, 0.25)
    m = digit_marginals(sp, optimal_iterations(sp.space))
    for k, cell in enumerate(sp.blanks):
        assert m[k, q.solution[cell] - 1] > 0.99
    assert np.allclose(m.sum(axis=1), 1.0)


@pytest.mark.parametrize("level", list(p.LEVELS))
def test_closed_form_marginals_match_simulation(level):
    sp = SearchProblem.from_grid(p.PRESETS[level][1].grid)
    for k in (0, 1, 5, optimal_iterations(sp.space), 2 * optimal_iterations(sp.space)):
        assert np.allclose(closed_form_marginals(sp, k), digit_marginals(sp, k), atol=1e-9)


def test_closed_form_handles_several_solutions():
    sp = SearchProblem.from_grid(p.parse("1234/3412/..../...."))     # 8 blanks, 4 solutions
    assert sp.reference_n_solutions == 4
    for k in (0, 1, 2):
        assert np.allclose(closed_form_marginals(sp, k), digit_marginals(sp, k), atol=1e-9)


ALL_PRESETS = [q for level in p.PRESETS.values() for q in level]


@pytest.mark.parametrize("q", ALL_PRESETS, ids=lambda q: q.name)
def test_oracle_marks_come_from_the_circuit_and_match_the_reference(q):
    sp = SearchProblem.from_grid(q.grid)
    np.testing.assert_array_equal(oracle_marks(sp), sp.reference_solution_mask())


def test_emulator_handles_the_widest_hard_circuit():
    sp = SearchProblem.from_grid(p.parse("...1/...3/4.12/1.34"))   # 32 qubits
    np.testing.assert_array_equal(oracle_marks(sp), sp.reference_solution_mask())


@pytest.mark.parametrize("name", ["Easy 1", "Easy 3", "Medium 1"])
def test_emulator_matches_qiskit_statevector(name):
    q = next(x for lvl in p.PRESETS.values() for x in lvl if x.name == name)
    sp = SearchProblem.from_grid(q.grid)
    for k in (0, 1, 3, 12):
        assert np.allclose(statevector_probabilities(sp, k), simulate_emulator(sp, k), atol=1e-9)


def test_emulator_rejects_gates_it_cannot_evaluate(monkeypatch):
    from qiskit import QuantumCircuit
    sp = SearchProblem.from_grid(p.PRESETS["Easy"][0].grid)
    bad = QuantumCircuit(sp.n_qubits)
    bad.h(0)
    monkeypatch.setattr("qsudoku.simulation.emulator.build_oracle_compute", lambda _: (bad, [0]))
    oracle_marks.cache_clear()
    with pytest.raises(ValueError, match="h"):
        oracle_marks(sp)
    oracle_marks.cache_clear()


def test_valid_outcome_check_agrees_with_reference_everywhere():
    sp = SearchProblem.from_grid(p.PRESETS["Easy"][0].grid)
    ref = sp.reference_solution_mask()
    assert [sp.is_valid_outcome(x) for x in range(sp.space)] == ref.tolist()


def test_valid_outcome_is_false_for_conflicting_clues():
    sp = SearchProblem.from_grid(p.parse("2..2/2341/..23/3214"))
    assert not any(sp.is_valid_outcome(x) for x in range(sp.space))


def test_oracle_marks_builds_qiskit_circuits_on_the_big_stack_thread(monkeypatch):
    # Streamlit's script thread segfaults inside Qiskit on macOS; Grover's view calls this there.
    import threading
    import qsudoku.simulation.emulator as emulator
    real, seen = emulator.build_oracle_compute, []

    def spy(problem):
        seen.append(threading.current_thread().name)
        return real(problem)

    monkeypatch.setattr(emulator, "build_oracle_compute", spy)
    oracle_marks.cache_clear()
    oracle_marks(SearchProblem.from_grid(p.PRESETS["Easy"][0].grid))
    oracle_marks.cache_clear()
    assert seen == ["big-stack-worker"]
