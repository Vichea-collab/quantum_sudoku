"""Grover search that never learns the answer.

BBHT (Boyer, Brassard, Høyer, Tapp 1998) finds a marked item without knowing how many there
are: pick a random round count below a growing bound m, measure once, check that one outcome
against the Sudoku rules, and grow m by 6/5 after each miss. Expected cost is O(sqrt(N / M))
oracle queries. Only measured outcomes are ever checked; nothing counts solutions in advance.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Literal

import numpy as np

from ..classical_solver.puzzle import Grid, is_solved
from ..quantum_circuit.grover import SearchProblem
from ..simulation.emulator import oracle_marks
from ..simulation.grover import AER_MAX_QUBITS, AER_QUBIT_LIMIT, sample_counts, simulate_emulator

GROWTH = 6 / 5
MAX_ATTEMPTS = 200


@dataclass(frozen=True)
class Attempt:
    rounds: int
    outcome: int
    valid: bool


@dataclass
class GroverResult:
    problem: SearchProblem
    solved: bool
    solution: Grid | None
    answer_index: int | None
    counts: dict[int, int]
    shots: int
    iterations: int                     # rounds in the last circuit that ran
    oracle_queries: int                 # bbht: total rounds over every run; fixed: rounds per shot
    success_probability: float          # share of measurements that passed the rules check
    exact_probability: float | None     # fixed mode only: the simulator's exact success
    backend: str                        # "aer" | "emulator" | "trivial"
    elapsed: float
    mode: Literal["bbht", "fixed", "trivial"]
    attempts: tuple[Attempt, ...] = ()
    notes: list[str] = field(default_factory=list)

    @property
    def top_outcomes(self) -> list[tuple[int, int]]:
        return sorted(self.counts.items(), key=lambda kv: -kv[1])


def query_budget(space: int) -> int:
    """Oracle queries BBHT may spend before it reports that it found nothing."""
    return 9 * math.ceil(math.sqrt(space))


def _choose_backend(problem: SearchProblem, backend: str, aer_limit: int, notes: list[str]) -> str:
    if backend == "auto":
        backend = "aer" if problem.n_qubits <= aer_limit else "emulator"
        if backend == "emulator":
            notes.append(f"Circuit needs {problem.n_qubits} qubits (> {aer_limit}): used the oracle "
                         "emulator, which evaluates the oracle's gates on every basis state.")
    if backend not in ("aer", "emulator"):
        raise ValueError(f"unknown backend {backend!r}: use 'auto', 'aer' or 'emulator'")
    if backend == "aer" and problem.n_qubits > AER_MAX_QUBITS:
        raise ValueError(f"The circuit needs {problem.n_qubits} qubits; a laptop state-vector simulator "
                         f"holds about {AER_MAX_QUBITS}. Use backend='emulator' instead.")
    return backend


def _bbht(problem: SearchProblem, backend: str, rng: np.random.Generator) -> tuple[list[Attempt], int]:
    root_n = math.sqrt(problem.space)
    m, budget, queries, attempts = 1.0, query_budget(problem.space), 0, []
    for _ in range(MAX_ATTEMPTS):
        k = int(rng.integers(0, math.ceil(m)))
        if queries + k > budget:
            break
        counts = sample_counts(problem, k, 1, backend, int(rng.integers(2 ** 31)))
        (x,) = counts
        queries += k
        attempts.append(Attempt(k, x, problem.is_valid_outcome(x)))
        if attempts[-1].valid:
            break
        m = min(GROWTH * m, root_n)
    return attempts, queries


def run_grover(grid: Grid, *, prune: bool = False, backend: str = "auto", seed: int | None = None,
               iterations: int | None = None, shots: int = 1024,
               aer_limit: int = AER_QUBIT_LIMIT) -> GroverResult:
    """Solve `grid` with Grover search.

    iterations=None runs BBHT (one shot per run, round count unknown in advance).
    An int runs one fixed-round circuit `shots` times (Grover's view, over-rotation demo).
    backend: "auto" (Aer up to `aer_limit` qubits, else the emulator), "aer" or "emulator".
    """
    if shots <= 0:
        raise ValueError("shots must be positive")
    t0 = time.perf_counter()
    problem = SearchProblem.from_grid(grid, prune=prune)
    notes: list[str] = []

    if problem.n_blanks == 0:
        ok = is_solved(problem.grid)
        if not ok:
            notes.append("This puzzle has no solution.")
        elif problem.prefilled:
            notes.append("Classical pruning already decided every cell: no quantum search needed.")
        else:
            notes.append("The puzzle is already complete: no quantum search needed.")
        return GroverResult(problem, ok, problem.grid if ok else None, 0 if ok else None, {0: shots}, shots,
                            0, 0, 1.0 if ok else 0.0, 1.0 if ok else 0.0, "trivial",
                            time.perf_counter() - t0, "trivial", (), notes)

    backend = _choose_backend(problem, backend, aer_limit, notes)

    if iterations is None:
        attempts, queries = _bbht(problem, backend, np.random.default_rng(seed))
        counts: dict[int, int] = {}
        for a in attempts:
            counts[a.outcome] = counts.get(a.outcome, 0) + 1
        hit = attempts[-1] if attempts and attempts[-1].valid else None
        if hit is None:
            notes.append(f"No valid filling measured within {query_budget(problem.space)} oracle queries. "
                         "The board probably has no solution.")
        n_runs = max(len(attempts), 1)
        return GroverResult(problem, hit is not None, problem.to_grid(hit.outcome) if hit else None,
                            hit.outcome if hit else None, counts, len(attempts),
                            attempts[-1].rounds if attempts else 0, queries,
                            sum(a.valid for a in attempts) / n_runs, None, backend,
                            time.perf_counter() - t0, "bbht", tuple(attempts), notes)

    counts = sample_counts(problem, iterations, shots, backend, seed)
    valid_counts = {x: c for x, c in counts.items() if problem.is_valid_outcome(x)}
    best = max(valid_counts, key=valid_counts.get, default=None)
    exact = float(simulate_emulator(problem, iterations)[oracle_marks(problem)].sum())
    return GroverResult(problem, best is not None, problem.to_grid(best) if best is not None else None, best,
                        counts, shots, iterations, iterations, sum(valid_counts.values()) / shots, exact,
                        backend, time.perf_counter() - t0, "fixed", (), notes)
