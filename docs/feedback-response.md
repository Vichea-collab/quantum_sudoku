# Our response to the feedback: "mostly classical" and "the results are the same"

Group 7 · Quantum Sudoku Solver

All numbers below come from our current code. Run `.venv/bin/python -m pytest -q tests` to check them (133 tests).

## 1. "The project is mostly classical"

### What was classical before

Our lecturer was right. Before these changes, our "quantum" search got help from classical code that already knew the answer:

| Where | What it did | Why this was a problem |
| --- | --- | --- |
| `SearchProblem.solution_mask()` (old `quantum_circuit/grover.py:96`) | Tried all 4^b fillings with NumPy | It solved the puzzle classically **before** Grover even started |
| `run_grover` (old `simulation/grover.py:160`) | Chose the number of rounds from `n_solutions`, which came from that mask | Grover was told how many answers there are |
| `simulate_fast` (old `simulation/grover.py:49`) | Used the mask as the oracle | Every Medium and Hard result, and the whole benchmark, skipped the real circuit |
| `NoiseComparison.success_rate`, Grover's view, quantum hint | Used the mask to label results | Results were checked against an answer we had computed classically |

### What we changed

| Change | File | What it does now |
| --- | --- | --- |
| **The search never sees the answer** | `qsudoku/quantum_algorithms/search.py` | We use BBHT search (Boyer, Brassard, Høyer, Tapp 1998). It picks a random number of rounds below a limit that grows, measures **one** shot, and checks only that result against the Sudoku rules. It never needs the number of solutions. |
| **Check one measured result at a time** | `SearchProblem.is_valid_outcome` | Checks one filling quickly, like checking a solution to an NP problem. This is the only classical step inside the search. |
| **Proof** | `tests/test_search.py::test_search_never_reads_the_reference_answer` | Makes the brute-force answer raise an error, then solves Easy (Aer), Medium (Aer) and Hard (emulator) puzzles and runs the noise lab. Everything still passes. |
| **Oracle emulator** | `qsudoku/simulation/emulator.py` | For circuits above 18 qubits, it runs the oracle circuit's own X/CX/CCX/MCX gates on every possible filling. So the marked fillings come from the circuit itself, not from a classical answer. It gives exactly the same result as Qiskit's statevector on Easy and Medium, and it also works for the 32-qubit Hard case. |
| **Quantum counting** | `qsudoku/quantum_algorithms/counting.py` | Estimates the number of solutions M with phase estimation on the Grover operator, using a quantum circuit. |
| **IBM device model** | `qsudoku/simulation/hardware.py` | Compiles the circuit for `FakeBrisbane`, a copy of a real 127-qubit IBM chip, and simulates its measured noise. |

We kept the brute-force answer as `reference_solution_mask()`, but only the tests and two baselines that are clearly marked as "reference" use it: the theory success curve and blind guessing.

### Quantum counting results (t = 6 counting qubits, 1,024 shots)

| Puzzle | Real M | Best result b / 64 | Estimate N·sin²(πb/64) | Rounded | Rounds it suggests |
| --- | --- | --- | --- | --- | --- |
| Easy 1 | 1 | 1 (63 and 1 are the same peak, so we combine them) | 0.62 | **1** | 12 |
| `.2.4/.4.2/2143/4321` | 2 | 2 | 2.46 | **2** | 8 |
| Conflicting clues | 0 | 0 | 0.00 | **0** | 0 |

Counting needs enough counting qubits: 2^t ≥ π·√N, so t ≥ 6 for Easy. With t = 5, Easy reads as M = 2, which is wrong. Medium needs t ≥ 8, and together with its circuit that is more than our 18-qubit simulator can hold. So the app does not run counting on Medium and Hard instead of showing a wrong M.

A problem we found along the way: our diffuser has an extra −1 global phase. Normal Grover search cannot see it, but inside a controlled gate it shifts every phase by π, so counting gave N − M instead of M. We fixed this in `grover_operator` by adding π to the global phase.

## 2. "The classical and quantum results are the same"

Both solvers show the same final grid because every puzzle has exactly one solution, so any correct solver must give the same answer. What is different, and what the app now shows, is **how** each solver gets there.

### Grover is probabilistic (20 BBHT runs each, oracle emulator)

| Puzzle | Backtracking | Grover oracle queries, mean ± std | Range | If M were known |
| --- | --- | --- | --- | --- |
| Easy 1 | the same 12 tries every time | 16.3 ± 11.3 | 1 – 45 | 12 rounds |
| Medium 1 | the same every time | 83.8 ± 44.6 | 10 – 184 | 50 rounds |
| Hard 1 | the same every time | 419.2 ± 181.7 | 179 – 848 | 201 rounds |

Not knowing M costs 1.4 to 2.1 times more than the ideal number of rounds (Easy 1.36×, Medium 1.68×, Hard 2.09×). This is the fair price of not reading the answer. On a board with no solution, BBHT stops after 9·⌈√N⌉ queries and says the board "probably has no solution".

In the app, the **Valid measurements per run** panel shows this difference directly. For example, on a Hard board backtracking got the answer in 1 of 1 run (100%), while Grover got a valid filling in 1 of 30 runs (3.3%).

### The cost grows like √N (2–8 blanks, 3 puzzles × 20 runs each)

| Method | Fitted growth rate a in cost ≈ N^a |
| --- | --- |
| Grover (BBHT) | **0.62** (theory: 0.5) |
| Blind guessing | **0.99** (theory: 1) |
| Backtracking | **0.20** |

Grover's quadratic speedup is over **unstructured** search, like blind guessing. Backtracking does better than both because it uses Sudoku's rows, columns and boxes. Grover's oracle treats the puzzle as a black box. We say this in the app, and we do not claim that Grover is faster than backtracking.

### Benchmark (10 puzzles per level, seed 100)

| Level | Backtracking tries | Grover queries (BBHT) | Grover runs | Blind guessing | All correct |
| --- | --- | --- | --- | --- | --- |
| Easy | 11.3 | 17.9 | 10.7 | 128.5 | yes |
| Medium | 17.3 | 98.4 | 20.0 | 2,048.5 | yes |
| Hard | 22.8 | 339.1 | 26.2 | 32,768.5 | yes |

### On a noisy IBM device model, fewer rounds work better

Two-blank part of Easy 1, `fake_brisbane`, optimization level 3, 1,024 shots:

| Grover rounds | Two-qubit gates (ECR) | Depth | No noise | IBM device model |
| --- | --- | --- | --- | --- |
| 0 | 0 | 4 | 6.5% | 6.2% |
| 1 | 53 | 250 | 45.8% | 30.3% |
| 2 | 109 | 514 | 90.1% | **40.0%** |
| 3 | 161 | 756 | **96.1%** | 32.2% |

In theory, 3 rounds is best. On the device model, the third round adds 52 more ECR gates, and their noise costs more than the extra round gains, so 2 rounds works best. This trade-off comes from the noise in the hardware, not from the puzzle. A classical solver does not have this problem.
