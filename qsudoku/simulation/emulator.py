"""Evaluate the oracle's own gates on every basis state.

The oracle is a compute block of X / CX / CCX / MCX gates (a permutation of basis states), a
phase flip when every validity qubit is 1, and the uncompute block. On basis states such a
circuit acts like a reversible classical circuit, so running its gates on bit-planes gives the
exact set of states the circuit marks, for circuits too wide for a dense statevector.
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
from qiskit import QuantumCircuit

from ..classical_solver.runtime import run_big_stack
from ..quantum_circuit.grover import SearchProblem, build_oracle_compute

_PERMUTATION_GATES = {"x", "cx", "ccx", "mcx"}


def _run_bit_planes(circuit: QuantumCircuit, planes: np.ndarray) -> None:
    """Apply a circuit of X-type gates in place. planes[q] holds qubit q for every basis state."""
    for instruction in circuit.data:
        name = instruction.operation.name
        if name not in _PERMUTATION_GATES:
            raise ValueError(f"emulator cannot evaluate gate {name}")
        qubits = [circuit.find_bit(q).index for q in instruction.qubits]
        *controls, target = qubits
        if controls:
            planes[target] ^= np.logical_and.reduce(planes[controls], axis=0)
        else:
            planes[target] ^= True


@lru_cache(maxsize=128)
def oracle_marks(problem: SearchProblem) -> np.ndarray:
    """Which search-register basis states the oracle circuit phase-flips (bool, length space).

    Grover's view calls this on Streamlit's script thread, where building Qiskit circuits can
    segfault on macOS, so the circuit work runs on a big-stack thread like every other Qiskit call.
    """
    return run_big_stack(_oracle_marks, problem)


def _oracle_marks(problem: SearchProblem) -> np.ndarray:
    if problem.impossible_clues:
        return np.zeros(problem.space, dtype=bool)
    compute, controls = build_oracle_compute(problem)
    if not controls:
        return np.ones(problem.space, dtype=bool)

    xs = np.arange(problem.space, dtype=np.int64)
    planes = np.zeros((problem.n_qubits, problem.space), dtype=bool)
    for q in range(problem.n_search):
        planes[q] = (xs >> q) & 1
    _run_bit_planes(compute, planes)
    marks = np.logical_and.reduce(planes[controls], axis=0)

    _run_bit_planes(compute.inverse(), planes)
    if planes[problem.n_search:].any():
        raise RuntimeError("oracle left helper qubits dirty")
    return marks
