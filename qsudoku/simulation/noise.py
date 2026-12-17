"""Measure CX depolarizing noise and extrapolate to zero noise."""
from __future__ import annotations

from dataclasses import dataclass

from qiskit import QuantumCircuit, transpile

from ..classical_solver.puzzle import Puzzle, blanks
from ..classical_solver.runtime import run_big_stack
from ..quantum_circuit.grover import SearchProblem, build_grover_circuit, optimal_iterations
from .grover import AER_QUBIT_LIMIT, _aer_counts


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
        return sum(count for x, count in counts.items() if self.problem.is_valid_outcome(x)) / self.shots


@dataclass(frozen=True)
class NoiseSample:
    scale: int
    cx_gates: int
    success: float


@dataclass(frozen=True)
class MitigationResult:
    samples: tuple[NoiseSample, ...]
    estimate: float


def noise_problem(puzzle: Puzzle) -> SearchProblem:
    """Build the noise experiment from the first two blanks in reading order."""
    holes = blanks(puzzle.grid)[:2]
    grid = tuple(0 if i in holes else digit for i, digit in enumerate(puzzle.solution))
    return SearchProblem.from_grid(grid)


def _noise_simulator(error_rate: float):
    from qiskit_aer import AerSimulator
    from qiskit_aer.noise import NoiseModel, depolarizing_error

    noise = NoiseModel()
    if error_rate:
        noise.add_all_qubit_quantum_error(depolarizing_error(error_rate, 2), ["cx"])
    return AerSimulator(method="statevector", noise_model=noise)


def _compare_aer_noise(problem: SearchProblem, error_rate: float, shots: int, seed: int,
                       levels: tuple[int, ...]) -> list[tuple[NoiseComparison, QuantumCircuit]]:
    # noise_problem is cut from a solved grid, so it has exactly one solution by construction.
    iterations = optimal_iterations(problem.space, 1)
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
