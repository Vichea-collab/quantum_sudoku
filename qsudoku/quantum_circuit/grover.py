"""Encode Sudoku constraints and build reversible Grover circuits."""
from __future__ import annotations

import math
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property, lru_cache

import numpy as np
from qiskit import ClassicalRegister, QuantumCircuit
from qiskit.circuit import Qubit

from ..classical_solver.puzzle import DIGITS, PEERS, Grid, blanks, is_consistent, is_solved
from ..classical_solver.solver import propagate

MAX_BLANKS = 10  # 4^10 = ~1M fillings: the most the oracle emulator will search


# ------------------------------------------------------------- the problem ----
@dataclass(frozen=True)
class SearchProblem:
    """The part of the puzzle Grover has to search."""
    grid: Grid                                   # clues (+ any cells fixed by pruning)
    blanks: tuple[int, ...]                      # cell index of each search cell
    pairs: tuple[tuple[int, int], ...]           # (a, b): blanks a and b must differ
    forbidden: tuple[frozenset[int], ...]        # digits ruled out per blank by clues
    prefilled: int = 0                           # cells fixed by classical pruning

    @classmethod
    def from_grid(cls, grid: Grid, prune: bool = False) -> SearchProblem:
        prefilled = 0
        if prune:
            g2, moves = propagate(grid)
            if g2 is not None:
                grid, prefilled = g2, len(moves)
        bl = tuple(blanks(grid))
        if len(bl) > MAX_BLANKS:
            raise ValueError(f"{len(bl)} blanks is too many to simulate (max {MAX_BLANKS}).")
        pairs = tuple(
            (a, b) for a in range(len(bl)) for b in range(a + 1, len(bl))
            if bl[b] in PEERS[bl[a]]
        )
        forb = tuple(
            frozenset(grid[j] for j in PEERS[cell] if grid[j]) for cell in bl
        )
        return cls(grid, bl, pairs, forb, prefilled)

    # -- sizes
    @property
    def n_blanks(self) -> int:
        return len(self.blanks)

    @property
    def n_search(self) -> int:
        return 2 * self.n_blanks

    @property
    def clue_rules(self) -> tuple[int, ...]:
        """Blank indices with at least one digit ruled out by the clues."""
        return tuple(i for i, f in enumerate(self.forbidden) if f)

    @cached_property
    def impossible_clues(self) -> bool:
        return not is_consistent(self.grid) or any(len(f) == len(DIGITS) for f in self.forbidden)

    @cached_property
    def oracle_pairs(self) -> tuple[tuple[int, int], ...]:
        """Only peers that could contain the same digit after the clue checks."""
        return tuple((a, b) for a, b in self.pairs
                     if len(self.forbidden[a] | self.forbidden[b]) < len(DIGITS))

    @property
    def n_flags(self) -> int:
        if self.impossible_clues:
            return 0
        return len(self.oracle_pairs) + sum(len(f) == 1 for f in self.forbidden)

    @property
    def n_qubits(self) -> int:
        return self.n_search + self.n_flags

    @property
    def space(self) -> int:
        return 4 ** self.n_blanks

    # -- reading a measured outcome
    def values(self, x: int) -> tuple[int, ...]:
        return tuple(((x >> (2 * i)) & 3) + 1 for i in range(self.n_blanks))

    def to_grid(self, x: int) -> Grid:
        g = list(self.grid)
        for cell, v in zip(self.blanks, self.values(x)):
            g[cell] = v
        return tuple(g)

    def is_valid_outcome(self, x: int) -> bool:
        """Check one measured filling against the Sudoku rules (an NP-style verifier)."""
        return is_solved(self.to_grid(x))

    def valid_share(self, counts: dict[int, int]) -> float:
        """Share of measured shots whose filling passes the Sudoku rules."""
        shots = sum(counts.values())
        return sum(c for x, c in counts.items() if self.is_valid_outcome(x)) / shots if shots else 0.0

    # -- brute-force ground truth (tests and labelled baselines only; the search never uses it)
    @lru_cache(maxsize=128)
    def reference_solution_mask(self) -> np.ndarray:
        """Brute-force ground truth for tests and labelled baselines. The search never calls this."""
        if self.impossible_clues:
            return np.zeros(self.space, dtype=bool)
        xs = np.arange(self.space, dtype=np.int64)
        vals = [((xs >> (2 * i)) & 3) + 1 for i in range(self.n_blanks)]
        ok = np.ones(self.space, dtype=bool)
        for a, b in self.pairs:
            ok &= vals[a] != vals[b]
        for i, f in enumerate(self.forbidden):
            for d in f:
                ok &= vals[i] != d
        return ok

    @property
    def reference_n_solutions(self) -> int:
        """Brute-force ground truth for tests and labelled baselines. The search never calls this."""
        return int(self.reference_solution_mask().sum())

    def reference_solution_indices(self) -> list[int]:
        """Brute-force ground truth for tests and labelled baselines. The search never calls this."""
        return [int(x) for x in np.flatnonzero(self.reference_solution_mask())]

    @property
    def reference_blind_guesses(self) -> float:
        """Average guesses for blind search without replacement (uses the brute-force count)."""
        m = self.reference_n_solutions
        return (self.space + 1) / (m + 1) if m else float(self.space)

    def __hash__(self) -> int:           # frozen dataclass with ndarray cache -> keep hashable
        return hash((self.grid, self.blanks, self.pairs, self.forbidden))


