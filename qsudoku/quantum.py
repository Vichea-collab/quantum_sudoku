"""Grover search for 4x4 Sudoku.

Encoding   : every blank cell holds a digit 1..4 in 2 qubits  (1->00, 2->01, 3->10, 4->11).
             Blank i uses qubits 2i (low bit) and 2i+1 (high bit).
Oracle     : tests Sudoku constraints reversibly and flips the sign of valid fillings.
             Uses search wires directly for one- or two-digit clue domains, and
             allocates helper flags for three-digit domains and overlapping peer domains.
             Uncomputes all checks after the phase flip.
Diffuser   : the standard inversion about the mean.
Backends   : "aer"  - real gate-level circuit on Qiskit Aer (all qubits simulated)
             "fast" - NumPy simulation of the search register only. Same maths
                      (oracle = sign flip, diffuser = inversion about the mean), used when
                      the full circuit is too big for a laptop. Tests check both agree.
"""
from __future__ import annotations

import math
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from functools import cached_property, lru_cache

import numpy as np
from qiskit import ClassicalRegister, QuantumCircuit, transpile
from qiskit.circuit import Qubit

from .classical import propagate
from .runtime import run_big_stack
from .puzzle import DIGITS, PEERS, Grid, blanks, is_consistent, is_solved

AER_QUBIT_LIMIT = 18       # automatic cutoff for dense gate-level simulation
AER_MAX_QUBITS = 30         # 2^30 amplitudes = 16 GB: beyond this Aer cannot hold the state
MAX_BLANKS = 10            # 4^10 = ~1M fillings: the most the NumPy simulator will search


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
    def from_grid(cls, grid: Grid, prune: bool = False) -> "SearchProblem":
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

    # -- classical view of the same rules (used for the fast backend and checking)
    def values(self, x: int) -> tuple[int, ...]:
        return tuple(((x >> (2 * i)) & 3) + 1 for i in range(self.n_blanks))

    def to_grid(self, x: int) -> Grid:
        g = list(self.grid)
        for cell, v in zip(self.blanks, self.values(x)):
            g[cell] = v
        return tuple(g)

    @lru_cache(maxsize=128)
    def solution_mask(self) -> np.ndarray:
        """Boolean array over all 4^k assignments: True where every rule holds."""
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
    def n_solutions(self) -> int:
        return int(self.solution_mask().sum())

    def solution_indices(self) -> list[int]:
        return [int(x) for x in np.flatnonzero(self.solution_mask())]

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
    ks = np.arange(k_max + 1)
    theta = math.asin(math.sqrt(n_solutions / space))
    return np.sin((2 * ks + 1) * theta) ** 2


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


def build_oracle(problem: SearchProblem) -> QuantumCircuit:
    """Mark valid assignments and restore every wire after the phase flip."""
    qc = QuantumCircuit(problem.n_qubits, name="Oracle")
    if problem.impossible_clues:
        return qc

    search = qc.qubits[:problem.n_search]
    flags = iter(qc.qubits[problem.n_search:])
    compute = qc.copy_empty_like()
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

    if valid_controls:
        qc.compose(compute, inplace=True)
        _mcz(qc, valid_controls)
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
def simulate_fast(problem: SearchProblem, iterations: int) -> np.ndarray:
    """Exact probabilities over the search register (NumPy)."""
    mask = problem.solution_mask()
    amp = np.full(problem.space, 1 / math.sqrt(problem.space))
    for _ in range(iterations):
        amp = np.where(mask, -amp, amp)          # oracle: flip the sign of solutions
        amp = 2 * amp.mean() - amp               # diffuser: inversion about the mean
    return amp ** 2


def digit_marginals(problem: SearchProblem, iterations: int) -> np.ndarray:
    """P(blank i holds digit d) after `iterations` rounds, shape (n_blanks, 4). Exact."""
    probs = simulate_fast(problem, iterations)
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
    mask = problem.solution_mask()
    sol = np.zeros((problem.n_blanks, 4), dtype=np.int64)
    allc = np.zeros((problem.n_blanks, 4), dtype=np.int64)
    for i in range(problem.n_blanks):
        vals = (xs >> (2 * i)) & 3
        sol[i] = np.bincount(vals[mask], minlength=4)
        allc[i] = np.bincount(vals, minlength=4)
    return sol, allc - sol


def closed_form_marginals(problem: SearchProblem, iterations: int) -> np.ndarray:
    """Same result as digit_marginals, from the two-amplitude formula (no simulation)."""
    M, N = problem.n_solutions, problem.space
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


@dataclass(frozen=True)
class NoiseComparison:
    problem: SearchProblem
    shots: int
    iterations: int
    cx_gates: int
    ideal: dict[int, int]
    noisy: dict[int, int]
    optimization_level: int
    depth: int

    def success_rate(self, counts: dict[int, int]) -> float:
        mask = self.problem.solution_mask()
        return sum(count for x, count in counts.items() if mask[x]) / self.shots


@dataclass(frozen=True)
class NoiseSample:
    scale: int
    cx_gates: int
    success: float


