"""Grover backends (Qiskit Aer, oracle emulator) and circuit cost estimates."""
from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

import numpy as np
from qiskit import QuantumCircuit, transpile

from ..classical_solver.runtime import run_big_stack
from .emulator import oracle_marks
from ..quantum_circuit.grover import (
    SearchProblem,
    build_grover_circuit,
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


@lru_cache(maxsize=1)
def _aer_simulator():
    from qiskit_aer import AerSimulator
    return AerSimulator(method="statevector", max_parallel_threads=0)


@lru_cache(maxsize=64)
def _compiled_circuit(problem: SearchProblem, iterations: int) -> QuantumCircuit:
    """Build and transpile once per (puzzle, rounds): BBHT repeats round counts often."""
    qc = build_grover_circuit(problem, iterations, measure=True)
    return transpile(qc, _aer_simulator(), optimization_level=0)


def _run_aer_inner(problem: SearchProblem, iterations: int, shots: int, seed: int | None) -> dict[int, int]:
    return _aer_counts(_aer_simulator(), _compiled_circuit(problem, iterations), shots, seed)


def _run_aer(problem: SearchProblem, iterations: int, shots: int, seed: int | None) -> dict[int, int]:
    return run_big_stack(_run_aer_inner, problem, iterations, shots, seed)


def sample_counts(problem: SearchProblem, iterations: int, shots: int,
                  backend: Literal["aer", "emulator"], seed: int | None) -> dict[int, int]:
    """Measure the search register `shots` times after `iterations` Grover rounds."""
    if backend == "aer":
        return _run_aer(problem, iterations, shots, seed)
    if backend == "emulator":
        probs = simulate_emulator(problem, iterations)
        draw = np.random.default_rng(seed).multinomial(shots, probs / probs.sum())
        return {int(i): int(c) for i, c in enumerate(draw) if c}
    raise ValueError(f"unknown backend {backend!r}")
