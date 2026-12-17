# Quantum Sudoku Solver

Play 4×4 Sudoku, compare classical backtracking with Grover’s search on the same puzzle, and explore what is quantum about it: a search that never learns the answer in advance, quantum counting, √N scaling, and noise on a calibrated IBM device model. The project includes a Streamlit app with a React board and a Jupyter notebook that walks through the algorithms and experiments.

Group 7 · Quantum Computing

## Quick start

Install **Python 3.12** and run the following from the repository root. The Python dependencies are pinned in [requirements.txt](requirements.txt).

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m streamlit run app.py
```

Open the local URL that Streamlit prints. On Windows, create the environment with `py -3.12 -m venv .venv` and use `.venv\Scripts\python.exe` for the Python commands.

Every level deals a fresh random puzzle, and **New game** never repeats the board on screen. This includes [demo mode](http://localhost:8501/?demo=1), which now only fixes Grover's random seed so hint runs repeat. The Experiments benchmark draws new random puzzles on every run and prints its seed. The report's numbers come from fixed inputs in code, which the notebook reproduces: the benchmark is `benchmark(n_puzzles=10, seed=100)`, and the noise results use the Easy 1 preset (`PRESETS["Easy"][0]`).

### Notebook and tests

Launch JupyterLab from the repository root, then open [Quantum_Sudoku.ipynb](notebooks/Quantum_Sudoku.ipynb) with the Python 3 kernel from `.venv`.

```bash
.venv/bin/python -m jupyterlab notebooks/
```

Run the solver, game, and Streamlit integration tests with pytest.

```bash
.venv/bin/python -m pytest -q tests
```

### Rebuild the React board

The compiled bundle is included in the repository, so the app runs with the Python setup above. Install Node.js and npm to rebuild the bundle after editing [the board source](components/board/src/).

```bash
npm ci --prefix components/board
npm run build --prefix components/board
```

## Using the app

- **Play** starts with a random Easy puzzle. Select Easy (4 blanks), Medium (6 blanks), or Hard (8 blanks) to generate a new puzzle with a unique solution. With the board focused, use the arrow keys to move, `1`–`4` to enter a digit, `N` for notes, `Backspace` to erase, `Z` to undo, and `H` for a rule-based hint. **Classical hint** runs backtracking on the current board and fills one cell, reporting its digit tries and time. **Quantum hint** runs BBHT Grover search on the current board and fills one cell when it measures a valid filling, reporting its runs and oracle queries. The third mistake ends the game. The timer pauses when you leave the Play tab. A win earns 100 points per starting blank, minus 1 per second, 50 per mistake, and 75 per hint, down to a minimum of 0.
- **Grover’s view** is available from Play with `G` when the board has focus. Move the round slider or click the success-probability curve to see how each digit’s probability changes. **Step** walks through preparation, oracle, diffuser, and measurement. **Reset** returns to the uniform starting state, and **Measure** draws a 1,024-shot histogram for the selected round count.
- **Compare** runs both solvers from the current puzzle’s original clues. Backtracking is deterministic. Grover runs BBHT search, which never learns how many solutions exist, so it shows the oracle queries and runs it took, a **Grover runs** table (rounds, measured digits, valid or not), and the spread over 20 repeated runs. Each panel shows its time; Grover’s is labelled *simulated* because it is the cost of simulating the circuit on a CPU, not quantum hardware speed. Use **Replay backtracking** to inspect the search step by step. **Settings** contains the optional pruning controls and the simulator selector for smaller circuits.
- **Experiments** shows the circuit, its expanded oracle, and transpiled gate and depth estimates. The Aer noise experiment compares optimization levels 0–3 on a two-blank subproblem and uses Mitiq to estimate zero-noise success from 1×, 3×, and 5× circuit folds. **Quantum counting** estimates the number of solutions by phase estimation (Easy puzzles; circuits up to 18 qubits). **Query scaling** plots oracle queries against search-space size and fits the exponent. **Device noise** runs rounds 0–3 on the `FakeBrisbane` IBM device model. The solver benchmark compares both solvers and a blind-guessing baseline across 3, 5, or 10 puzzles per difficulty.

## How Grover’s search works here

Each blank is encoded in two search qubits (`1 → 00`, `2 → 01`, `3 → 10`, `4 → 11`), so a puzzle with *b* blanks has 4ᵇ candidate fillings. The reversible oracle flips the phase of valid fillings. It uses helper qubits for three-digit clue checks and for pairs of blanks in the same row, column, or box that could still share a digit. It then uncomputes those helpers back to |0⟩. The diffuser amplifies the marked states through inversion about the mean.

The search never learns the answer in advance. **BBHT** search (Boyer, Brassard, Høyer, Tapp) picks a random round count k below a bound m, measures one shot, and checks only that measured filling against the Sudoku rules (`SearchProblem.is_valid_outcome`). After each miss it grows m by 6/5, up to √N. It stops after 9·⌈√N⌉ oracle queries and then reports that the board probably has no solution. A test makes the brute-force answer mask raise an error while every search runs, to prove the search never reads it. **Quantum counting** estimates the number of solutions M with phase estimation on the Grover operator. On Easy puzzles, with at least 6 counting qubits (2^t ≥ π·√N), it recovers M = 1 and the 12 rounds a known M would give. Medium and Hard need 8 or more counting qubits on top of their circuit, which is more than the 18-qubit simulator limit, so the app refuses them instead of reporting a wrong M.

If you enable **Prune before Grover**, classical Sudoku rules fill any cells they can determine before the search (a hybrid step, off by default).

| Simulator | What it does | Default selection |
| --- | --- | --- |
| `aer` | Simulates every gate on the search and helper qubits with Qiskit Aer | Up to 18 total qubits |
| `emulator` | Evaluates the oracle circuit’s own X/CX/CCX/MCX gates on every basis state, then applies the diffuser with NumPy | Above 18 total qubits |

The oracle emulator supports up to 10 blanks (1,048,576 candidate fillings), including Hard circuits of up to 34 qubits that are too wide for a dense statevector. The tests check oracle phase marking and helper reset, compare the emulator with Qiskit statevector probabilities on Easy and Medium presets, and check that the emulator's marked states match a brute-force reference on every preset.

The **Device noise** experiment transpiles the circuit for `FakeBrisbane` (from `qiskit-ibm-runtime`, a snapshot of a real 127-qubit IBM device with its coupling map, native ECR gates, and calibrated errors) and simulates it with and without that noise. No IBM account is needed.

## Example results

- With `benchmark(n_puzzles=10, seed=100)`, both solvers solve **all 30 benchmark puzzles**. Backtracking averages **11.3**, **17.3**, and **22.8** digit tries for Easy, Medium, and Hard. BBHT Grover averages **17.9**, **98.4**, and **339.1** oracle queries. Blind guessing averages **128.5**, **2,048.5**, and **32,768.5** guesses.
- Grover is probabilistic. Over 20 runs on Hard 1, BBHT used **419 ± 182** oracle queries (179–848). The same 12 backtracking tries happen on Easy 1 every time.
- Across 2–8 blanks, fitted cost exponents are **0.62** for Grover (theory 0.5), **0.99** for blind guessing, and **0.20** for backtracking. Grover’s quadratic speedup is over unstructured search; backtracking uses Sudoku’s structure.
- Quantum counting with 6 counting qubits estimates **1**, **2**, and **0** solutions for Easy 1, a two-solution board, and a board with conflicting clues.
- On the `FakeBrisbane` device model (two blanks of Easy 1, 1,024 shots), success after 0–3 rounds is **6.2%, 30.3%, 40.0%, 32.2%**, against 6.5%, 45.8%, 90.1%, 96.1% ideal. Noise moves the best round count from 3 to 2.
- With the first two blanks of Easy 1, the level-1 circuit has **84 CX gates**. At **0.5% CX depolarizing noise** and **1,024 shots** per circuit, measured success goes from **96.1%** with ideal gates to **66.0%** with noise. Mitiq’s linear zero-noise extrapolation estimates **75.1%**.

See [docs/feedback-response.md](docs/feedback-response.md) for what changed after the lecturer’s feedback.

## Repository layout

| Path | Contents |
| --- | --- |
| [app.py](app.py) | Streamlit app and its three tabs |
| [components/board/](components/board/) | React board, Grover visualization, and compiled bundle |
| [qsudoku/](qsudoku/) | Puzzle generation, game logic, solvers, benchmarks, and plots |
| [qsudoku/quantum_algorithms/](qsudoku/quantum_algorithms/) | BBHT search, quantum counting, and scaling trials |
| [qsudoku/simulation/](qsudoku/simulation/) | Aer backend, oracle emulator, IBM device model, and noise experiments |
| [notebooks/](notebooks/) | Interactive walkthrough and experiment results |
| [tests/](tests/) | Unit and Streamlit integration tests |
| [docs/](docs/) | Project report and diagrams |

The final report is available as a [PDF](docs/Quantum_Sudoku_Solver-Report.pdf) and a [Word document](docs/Quantum_Sudoku_Solver-Report.docx). The project also includes [architecture and activity diagrams](docs/diagram/).