@dataclass(frozen=True)
class MitigationResult:
    samples: tuple[NoiseSample, ...]
    estimate: float


def _noise_simulator(error_rate: float):
    from qiskit_aer import AerSimulator
    from qiskit_aer.noise import NoiseModel, depolarizing_error

    noise = NoiseModel()
    if error_rate:
        noise.add_all_qubit_quantum_error(depolarizing_error(error_rate, 2), ["cx"])
    return AerSimulator(method="statevector", noise_model=noise)


def _compare_aer_noise(problem: SearchProblem, error_rate: float, shots: int, seed: int,
                       levels: tuple[int, ...]) -> list[tuple[NoiseComparison, QuantumCircuit]]:
    iterations = optimal_iterations(problem.space, problem.n_solutions)
    circuit = build_grover_circuit(problem, iterations)
    ideal_simulator = _noise_simulator(0)
    noisy_simulator = _noise_simulator(error_rate) if error_rate else None
    results = []
    for level in levels:
        compiled = transpile(circuit, basis_gates=["u", "cx"], optimization_level=level, seed_transpiler=seed)
        ideal = _aer_counts(ideal_simulator, compiled, shots, seed)
        noisy = _aer_counts(noisy_simulator, compiled, shots, seed) if noisy_simulator else ideal.copy()
        comparison = NoiseComparison(problem, shots, iterations, compiled.count_ops().get("cx", 0),
                                     ideal, noisy, level, compiled.depth())
        results.append((comparison, compiled))
    return results


def _validate_noise_experiment(problem: SearchProblem, error_rate: float, shots: int) -> None:
    if not 0 <= error_rate <= 1 or shots <= 0:
        raise ValueError("An error rate from 0 to 1 and positive shots are required.")
    if not 0 < problem.n_qubits <= AER_QUBIT_LIMIT:
        raise ValueError(f"The noise comparison requires 1–{AER_QUBIT_LIMIT} qubits.")


def compare_aer_noise(problem: SearchProblem, error_rate: float, *,
                      shots: int = 1024, seed: int = 8) -> NoiseComparison:
    """Measure the level-1 circuit with and without CX depolarization."""
    _validate_noise_experiment(problem, error_rate, shots)
    [(comparison, _)] = run_big_stack(_compare_aer_noise, problem, error_rate, shots, seed, (1,))
    return comparison


def _run_aer_noise_lab(
    problem: SearchProblem, error_rate: float, shots: int, seed: int
) -> tuple[list[NoiseComparison], MitigationResult]:
    from mitiq.zne.inference import LinearFactory

    results = _compare_aer_noise(problem, error_rate, shots, seed, (0, 1, 2, 3))
    baseline, compiled = results[1]
    samples = [NoiseSample(1, baseline.cx_gates, baseline.success_rate(baseline.noisy))]
    simulator = _noise_simulator(error_rate)
    unitary = compiled.remove_final_measurements(inplace=False)
    inverse = unitary.inverse()
    for scale in (3, 5):
        # The extra U/U† pairs raise CX exposure without changing ideal outputs.
        folded = compiled.copy_empty_like()
        folded.global_phase = 0
        for _ in range(scale // 2):
            folded.compose(unitary, inplace=True)
            folded.compose(inverse, inplace=True)
        folded.compose(compiled, inplace=True)
        counts = _aer_counts(simulator, folded, shots, seed)
        samples.append(NoiseSample(scale, folded.count_ops().get("cx", 0), baseline.success_rate(counts)))

    factory = LinearFactory(scale_factors=[sample.scale for sample in samples])
    for sample in samples:
        factory.push({"scale_factor": sample.scale}, sample.success)
    estimate = MitigationResult(tuple(samples), float(factory.reduce()))
    return [comparison for comparison, _ in results], estimate


def run_aer_noise_lab(
    problem: SearchProblem, error_rate: float, *, shots: int = 1024, seed: int = 8
) -> tuple[list[NoiseComparison], MitigationResult]:
    """Compare four transpiler levels and extrapolate the level-1 success to zero noise."""
    _validate_noise_experiment(problem, error_rate, shots)
    return run_big_stack(_run_aer_noise_lab, problem, error_rate, shots, seed)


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
    M = problem.n_solutions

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
        exact = float(simulate_fast(problem, k)[problem.solution_mask()].sum())
    else:
        probs = simulate_fast(problem, k)
        rng = np.random.default_rng(seed)
        draw = rng.multinomial(shots, probs / probs.sum())
        counts = {int(i): int(c) for i, c in enumerate(draw) if c}
        exact = float(probs[problem.solution_mask()].sum())

    mask = problem.solution_mask()
    valid_counts = {x: c for x, c in counts.items() if mask[x]}
    hits = sum(valid_counts.values())
    best = max(valid_counts, key=valid_counts.get, default=None)
    sol = problem.to_grid(best) if best is not None else None
    return GroverResult(problem, sol is not None, sol, best,
                        counts, shots, k, k, hits / shots, exact, backend,
                        time.perf_counter() - t0, M, notes)
