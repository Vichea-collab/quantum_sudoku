import numpy as np
import pytest

from qsudoku.classical_solver import puzzle as p
from qsudoku.quantum_algorithms.search import query_budget, run_grover
from qsudoku.quantum_circuit.grover import SearchProblem
from qsudoku.simulation.grover import statevector_probabilities
from qsudoku.simulation.noise import run_aer_noise_lab


def _forbid_reference(monkeypatch):
    def boom(*_a, **_k):
        raise AssertionError("search read the brute-force answer")
    monkeypatch.setattr(SearchProblem, "reference_solution_mask", boom)
    monkeypatch.setattr(SearchProblem, "reference_solution_indices", boom)
    monkeypatch.setattr(SearchProblem, "reference_n_solutions", property(boom))


@pytest.mark.parametrize(("level", "backend"), [("Easy", "aer"), ("Easy", "emulator"),
                                                 ("Medium", "aer"), ("Hard", "emulator")])
def test_search_never_reads_the_reference_answer(monkeypatch, level, backend):
    q = p.PRESETS[level][0]
    _forbid_reference(monkeypatch)
    r = run_grover(q.grid, backend=backend, seed=7)
    assert r.mode == "bbht" and r.solved and r.solution == q.solution
    assert r.attempts[-1].valid and r.oracle_queries <= query_budget(r.problem.space)


def test_fixed_rounds_and_noise_lab_never_read_the_reference(monkeypatch):
    _forbid_reference(monkeypatch)
    r = run_grover(p.PRESETS["Easy"][0].grid, iterations=12, backend="aer", seed=3)
    assert r.mode == "fixed" and r.success_probability > 0.9
    run_aer_noise_lab(SearchProblem.from_grid(p.parse("1432/2341/4..3/3214")), 0.005)


def test_bbht_query_count_varies_between_runs():
    grid = p.PRESETS["Hard"][0].grid
    assert len({run_grover(grid, backend="emulator", seed=s).oracle_queries for s in range(10)}) > 1


@pytest.mark.parametrize("backend", ["aer", "emulator"])
def test_bbht_gives_up_within_budget_on_unsolvable_board(backend):
    r = run_grover(p.parse("1432/2341/4.1./3214"), backend=backend, seed=2)
    assert not r.solved and r.solution is None
    assert r.oracle_queries <= query_budget(r.problem.space)
    assert any("probably has no solution" in n for n in r.notes)


def test_bbht_returns_one_of_several_solutions():
    g = p.parse("1234/3412/..../....")
    assert run_grover(g, backend="emulator", seed=2).solution in p.all_solutions(g)


def test_medium_on_aer_stays_interactive():
    r = run_grover(p.PRESETS["Medium"][0].grid, backend="aer", seed=1)
    assert r.solved and r.elapsed < 60


def test_query_budget_is_nine_root_n():
    assert query_budget(256) == 144 and query_budget(65536) == 2304


@pytest.mark.parametrize("level", list(p.LEVELS))
def test_bbht_finds_each_preset_solution(level):
    q = p.PRESETS[level][0]
    r = run_grover(q.grid, seed=7, backend="emulator")
    assert r.solved and r.solution == q.solution and r.exact_probability is None


def test_fixed_rounds_on_aer_easy():
    q = p.PRESETS["Easy"][0]
    r = run_grover(q.grid, shots=512, seed=3, backend="aer", iterations=12)
    assert r.backend == "aer" and r.solved and r.solution == q.solution
    assert r.success_probability > 0.9 and r.exact_probability > 0.99


def test_fixed_rounds_default_to_1024_shots():
    r = run_grover(p.PRESETS["Easy"][0].grid, backend="emulator", iterations=12, seed=1)
    assert r.shots == 1024 and sum(r.counts.values()) == 1024


def test_over_rotation_hurts():
    q = p.PRESETS["Easy"][0]
    r = run_grover(q.grid, backend="emulator", iterations=25, seed=1)
    assert r.exact_probability < 0.5


def test_trivial_when_pruning_solves_everything():
    q = p.PRESETS["Easy"][0]
    r = run_grover(q.grid, prune=True)
    assert r.backend == "trivial" and r.mode == "trivial" and r.solved and r.solution == q.solution
    assert r.oracle_queries == 0


@pytest.mark.parametrize("backend", ["emulator", "aer"])
def test_conflicting_clues_leave_no_marked_fillings(backend):
    grid = p.parse("2..2/2341/..23/3214")
    result = run_grover(grid, backend=backend, iterations=1, seed=2)
    assert result.success_probability == result.exact_probability == 0
    assert not result.solved and result.solution is None and result.answer_index is None
    assert np.allclose(statevector_probabilities(result.problem, 1), 1 / result.problem.space)


def test_a_valid_measurement_can_be_less_frequent_than_an_invalid_one(monkeypatch):
    q = p.PRESETS["Easy"][0]
    problem = SearchProblem.from_grid(q.grid)
    (valid,) = problem.reference_solution_indices()
    invalid = (valid + 1) % problem.space
    counts = {invalid: 3, valid: 1}
    monkeypatch.setattr("qsudoku.simulation.grover._run_aer", lambda *_: counts)

    result = run_grover(q.grid, backend="aer", shots=4, iterations=0)

    assert result.solved and result.solution == q.solution and result.answer_index == valid
    assert result.success_probability == 0.25
    assert result.top_outcomes[0] == (invalid, 3)


def test_aer_refuses_circuits_too_big_for_memory():
    grid = p.parse("...1/...3/4.12/1.34")         # 32 qubits after optimizing the oracle
    with pytest.raises(ValueError, match="emulator"):
        run_grover(grid, backend="aer")


def test_unknown_backend_is_rejected():
    with pytest.raises(ValueError, match="backend"):
        run_grover(p.PRESETS["Easy"][0].grid, backend="fast")


def test_comparison_rows_do_not_report_bbht_run_share_as_success_rate():
    from qsudoku.classical_solver.compare import compare
    c = compare(p.PRESETS["Easy"][0].grid, backend="emulator", seed=1)
    rows = {r["metric"]: r for r in c.rows()}
    assert "Success rate" not in rows
    assert rows["Solved within budget"]["Grover"] is True
    assert rows["Runs until a valid measurement"]["Grover"] == len(c.grover.attempts)
