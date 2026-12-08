# Quantum Sudoku Solver

Play 4×4 Sudoku, compare classical backtracking with Grover’s search on the same puzzle, and explore how gate noise affects Grover’s success rate. The project includes a Streamlit app with a React board and a Jupyter notebook that walks through the algorithms and experiments.

Group 7 · Quantum Computing

## Quick start

Install **Python 3.12** and run the following from the repository root. The Python dependencies are pinned in [requirements.txt](requirements.txt).

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m streamlit run app.py
```

Open the local URL that Streamlit prints. On Windows, create the environment with `py -3.12 -m venv .venv` and use `.venv\Scripts\python.exe` for the Python commands.

Open [the demo mode](http://localhost:8501/?demo=1) to use the Easy 1, Medium 1, and Hard 1 presets from the report. Run the solver benchmark in Experiments to reproduce the 30-puzzle result. For the reported noise result, select Easy and run the Aer noise experiment at 0.5% CX error.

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

- **Play** starts with a random Easy puzzle. Select Easy (4 blanks), Medium (6 blanks), or Hard (8 blanks) to generate a new puzzle with a unique solution. With the board focused, use the arrow keys to move, `1`–`4` to enter a digit, `N` for notes, `Backspace` to erase, `Z` to undo, and `H` for a rule-based hint. **Quantum hint** simulates Grover’s search on the current board and fills one cell when it measures a valid solution. The third mistake ends the game. The timer pauses when you leave the Play tab. A win earns 100 points per starting blank, minus 1 per second, 50 per mistake, and 75 per hint, down to a minimum of 0.
- **Grover’s view** is available from Play with `G` when the board has focus. Move the round slider or click the success-probability curve to see how each digit’s probability changes. **Step** walks through preparation, oracle, diffuser, and measurement. **Reset** returns to the uniform starting state, and **Measure** draws a 1,024-shot histogram for the selected round count.
- **Compare** runs both solvers from the current puzzle’s original clues. It shows their solutions, digit tries, oracle queries, and simulated success rates. Use **Replay backtracking** to inspect the search step by step. **Settings** contains the optional pruning controls and the simulator selector for smaller circuits.
- **Experiments** shows the circuit, its expanded oracle, and transpiled gate and depth estimates. The Aer noise experiment compares optimization levels 0–3 on a two-blank subproblem and uses Mitiq to estimate zero-noise success from 1×, 3×, and 5× circuit folds. The solver benchmark compares both solvers and a blind-guessing baseline across 3, 5, or 10 puzzles per difficulty.

## How Grover’s search works here

Each blank is encoded in two search qubits (`1 → 00`, `2 → 01`, `3 → 10`, `4 → 11`), so a puzzle with *b* blanks has 4ᵇ candidate fillings. The reversible oracle flips the phase of valid fillings. It uses helper qubits for three-digit clue checks and for pairs of blanks in the same row, column, or box that could still share a digit. It then uncomputes those helpers back to |0⟩. The diffuser amplifies the marked states through inversion about the mean.

For the app’s unique-solution puzzles, the default search uses 12, 50, or 201 Grover rounds for Easy, Medium, or Hard, respectively. Both pruning options start off. If you enable **Prune before Grover**, classical Sudoku rules fill any cells they can determine before the search. The simulator counts valid fillings classically to choose the round count, which depends on the number of solutions.

| Simulator | What it does | Default selection |
| --- | --- | --- |
| `aer` | Simulates gates on the search and helper qubits with Qiskit Aer | Up to 18 total qubits |
| `fast` | Computes exact search-register probabilities with NumPy and samples measurements from them | Above 18 total qubits |

The NumPy simulator supports up to 10 blanks (1,048,576 candidate fillings). The tests check oracle phase marking and helper reset on an Easy preset and compare Qiskit statevector probabilities with NumPy results across several round counts.

## Example results

- In demo mode, both solvers solve **all 30 benchmark puzzles**. Backtracking takes **9–26 digit tries** per puzzle with pruning off, averaging **11.3**, **17.3**, and **22.8** tries for Easy, Medium, and Hard.
- For Hard puzzles without pruning, Grover uses **201 oracle queries** with **over 99.9% ideal success**, compared with **32,768.5 guesses** on average for blind search without replacement. Grover’s quadratic speedup applies to unstructured search over candidate fillings. Digit tries and oracle queries measure different operations.
- With the first two blanks of Easy 1, the level-1 circuit has **84 CX gates**. At **0.5% CX depolarizing noise** and **1,024 shots** per circuit, measured success goes from **96.1%** with ideal gates to **66.0%** with noise. Mitiq’s linear zero-noise extrapolation estimates **75.1%**.

## Repository layout

| Path | Contents |
| --- | --- |
| [app.py](app.py) | Streamlit app and its three tabs |
| [components/board/](components/board/) | React board, Grover visualization, and compiled bundle |
| [qsudoku/](qsudoku/) | Puzzle generation, game logic, solvers, benchmarks, and plots |
| [notebooks/](notebooks/) | Interactive walkthrough and experiment results |
| [tests/](tests/) | Unit and Streamlit integration tests |
| [docs/](docs/) | Project report and diagrams |

The final report is available as a [PDF](docs/Quantum_Sudoku_Solver-Report.pdf) and a [Word document](docs/Quantum_Sudoku_Solver-Report.docx). The project also includes [architecture and activity diagrams](docs/diagram/).
