"""Repeated Grover runs and how their cost grows with the search space.

Grover is probabilistic, so one run says little: these helpers run BBHT many times and
report the spread, and fit cost ~ N^a across puzzle sizes. Grover should give a ≈ 0.5 and
blind guessing a ≈ 1. Backtracking is shown too, but it exploits Sudoku's structure, so it is
not the unstructured-search baseline that Grover's speedup is measured against.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..classical_solver import puzzle as pz
from ..classical_solver.solver import solve
from ..quantum_circuit.grover import SearchProblem
from .search import run_grover


@dataclass(frozen=True)
class TrialStats:
    trials: int
    solved_rate: float
    mean_queries: float
    std_queries: float
    queries: tuple[int, ...]


@dataclass(frozen=True)
class ScalingRow:
    blanks: int
    space: int
    grover_mean: float
    grover_std: float
    blind_mean: float                 # reference baseline: uses the brute-force solution count
    backtracking_mean: float


def grover_trials(grid: pz.Grid, *, trials: int = 20, seed: int = 0, backend: str = "emulator",
                  prune: bool = False) -> TrialStats:
    """Run BBHT `trials` times with seeds seed..seed+trials-1."""
    results = [run_grover(grid, prune=prune, backend=backend, seed=seed + i) for i in range(trials)]
    queries = tuple(r.oracle_queries for r in results)
    return TrialStats(trials, sum(r.solved for r in results) / trials,
                      float(np.mean(queries)), float(np.std(queries)), queries)


def query_scaling(blank_counts=range(2, 9), *, puzzles: int = 3, trials: int = 20,
                  seed: int = 0) -> list[ScalingRow]:
    """Mean cost per puzzle size, over `puzzles` unique-solution puzzles of each size."""
    rows = []
    for b in blank_counts:
        grover, spread, blind, tries = [], [], [], []
        for k in range(puzzles):
            grid = pz.generate(b, seed=seed + 100 * b + k).grid
            stats = grover_trials(grid, trials=trials, seed=seed + k * trials)
            grover.append(stats.mean_queries)
            spread.append(stats.std_queries)
            sp = SearchProblem.from_grid(grid)
            blind.append((sp.space + 1) / (sp.reference_n_solutions + 1))
            tries.append(solve(grid).tries)
        rows.append(ScalingRow(b, 4 ** b, float(np.mean(grover)), float(np.mean(spread)),
                               float(np.mean(blind)), float(np.mean(tries))))
    return rows


def fit_exponent(spaces, costs) -> float:
    """Slope a of the least-squares line log(cost) = a·log(N) + c."""
    return float(np.polyfit(np.log(spaces), np.log(costs), 1)[0])
