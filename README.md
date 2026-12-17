# Quantum Sudoku Solver

In this project we solve 4×4 Sudoku in two ways: classical backtracking and Grover's quantum search. You can play the puzzle, compare the two solvers on the same board, and look at what the quantum part really does. This includes a search that never knows the answer in advance, quantum counting, how the cost grows with puzzle size (about √N), and what noise does on a model of a real IBM quantum computer. The project has a Streamlit app with a React board, and a Jupyter notebook that explains each step. Section 17 of the notebook lists the parts that go beyond our course lessons and explains them simply.

Group 7 · Quantum Computing

## Quick start

You need **Python 3.12**. Run these commands from the project folder. All Python packages and their versions are listed in [requirements.txt](requirements.txt).

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m streamlit run app.py
```

Then open the local link that Streamlit prints. On Windows, create the environment with `py -3.12 -m venv .venv` and use `.venv\Scripts\python.exe` instead of `.venv/bin/python`.

Every level gives a new random puzzle, and **New game** never gives the same board twice in a row. This is also true in [demo mode](http://localhost:8501/?demo=1), which only fixes Grover's random seed so that a hint gives the same result each time. The benchmark in Experiments also uses new random puzzles on every run and shows its seed. The numbers in our report come from fixed inputs, and the notebook uses the same inputs, so they can be reproduced: the benchmark is `benchmark(n_puzzles=10, seed=100)`, and the noise results use the Easy 1 preset (`PRESETS["Easy"][0]`).

### Notebook and tests

Start JupyterLab from the project folder, then open [Quantum_Sudoku.ipynb](notebooks/Quantum_Sudoku.ipynb) with the Python 3 kernel from `.venv`.

```bash
.venv/bin/python -m jupyterlab notebooks/
```

Run all the tests with pytest:

```bash
.venv/bin/python -m pytest -q tests
```

### Rebuild the React board

The built board is already in the repository, so the app works with only the Python setup above. If you change [the board source](components/board/src/), install Node.js and npm, then rebuild it:

```bash
npm ci --prefix components/board
npm run build --prefix components/board
```

## Using the app

- **Play** starts with a random Easy puzzle. Choose Easy (4 blanks), Medium (6 blanks) or Hard (8 blanks) to get a new puzzle with exactly one solution. When the board is selected, use the arrow keys to move, `1`–`4` to enter a digit, `N` for notes, `Backspace` to erase, `Z` to undo, and `H` for a hint from the rules.
  - **Classical hint** runs backtracking on your board and fills one cell. It shows how many digits it tried and how long it took.
  - **Quantum hint** runs Grover's search (BBHT) on your board and fills one cell once it measures a valid answer. It shows how many runs and oracle queries it needed.
  - The game ends after 3 mistakes. The timer pauses when you leave the Play tab. A win gives 100 points per starting blank, minus 1 per second, 50 per mistake and 75 per hint (never below 0).
- **Grover's view** opens from Play (press `G` when the board is selected). Move the round slider, or click the curve, to see how the probability of each digit changes. **Step** goes through the stages one by one: prepare, oracle, diffuser, measure. **Reset** goes back to the start, and **Measure** runs 1,024 shots and shows a histogram.
- **Compare** runs both solvers on the original puzzle. Backtracking always does the same thing. Grover uses BBHT search, which never knows how many solutions there are, so we show how many oracle queries and runs it needed, a **Grover runs** table (rounds, measured digits, valid or not), and the spread over 20 repeated runs. **Valid measurements per run** shows that backtracking always gets the answer in its one run, while most Grover runs measure a wrong filling. Each solver shows its time. Grover's time is marked *simulated* because it is the time to simulate the circuit on a normal computer, not the speed of a real quantum computer. **Replay backtracking** shows the search step by step. **Settings** has the optional pruning switches and the simulator choice for small circuits.
- **Experiments** shows the circuit, the gates inside the oracle, and how big the circuit gets after transpiling.
  - The **Aer noise experiment** compares Qiskit optimization levels 0–3 on a small two-blank problem, and uses Mitiq to estimate the success rate with zero noise.
  - **Quantum counting** estimates how many solutions there are with phase estimation (Easy puzzles only, up to 18 qubits).
  - **Query scaling** shows how the number of oracle queries grows with the puzzle size, and fits the growth rate.
  - **Device noise** runs 0 to 3 rounds on `FakeBrisbane`, a model of a real IBM chip.
  - The **solver benchmark** compares both solvers with blind guessing on 3, 5 or 10 puzzles per level.

## How Grover's search works in our project

Each blank uses two qubits (`1 → 00`, `2 → 01`, `3 → 10`, `4 → 11`), so a puzzle with *b* blanks has 4ᵇ possible fillings. The oracle flips the sign (phase) of every filling that follows the Sudoku rules. Some checks need helper qubits, and the oracle resets them to |0⟩ at the end. The diffuser then makes the marked fillings more likely.

Our search never knows the answer in advance. We use **BBHT** search (Boyer, Brassard, Høyer, Tapp):
1. Pick a random number of rounds k below a limit m.
2. Measure one shot.
3. Check only that measured filling against the Sudoku rules (`SearchProblem.is_valid_outcome`).
4. If it is wrong, make m 6/5 bigger (up to √N) and try again.

The search stops after 9·⌈√N⌉ oracle queries and then says the board probably has no solution. One of our tests makes the brute-force answer raise an error during the search, to prove that the search never reads it.

**Quantum counting** estimates the number of solutions M with phase estimation on the Grover operator. On Easy puzzles, with at least 6 counting qubits (2^t ≥ π·√N), it finds M = 1, which gives the same 12 rounds as a known M. Medium and Hard need 8 or more counting qubits on top of their circuit. That is more than our 18-qubit simulator limit, so the app does not run them instead of giving a wrong M.

If you turn on **Prune before Grover**, the Sudoku rules fill the cells they can decide before the quantum search starts. This is a hybrid step, and it is off by default.

| Simulator | What it does | When the app uses it |
| --- | --- | --- |
| `aer` | Simulates every gate on the search and helper qubits with Qiskit Aer | Up to 18 qubits in total |
| `emulator` | Runs the oracle circuit's own X/CX/CCX/MCX gates on every possible filling, then applies the diffuser with NumPy | Above 18 qubits |

The oracle emulator works for up to 10 blanks (1,048,576 fillings). This includes Hard circuits with up to 34 qubits, which are too big for a normal state-vector simulator. Our tests check that the oracle marks the right fillings and resets its helper qubits, that the emulator gives the same probabilities as Qiskit's statevector on Easy and Medium, and that the emulator marks the same fillings as a brute-force check on every preset.

The **Device noise** experiment compiles the circuit for `FakeBrisbane` (from `qiskit-ibm-runtime`). It is a copy of a real 127-qubit IBM chip, with its qubit connections, its two-qubit gate (ECR) and its measured error rates. We simulate the circuit with and without this noise. No IBM account is needed.

## Results

- With `benchmark(n_puzzles=10, seed=100)`, both solvers solve **all 30 benchmark puzzles**. Backtracking needs on average **11.3**, **17.3** and **22.8** digit tries for Easy, Medium and Hard. BBHT Grover needs on average **17.9**, **98.4** and **339.1** oracle queries. Blind guessing needs on average **128.5**, **2,048.5** and **32,768.5** guesses.
- Grover is probabilistic. Over 20 runs on Hard 1, BBHT used **419 ± 182** oracle queries (from 179 to 848). Backtracking does the same 12 tries on Easy 1 every time.
- For puzzles with 2 to 8 blanks, the fitted growth rates are **0.62** for Grover (theory: 0.5), **0.99** for blind guessing and **0.20** for backtracking. Grover's quadratic speedup is over unstructured search like blind guessing. Backtracking does better because it uses the structure of Sudoku.
- Quantum counting with 6 counting qubits estimates **1**, **2** and **0** solutions for Easy 1, a board with two solutions, and a board with conflicting clues.
- On the `FakeBrisbane` device model (two blanks of Easy 1, 1,024 shots), the success rate after 0–3 rounds is **6.2%, 30.3%, 40.0%, 32.2%**, compared with 6.5%, 45.8%, 90.1%, 96.1% without noise. Because of the noise, the best number of rounds goes from 3 down to 2.
- With the first two blanks of Easy 1, the level-1 circuit has **84 CX gates**. With **0.5% CX noise** and **1,024 shots**, the success rate drops from **96.1%** (no noise) to **66.0%**. Mitiq's zero-noise extrapolation estimates **75.1%**.

See [docs/feedback-response.md](docs/feedback-response.md) for what we changed after our lecturer's feedback.

## Project layout

| Path | What is inside |
| --- | --- |
| [app.py](app.py) | The Streamlit app and its three tabs |
| [components/board/](components/board/) | The React board, Grover's view and the built bundle |
| [qsudoku/](qsudoku/) | Puzzle generation, game logic, solvers, benchmarks and plots |
| [qsudoku/quantum_algorithms/](qsudoku/quantum_algorithms/) | BBHT search, quantum counting and scaling experiments |
| [qsudoku/simulation/](qsudoku/simulation/) | The Aer backend, the oracle emulator, the IBM device model and the noise experiments |
| [notebooks/](notebooks/) | The step-by-step notebook with all experiment results |
| [tests/](tests/) | Unit tests and Streamlit app tests |
| [docs/](docs/) | Our report and diagrams |

Our final report is available as a [PDF](docs/Quantum_Sudoku_Solver-Report.pdf) and a [Word document](docs/Quantum_Sudoku_Solver-Report.docx). We also made [architecture and activity diagrams](docs/diagram/).
