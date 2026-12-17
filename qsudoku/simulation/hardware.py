"""Run the Grover circuit on a calibrated IBM device model (FakeBrisbane).

The fake backend carries a snapshot of a real 127-qubit IBM Eagle device: its coupling map,
native gates (ECR, RZ, SX, X) and measured gate, readout and decoherence errors. Transpiling
to it adds the routing a real chip needs, and AerSimulator.from_backend applies its noise.
No IBM account or network is used.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..classical_solver.runtime import run_big_stack
from ..quantum_circuit.grover import SearchProblem, build_grover_circuit
from .grover import _aer_counts

TWO_QUBIT_GATES = ("ecr", "cz", "cx")


@dataclass(frozen=True)
class DeviceRun:
    rounds: int
    two_qubit_gates: int
    depth: int
    shots: int
    ideal: dict[int, int]
    noisy: dict[int, int]

    def success(self, problem: SearchProblem, counts: dict[int, int]) -> float:
        """Share of shots whose measured filling passes the Sudoku rules."""
        return sum(c for x, c in counts.items() if problem.is_valid_outcome(x)) / self.shots


@dataclass(frozen=True)
class DeviceExperiment:
    backend_name: str
    runs: tuple[DeviceRun, ...]


def _default_backend():
    from qiskit_ibm_runtime import fake_provider
    device = getattr(fake_provider, "FakeBrisbane", None) or fake_provider.FakeSherbrooke
    return device()


def _device_experiment(problem: SearchProblem, backend, rounds: tuple[int, ...], shots: int,
                       seed: int) -> DeviceExperiment:
    from qiskit.transpiler import generate_preset_pass_manager
    from qiskit_aer import AerSimulator

    backend = backend or _default_backend()
    manager = generate_preset_pass_manager(optimization_level=3, backend=backend, seed_transpiler=seed)
    ideal_sim, noisy_sim = AerSimulator(), AerSimulator.from_backend(backend)
    runs = []
    for k in rounds:
        compiled = manager.run(build_grover_circuit(problem, k, measure=True))
        ops = compiled.count_ops()
        runs.append(DeviceRun(k, sum(ops.get(g, 0) for g in TWO_QUBIT_GATES), compiled.depth(), shots,
                              _aer_counts(ideal_sim, compiled, shots, seed),
                              _aer_counts(noisy_sim, compiled, shots, seed)))
    return DeviceExperiment(backend.name, tuple(runs))


def device_experiment(problem: SearchProblem, *, backend=None, rounds: tuple[int, ...] = (0, 1, 2, 3),
                      shots: int = 1024, seed: int = 8) -> DeviceExperiment:
    """Success per Grover round count, ideal vs. the device model, on the same transpiled circuit."""
    if problem.n_blanks == 0 or shots <= 0:
        raise ValueError("The device experiment needs at least one blank and positive shots.")
    return run_big_stack(_device_experiment, problem, backend, tuple(rounds), shots, seed)
