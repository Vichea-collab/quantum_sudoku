# Quantum Sudoku Solver

Group 7 · Quantum Computing

We solve a 4×4 Sudoku in two ways:

- **Backtracking** (classical): try digits one by one, and go back when a digit breaks a rule.
- **Grover's search** (quantum): put every possible answer in superposition, make the right answers more likely, then measure.

Our project has two parts:

- **An app** where you can play Sudoku and compare the two solvers.
- **A notebook** that explains every step, with experiments.

## How to run it

You need **Python 3.12**. Open a terminal in the project folder and run:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m streamlit run app.py
```

Then open the link that Streamlit shows.

On Windows, use `py -3.12 -m venv .venv` and `.venv\Scripts\python.exe` instead.

**Open the notebook:**

```bash
.venv/bin/python -m jupyterlab notebooks/
```

Then open `Quantum_Sudoku.ipynb`.

**Run the tests:**

```bash
.venv/bin/python -m pytest -q tests
```

**Change the board (optional):** the board is made with React and is already built. You only need Node.js if you change files in `components/board/src/`. Then run:

```bash
npm ci --prefix components/board
npm run build --prefix components/board
```

## What is in the app

The app has three tabs.

**1. Play**

- Pick Easy (4 empty cells), Medium (6) or Hard (8). Every game is a new random puzzle with one answer.
- Keys: arrows to move, `1`–`4` to type a digit, `N` for notes, `Backspace` to erase, `Z` to undo, `H` for a hint.
- **Classical hint**: backtracking fills one cell and shows how many digits it tried.
- **Quantum hint**: Grover fills one cell and shows how many runs it needed.
- You lose after 3 mistakes. You get more points if you finish fast and use fewer hints.
- **Grover's view** (press `G`): see how the chance of each digit changes after every Grover round.

**2. Compare**

- Both solvers solve the same puzzle.
- Backtracking does the same steps every time.
- Grover is random. Each run measures one answer and checks it. Most runs give a wrong answer, so Grover needs several runs.
- Grover's time says *simulated*, because we run it on a normal laptop, not on a real quantum computer.

**3. Experiments**

- See one Grover round, then switch to see the gates inside the oracle or the diffuser.
- See how many gates the full circuit needs.
- **Noise**: see how errors in the gates lower the success rate, and how Mitiq can fix part of it.
- **Quantum counting**: find how many answers a puzzle has with a quantum circuit (Easy only).
- **Query scaling**: see how the work grows when the puzzle gets bigger.
- **Device noise**: run the circuit on a model of a real IBM chip (`FakeBrisbane`). No IBM account is needed.
- **Benchmark**: compare the solvers on many puzzles.

## How our Grover search works

1. Each empty cell uses **2 qubits**: `1 = 00`, `2 = 01`, `3 = 10`, `4 = 11`.
2. The **oracle** marks every filling that follows the Sudoku rules.
3. The **diffuser** makes the marked fillings more likely.
4. We **measure** one filling and check it with the Sudoku rules.

Grover does **not** know the answer before it starts. We use a version called **BBHT**: it picks a random number of rounds, measures once, and checks the result. If the result is wrong, it tries again with a few more rounds.

We use two simulators:

| Simulator | What it does | When |
| --- | --- | --- |
| Qiskit Aer | Runs every gate of the real circuit | Up to 18 qubits |
| Oracle emulator | Runs our oracle's gates on every possible filling (faster) | More than 18 qubits |

## Our results

Both solvers found the right answer for **all 30 test puzzles**. Average work for each level:

| Solver | Easy | Medium | Hard |
| --- | --- | --- | --- |
| Backtracking (digits tried) | 11.3 | 17.3 | 22.8 |
| Grover (oracle queries) | 17.9 | 98.4 | 339.1 |
| Blind guessing (guesses) | 128.5 | 2,048.5 | 32,768.5 |

- Grover needs far fewer steps than blind guessing. Its work grows like **√N**, and blind guessing grows like **N** (we measured 0.62 and 0.99).
- Backtracking is still the fastest on a 4×4 Sudoku, because it uses the Sudoku rules to skip wrong answers.
- **Noise matters.** On the IBM chip model, 2 Grover rounds worked best (40.0%), not 3, because every extra round adds more noisy gates.
- With 0.5% gate noise, the success rate dropped from **96.1%** to **66.0%**. Mitiq brought it back up to about **75.1%**.

To get the same numbers again, the notebook uses fixed inputs: `benchmark(n_puzzles=10, seed=100)` and the Easy 1 puzzle (`PRESETS["Easy"][0]`).

[docs/feedback-response.md](docs/feedback-response.md) explains what we changed after our lecturer's feedback.

## Project folders

| Folder | What is inside |
| --- | --- |
| `app.py` | The app |
| `components/board/` | The game board (React) |
| `qsudoku/` | Our Python code: puzzles, solvers, Grover, noise |
| `notebooks/` | The notebook |
| `tests/` | The tests |
| `docs/` | Our report ([PDF](docs/Quantum_Sudoku_Solver-Report.pdf), [Word](docs/Quantum_Sudoku_Solver-Report.docx)) and [diagrams](docs/diagram/) |
