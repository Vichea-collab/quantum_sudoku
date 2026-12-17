"""Run Grover search with Aer or NumPy and estimate circuit cost."""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field

import numpy as np
from qiskit import QuantumCircuit, transpile

from ..classical_solver.puzzle import Grid, is_solved
from ..classical_solver.runtime import run_big_stack
from .emulator import oracle_marks
from ..quantum_circuit.grover import (
    SearchProblem,
    build_grover_circuit,
    optimal_iterations,
    theoretical_success,
)

AER_QUBIT_LIMIT = 18       # automatic cutoff for dense gate-level simulation
AER_MAX_QUBITS = 30         # 2^30 amplitudes = 16 GB: beyond this Aer cannot hold the state


# ------------------------------------------------------------- statistics ----
@dataclass
class CircuitStats:
    qubits: int
    search_qubits: int
    flag_qubits: int
    iterations: int
    oracle_gates: dict
    depth_per_round: int
    total_depth: int
    total_cx: int


def circuit_stats(problem: SearchProblem, iterations: int) -> CircuitStats:
    """Cost of the circuit after Qiskit breaks big gates into basis gates (h, t, cx, ...)."""
    one = build_grover_circuit(problem, 1, measure=False)
    t = transpile(one, basis_gates=["h", "t", "tdg", "s", "sdg", "x", "z", "cx"],
                  optimization_level=1, seed_transpiler=1)
    ops = dict(t.count_ops())
    d = t.depth()
    return CircuitStats(problem.n_qubits, problem.n_search, problem.n_flags, iterations,
                        ops, d, d * max(iterations, 1), ops.get("cx", 0) * iterations)


# --------------------------------------------------------------- simulators ----
def simulate_emulator(problem: SearchProblem, iterations: int) -> np.ndarray:
    """Exact probabilities over the search register: the oracle's gates decide the phase flips."""
    mask = oracle_marks(problem)
    amp = np.full(problem.space, 1 / math.sqrt(problem.space))
    for _ in range(iterations):
        amp = np.where(mask, -amp, amp)          # oracle: flip the sign of solutions
        amp = 2 * amp.mean() - amp               # diffuser: inversion about the mean
    return amp ** 2


def digit_marginals(problem: SearchProblem, iterations: int) -> np.ndarray:
    """P(blank i holds digit d) after `iterations` rounds, shape (n_blanks, 4). Exact."""
    probs = simulate_emulator(problem, iterations)
    xs = np.arange(problem.space, dtype=np.int64)
    return np.array([np.bincount((xs >> (2 * i)) & 3, weights=probs, minlength=4)
                     for i in range(problem.n_blanks)])


def digit_counts(problem: SearchProblem) -> tuple[np.ndarray, np.ndarray]:
    """For each blank and digit: how many valid fillings / invalid fillings put that digit there.

    Grover's state only ever has two amplitudes (one shared by every valid filling, one by every
    invalid one), so these counts give the per-cell probabilities for ANY number of rounds in
    closed form. The app's board uses this to scrub through rounds instantly.
    """
    xs = np.arange(problem.space, dtype=np.int64)
    mask = oracle_marks(problem)
    sol = np.zeros((problem.n_blanks, 4), dtype=np.int64)
    allc = np.zeros((problem.n_blanks, 4), dtype=np.int64)
    for i in range(problem.n_blanks):
        vals = (xs >> (2 * i)) & 3
        sol[i] = np.bincount(vals[mask], minlength=4)
        allc[i] = np.bincount(vals, minlength=4)
    return sol, allc - sol


def closed_form_marginals(problem: SearchProblem, iterations: int) -> np.ndarray:
    """Same result as digit_marginals, from the two-amplitude formula (no simulation)."""
    N = problem.space
    M = int(oracle_marks(problem).sum())          # the simulator's count, never the search's
    sol, non = digit_counts(problem)
    if M == 0:
        return non / max(N, 1)
    p_sol = theoretical_success(N, M, iterations)
    out = p_sol * sol / M
    if N > M:
        out = out + (1 - p_sol) * non / (N - M)
    return out


def statevector_probabilities(problem: SearchProblem, iterations: int) -> np.ndarray:
    """Exact probabilities over the search register from the real circuit (Qiskit)."""
    from qiskit.quantum_info import Statevector
    qc = build_grover_circuit(problem, iterations, measure=False)
    probs = Statevector(qc).probabilities(list(range(problem.n_search)))
    return np.asarray(probs)


