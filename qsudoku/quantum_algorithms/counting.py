"""Quantum counting: estimate how many fillings the oracle marks, by phase estimation.

The Grover operator G rotates by 2θ in the plane of the marked and unmarked states, where
sin²θ = M / N, so its eigenphases are ±2θ. Phase estimation with t counting qubits reads
φ = θ/π as an integer b ≈ φ·2^t, and M ≈ N·sin²(π·b / 2^t). This finds M with a quantum
circuit, so no classical brute-force count is needed to choose the Grover round count.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from qiskit import QuantumCircuit, transpile
from qiskit.circuit.library import QFTGate

from ..classical_solver.runtime import run_big_stack
from ..quantum_circuit.grover import SearchProblem, build_diffuser, build_oracle, optimal_iterations
from ..simulation.grover import AER_QUBIT_LIMIT, _aer_counts


@dataclass(frozen=True)
class CountingResult:
    t: int
    shots: int
    counts: dict[int, int]
    best: int
    estimate: float
    rounded: int
    suggested_rounds: int


def min_counting_qubits(space: int) -> int:
    """Smallest t with 2^t >= π·√N, so θ/π·2^t (the M = 1 peak) sits at least one step from 0."""
    return math.ceil(math.log2(math.pi * math.sqrt(space)))


def grover_operator(problem: SearchProblem) -> QuantumCircuit:
    """One Grover round (oracle, then diffuser) with the phase that counting needs.

    The diffuser H·X·MCZ·X·H equals -(2|s><s| - I). That -1 is invisible in plain Grover
    search, but under a control it shifts every eigenphase by π, and counting would then
    report N - M. Adding π to the global phase restores G = (2|s><s| - I)·O.
    """
    g = QuantumCircuit(problem.n_qubits, name="G")
    g.compose(build_oracle(problem), inplace=True)
    g.compose(build_diffuser(problem.n_search), range(problem.n_search), inplace=True)
    g.global_phase += math.pi
    return g


def counting_circuit(problem: SearchProblem, t: int) -> QuantumCircuit:
    """t counting qubits (0..t-1) control G^(2^j) on the search register, then inverse QFT."""
    qc = QuantumCircuit(t + problem.n_qubits, t)
    work = list(range(t, t + problem.n_qubits))
    qc.h(range(t))
    qc.h(work[:problem.n_search])
    controlled = grover_operator(problem).to_gate(label="G").control(1)
    for j in range(t):
        for _ in range(2 ** j):
            qc.append(controlled, [j, *work])
    qc.append(QFTGate(t).inverse(), range(t))
    qc.measure(range(t), range(t))
    return qc


def _run(problem: SearchProblem, t: int, shots: int, seed: int | None) -> dict[int, int]:
    from qiskit_aer import AerSimulator
    simulator = AerSimulator()
    compiled = transpile(counting_circuit(problem, t), simulator, optimization_level=1)
    return _aer_counts(simulator, compiled, shots, seed)


def quantum_count(problem: SearchProblem, *, t: int = 6, shots: int = 1024,
                  seed: int | None = None) -> CountingResult:
    """Estimate the number of valid fillings M with t counting qubits on Qiskit Aer."""
    if problem.n_blanks == 0:
        raise ValueError("Quantum counting needs at least one blank cell.")
    t_min = min_counting_qubits(problem.space)
    if t < t_min:
        raise ValueError(f"{t} counting qubits cannot resolve one solution among {problem.space:,} "
                         f"fillings; use at least {t_min}.")
    if problem.n_qubits + t > AER_QUBIT_LIMIT:
        raise ValueError(f"Counting needs {problem.n_qubits} + {t} qubits; the limit is {AER_QUBIT_LIMIT}.")
    counts = run_big_stack(_run, problem, t, shots, seed)
    # Eigenphases ±2θ give two peaks, b and 2^t − b, with the same M: fold them together.
    folded: dict[int, int] = {}
    for b, c in counts.items():
        key = min(b, 2 ** t - b)
        folded[key] = folded.get(key, 0) + c
    best = max(folded, key=folded.get)
    estimate = problem.space * math.sin(math.pi * best / 2 ** t) ** 2
    rounded = round(estimate)
    return CountingResult(t, shots, counts, best, estimate, rounded, optimal_iterations(problem.space, rounded))
