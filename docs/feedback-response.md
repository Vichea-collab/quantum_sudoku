# Response to feedback: "mostly classical" and "the results are the same"

Group 7 · Quantum Sudoku Solver

All numbers below come from the code on this branch. Run `.venv/bin/python -m pytest -q tests` to check
them (118 tests).

## 1. "The project is mostly classical"

### What was classical before

| Where | What it did | Why it was a problem |
| --- | --- | --- |
| `SearchProblem.solution_mask()` (old `quantum_circuit/grover.py:96`) | Tried all 4^b fillings with NumPy | It solved the puzzle classically **before** Grover ran |
| `run_grover` (old `simulation/grover.py:160`) | Chose the round count from `n_solutions`, which comes from that mask | Grover was told how many answers exist |
| `simulate_fast` (old `simulation/grover.py:49`) | Used the mask as the oracle | Every Medium/Hard result and the whole benchmark skipped the circuit |
| `NoiseComparison.success_rate`, Grover's View, quantum hint | Read the mask to label outcomes | Results were judged against a classically computed answer |

### What replaced it

| Change | File | What it does now |
| --- | --- | --- |
| **The search never sees the answer** | `qsudoku/quantum_algorithms/search.py` | BBHT exponential search (Boyer, Brassard, Høyer, Tapp 1998): it picks a random round count below a growing bound, measures **one** shot, and checks only that outcome against the Sudoku rules. The number of solutions is never needed. |
| **Answer check per measured outcome** | `SearchProblem.is_valid_outcome` | Checks one candidate in polynomial time, the way an NP verifier does. This is the only classical step in the search loop. |
| **Proof** | `tests/test_search.py::test_search_never_reads_the_reference_answer` | Makes the brute-force mask raise an error, then solves Easy (Aer), Medium (Aer) and Hard (emulator) puzzles and runs the noise lab. All pass. |
| **Oracle emulator** | `qsudoku/simulation/emulator.py` | Above 18 qubits, evaluates the oracle circuit's own X/CX/CCX/MCX gates on every basis state, so the marked states come from the circuit itself. It matches Qiskit's statevector exactly on Easy and Medium, and it handles the 32-qubit Hard case. |
| **Quantum counting** | `qsudoku/quantum_algorithms/counting.py` | Phase estimation on the Grover operator estimates M on a quantum circuit. |
| **IBM device model** | `qsudoku/simulation/hardware.py` | Transpiles to `FakeBrisbane`, a snapshot of a real 127-qubit IBM chip, and simulates its calibrated noise. |

The brute-force mask still exists as `reference_solution_mask()`. Only the tests and two baselines
labelled as reference use it: the theory success curve and blind guessing.

### Quantum counting results (t = 6 counting qubits, 1,024 shots)

| Puzzle | True M | Best outcome b / 64 | Estimate N·sin²(πb/64) | Rounded | Rounds it suggests |
| --- | --- | --- | --- | --- | --- |
| Easy 1 | 1 | 1 (63 and 1 are the same peak, folded) | 0.62 | **1** | 12 |
| `.2.4/.4.2/2143/4321` | 2 | 2 | 2.46 | **2** | 8 |
| Conflicting clues | 0 | 0 | 0.00 | **0** | 0 |

Counting needs enough counting qubits: 2^t ≥ π·√N, so t ≥ 6 for Easy. With t = 5, Easy reads as M = 2. Medium needs t ≥ 8, which with its circuit exceeds the 18-qubit simulator, so the app refuses Medium and Hard rather than report a wrong M.

A pitfall we found: our diffuser carries a −1 global phase. Plain Grover search can't see it, but under
a control it shifts every eigenphase by π, so counting returns N − M. `grover_operator` adds π to the
global phase to fix this.

## 2. "The classical and quantum results are the same"

Both solvers print the same grid because every puzzle has exactly one solution. What differs, and what the
app now shows, is **how** each one gets there.

### Grover is probabilistic (20 BBHT runs each, oracle emulator)

| Puzzle | Backtracking | Grover oracle queries, mean ± std | Range | If M were known |
| --- | --- | --- | --- | --- |
| Easy 1 | the same 12 tries every time | 16.3 ± 11.3 | 1 – 45 | 12 rounds |
| Medium 1 | deterministic | 83.8 ± 44.6 | 10 – 184 | 50 rounds |
| Hard 1 | deterministic | 419.2 ± 181.7 | 179 – 848 | 201 rounds |

Not knowing M costs 1.4–2.1× the ideal round count (Easy 1.36×, Medium 1.68×, Hard 2.09×). That is the honest price of not reading the answer.
On a board with no solution, BBHT stops after 9·⌈√N⌉ queries and reports "probably has no solution".

### Cost grows like √N (2–8 blanks, 3 puzzles × 20 runs each)

| Method | Fitted exponent a in cost ~ N^a |
| --- | --- |
| Grover (BBHT) | **0.62** (theory: 0.5) |
| Blind guessing | **0.99** (theory: 1) |
| Backtracking | **0.20** |

Grover's quadratic advantage is over **unstructured** search. Backtracking does better than both because
it uses Sudoku's row, column and box structure. Grover's oracle treats the puzzle as a black box. We say
this in the app and do not claim a speedup over backtracking.

### Benchmark (10 puzzles per level, seed 100)

| Level | Backtracking tries | Grover queries (BBHT) | Grover runs | Blind guessing | All correct |
| --- | --- | --- | --- | --- | --- |
| Easy | 11.3 | 17.9 | 10.7 | 128.5 | yes |
| Medium | 17.3 | 98.4 | 20.0 | 2,048.5 | yes |
| Hard | 22.8 | 339.1 | 26.2 | 32,768.5 | yes |

### On a noisy IBM device model, fewer rounds win

Two-blank subproblem of Easy 1, `fake_brisbane`, optimization level 3, 1,024 shots:

| Grover rounds | Two-qubit gates (ECR) | Depth | Ideal | IBM device model |
| --- | --- | --- | --- | --- |
| 0 | 0 | 4 | 6.5% | 6.2% |
| 1 | 53 | 250 | 45.8% | 30.3% |
| 2 | 109 | 514 | 90.1% | **40.0%** |
| 3 | 161 | 756 | **96.1%** | 32.2% |

Ideal theory says 3 rounds is best. On the device model the extra 52 ECR gates cost more than the extra
amplification gains, so 2 rounds wins. The trade-off comes from gate noise on the hardware, not from the puzzle.