def _aer_counts(simulator, circuit: QuantumCircuit, shots: int, seed: int | None) -> dict[int, int]:
    result = simulator.run(circuit, shots=shots, seed_simulator=seed).result()
    return {int(bits, 2): count for bits, count in result.get_counts().items()}


def _run_aer_inner(problem: SearchProblem, iterations: int, shots: int, seed: int | None) -> dict[int, int]:
    from qiskit_aer import AerSimulator
    qc = build_grover_circuit(problem, iterations, measure=True)
    sim = AerSimulator(method="statevector", max_parallel_threads=0)
    tqc = transpile(qc, sim, optimization_level=0)
    return _aer_counts(sim, tqc, shots, seed)


def _run_aer(problem: SearchProblem, iterations: int, shots: int, seed: int | None) -> dict[int, int]:
    return run_big_stack(_run_aer_inner, problem, iterations, shots, seed)


# ------------------------------------------------------------------ result ----
@dataclass
class GroverResult:
    problem: SearchProblem
    solved: bool
    solution: Grid | None
    answer_index: int | None
    counts: dict[int, int]
    shots: int
    iterations: int
    oracle_queries: int
    success_probability: float          # measured: share of shots that hit a solution
    exact_probability: float            # exact p(success) from the simulated state
    backend: str                        # "aer" | "fast" | "trivial"
    elapsed: float
    n_solutions: int
    notes: list[str] = field(default_factory=list)

    @property
    def top_outcomes(self) -> list[tuple[int, int]]:
        return sorted(self.counts.items(), key=lambda kv: -kv[1])


def run_grover(grid: Grid, *, prune: bool = False, shots: int = 1024, backend: str = "auto",
               seed: int | None = None, iterations: int | None = None,
               aer_limit: int = AER_QUBIT_LIMIT) -> GroverResult:
    """Solve `grid` with Grover search.

    backend: "auto" (Aer if the circuit fits `aer_limit` qubits, else fast), "aer" or "fast".
    iterations: override the optimal number of Grover rounds (for the over-rotation demo).
    """
    if shots <= 0:
        raise ValueError("shots must be positive")
    t0 = time.perf_counter()
    problem = SearchProblem.from_grid(grid, prune=prune)
    n_qubits = problem.n_qubits
    notes: list[str] = []
    M = problem.reference_n_solutions

    if problem.n_blanks == 0:
        ok = is_solved(problem.grid)
        if not ok:
            notes.append("This puzzle has no solution.")
        elif problem.prefilled:
            notes.append("Classical pruning already decided every cell: no quantum search needed.")
        else:
            notes.append("The puzzle is already complete: no quantum search needed.")
        return GroverResult(problem, ok, problem.grid if ok else None, 0 if ok else None, {0: shots}, shots, 0, 0,
                            1.0 if ok else 0.0, 1.0 if ok else 0.0, "trivial",
                            time.perf_counter() - t0, M, notes)
    if M == 0:
        notes.append("This puzzle has no solution.")

    k = optimal_iterations(problem.space, M) if iterations is None else iterations
    if M > 1:
        notes.append(f"{M} solutions exist; the number of rounds was tuned for M={M} "
                     "(assumes M is known, e.g. from quantum counting).")

    if backend == "auto":
        backend = "aer" if n_qubits <= aer_limit else "fast"
        if backend == "fast":
            notes.append(f"Circuit needs {n_qubits} qubits (> {aer_limit}): used the fast "
                         "amplitude simulator (same maths as the circuit).")
    if backend == "aer" and n_qubits > AER_MAX_QUBITS:
        raise ValueError(f"The circuit needs {n_qubits} qubits; a laptop state-vector simulator "
                         f"holds about {AER_MAX_QUBITS}. Use backend='fast' instead.")
    if backend == "aer":
        counts = _run_aer(problem, k, shots, seed)
        exact = float(simulate_emulator(problem, k)[problem.reference_solution_mask()].sum())
    else:
        probs = simulate_emulator(problem, k)
        rng = np.random.default_rng(seed)
        draw = rng.multinomial(shots, probs / probs.sum())
        counts = {int(i): int(c) for i, c in enumerate(draw) if c}
        exact = float(probs[problem.reference_solution_mask()].sum())

    mask = problem.reference_solution_mask()
    valid_counts = {x: c for x, c in counts.items() if mask[x]}
    hits = sum(valid_counts.values())
    best = max(valid_counts, key=valid_counts.get, default=None)
    sol = problem.to_grid(best) if best is not None else None
    return GroverResult(problem, sol is not None, sol, best,
                        counts, shots, k, k, hits / shots, exact, backend,
                        time.perf_counter() - t0, M, notes)