# ------------------------------------------------------------ Grover maths ----
def optimal_iterations(space: int, n_solutions: int = 1) -> int:
    """Number of Grover rounds k that maximises the success probability."""
    if n_solutions <= 0 or n_solutions >= space:
        return 0
    theta = math.asin(math.sqrt(n_solutions / space))
    return max(0, round(math.pi / (4 * theta) - 0.5))


def theoretical_success(space: int, n_solutions: int, k: int) -> float:
    if n_solutions <= 0:
        return 0.0
    theta = math.asin(math.sqrt(min(1.0, n_solutions / space)))
    return math.sin((2 * k + 1) * theta) ** 2


def success_curve(space: int, n_solutions: int, k_max: int) -> np.ndarray:
    return np.array([theoretical_success(space, n_solutions, k) for k in range(k_max + 1)])


# ---------------------------------------------------------------- circuits ----
def _mcz(qc: QuantumCircuit, qubits: list) -> None:
    """Multi-controlled Z on `qubits` (phase flip when all are 1)."""
    if not qubits:
        return
    if len(qubits) == 1:
        qc.z(qubits[0])
    elif len(qubits) == 2:
        qc.cz(*qubits)
    else:
        qc.h(qubits[-1])
        qc.mcx(qubits[:-1], qubits[-1])
        qc.h(qubits[-1])


def _clue_controls(qc: QuantumCircuit, bits: list[Qubit], forbidden: frozenset[int],
                   flags: Iterator[Qubit]) -> list[Qubit]:
    """Compute positive controls for a blank's allowed digit patterns."""
    if len(forbidden) == 2:
        first, second = (digit - 1 for digit in DIGITS if digit not in forbidden)
        differing_bits = first ^ second
        if differing_bits == 3:
            # Both allowed patterns have the same parity. Put it in the high bit.
            qc.cx(*bits)
            first ^= (first & 1) << 1
        index = 0 if differing_bits == 2 else 1
        if not first & (1 << index):
            qc.x(bits[index])
        return [bits[index]]

    single_forbidden = len(forbidden) == 1
    digit = next(iter(forbidden)) if single_forbidden else next(d for d in DIGITS if d not in forbidden)
    pattern = digit - 1
    zeros = [q for bit, q in enumerate(bits) if not pattern & (1 << bit)]
    if zeros:
        qc.x(zeros)
    if single_forbidden:
        flag = next(flags)
        qc.ccx(*bits, flag)
        qc.x(flag)
        return [flag]
    return bits


def build_oracle_compute(problem: SearchProblem) -> tuple[QuantumCircuit, list[int]]:
    """The oracle's compute block and the qubits that are all 1 exactly when a filling is valid.

    An empty list (with possible clues) means every filling is valid. The block uses only
    X, CX and CCX gates, so it permutes basis states; the oracle is compute, phase flip, uncompute.
    """
    compute = QuantumCircuit(problem.n_qubits, name="Compute")
    if problem.impossible_clues:
        return compute, []

    search = compute.qubits[:problem.n_search]
    flags = iter(compute.qubits[problem.n_search:])
    valid_controls = []

    for a, b in problem.oracle_pairs:
        flag = next(flags)
        qa0, qa1 = search[2 * a:2 * a + 2]
        qb0, qb1 = search[2 * b:2 * b + 2]
        compute.cx(qa0, qb0)
        compute.cx(qa1, qb1)
        compute.x([qb0, qb1])
        compute.ccx(qb0, qb1, flag)
        compute.x([qb0, qb1])
        compute.cx(qa1, qb1)
        compute.cx(qa0, qb0)
        compute.x(flag)
        valid_controls.append(flag)

    for i in problem.clue_rules:
        bits = search[2 * i:2 * i + 2]
        valid_controls.extend(_clue_controls(compute, bits, problem.forbidden[i], flags))

    return compute, [compute.find_bit(q).index for q in valid_controls]


def build_oracle(problem: SearchProblem) -> QuantumCircuit:
    """Mark valid assignments and restore every wire after the phase flip."""
    qc = QuantumCircuit(problem.n_qubits, name="Oracle")
    if problem.impossible_clues:
        return qc
    compute, valid_controls = build_oracle_compute(problem)
    if valid_controls:
        qc.compose(compute, inplace=True)
        _mcz(qc, [qc.qubits[i] for i in valid_controls])
        qc.compose(compute.inverse(), inplace=True)
    else:
        qc.global_phase = math.pi
    return qc


def build_diffuser(n_search: int) -> QuantumCircuit:
    qc = QuantumCircuit(n_search, name="Diffuser")
    qc.h(range(n_search))
    qc.x(range(n_search))
    _mcz(qc, list(range(n_search)))
    qc.x(range(n_search))
    qc.h(range(n_search))
    return qc


def build_grover_circuit(problem: SearchProblem, iterations: int, measure: bool = True,
                         boxed: bool = False) -> QuantumCircuit:
    """Full Grover circuit.  boxed=True hides Oracle/Diffuser inside labelled boxes."""
    qc = QuantumCircuit(problem.n_qubits, name="Grover")
    search = qc.qubits[:problem.n_search]
    if not search:
        return qc
    qc.h(search)
    mark, diff = build_oracle(problem), build_diffuser(problem.n_search)
    for _ in range(iterations):
        if boxed:
            qc.append(mark.to_gate(label="Oracle"), qc.qubits)
            qc.append(diff.to_gate(label="Diffuser"), search)
        else:
            qc.compose(mark, inplace=True)
            qc.compose(diff, search, inplace=True)
    if measure:
        creg = ClassicalRegister(problem.n_search, "c")
        qc.add_register(creg)
        qc.measure(search, creg)
    return qc
