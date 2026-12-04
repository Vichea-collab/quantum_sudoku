# Quantum Sudoku Solver

A playable 4×4 Sudoku with two solvers that attack the same puzzle: a **classical backtracking** solver and a **Grover quantum search** built in Qiskit and run on Qiskit Aer. Group 7 · Quantum Computing.

## Set up

Use Python 3.12 for the Mitiq noise mitigation lab.

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## Run it

Run these commands from the project root.

```bash
.venv/bin/streamlit run app.py        # the app
.venv/bin/jupyter lab notebooks/      # the notebook (Quantum_Sudoku.ipynb)
.venv/bin/python -m pytest -q tests   # the test suite
```

Streamlit serves the included React board bundle. Run these commands after editing the JSX source.

```bash
npm ci --prefix components/board
npm run build --prefix components/board
```

## The app

Play, Compare, and Experiments share the active puzzle. Your progress is saved within the session, and the timer pauses while you visit another tab.

**Play** has one board with two views.

- **Your board.** The app starts with a random Easy puzzle. Choose Easy, Medium, or Hard for a puzzle with 4, 6, or 8 empty cells. **New game** draws another puzzle at the current level. Play with the mouse or the keyboard: arrows move, 1–4 fill, N notes, Backspace erase, Z undo, H hint. Notes show as a 2×2 grid. Hints explain *why*. **Quantum hint** runs Grover on your current board and reveals a cell. Three mistakes allowed; the board lights up when you win.

  Win scores start at 100 points per blank. The final score deducts one point per second, 50 per mistake, and 75 per hint, down to zero.
- **Grover's view** (press G). The board's pencil marks show the probability of each digit after *k* rounds. Drag the rounds slider, click the curve, or press ▶. **Reset** prepares the uniform state. **Step** applies the oracle, then the diffuser, and measures after the optimal number of rounds. The oracle changes phases, so the visible probabilities update after the diffuser. **Measure** samples the current round and displays a vertical histogram of bitstrings. Large searches group lower-frequency outcomes under Other.

| Tab | What it shows |
|---|---|
| **Compare** | Backtracking and Grover on the same original clues, with answers, search effort, success rates, and a backtracking replay. Settings cover pruning and simulator. |
| **Experiments** | Open **Grover circuit** to inspect gates and resource estimates. Run the **Aer noise experiment** to compare transpiler optimization levels and see Mitiq's zero-noise estimate. Use **Run benchmark** to solve a batch of random puzzles with both solvers. |

Design: IBM Plex Sans (Qiskit's typeface), the colours from the proposal slides (navy, qubit blue, measurement amber, oracle magenta), HTML/SVG charts that match the page, and a layout that works down to phone width.

## How the quantum solver works

- **Encoding.** Each blank holds 1–4 in 2 qubits (`1→00 … 4→11`).
- **Oracle.** Checks clue constraints and ensures neighboring blanks differ. It reuses the search wires for blanks with one or two allowed digits. It allocates helper flags for blanks with three allowed digits and for peer pairs whose allowed digits overlap. It flips the phase only when every check passes, then reverses the checks.
- **Diffuser.** Inversion about the mean.
- **Rounds.** `round(π/(4θ) − ½)` with `sin θ = √(M/N)`: **12 / 50 / 201** for Easy / Medium / Hard.

## Two backends — be aware of this

| Backend | What it simulates | When |
|---|---|---|
| `aer` | The gate-level circuit (search and helper qubits) on Qiskit Aer | Automatic up to 18 qubits |
| `fast` | Ideal Grover amplitudes on the search register with NumPy | Circuits above the automatic cutoff |

The tests check that the circuit agrees with NumPy on Easy and that the phase oracle returns its helper flags to zero.

## What the numbers say (honestly)

Backtracking solves these 4×4 puzzles in roughly 10–30 tries by pruning branches that break the rules. Grover's query advantage applies to unstructured search (201 oracle queries versus about 32,768 guesses on Hard). Grover returns a solution when at least one shot measures a valid filling. The app and notebook compare both solvers and simulate how gate noise affects the result.

## Layout

```
quantum_sudoku/
  app.py                  Streamlit app (one page)
  components/board/       React board, game controls, and interactive Grover charts inside Streamlit
  qsudoku/
    puzzle.py             grid model, units, generator, presets
    classical.py          backtracking + constraint propagation, step trace
    quantum.py            encoding, oracle, diffuser, Grover, Aer + fast backends
    game.py               game rules (notes, hints, mistakes, undo, timer)
    play.py               turns board actions into moves, and game state into board props
    compare.py            side-by-side comparison and benchmark
    viz.py                circuit drawing + matplotlib charts (used by the notebook)
    render.py             HTML pieces for the sections below the board (panels, bars, tables)
    runtime.py            big-stack thread for Qiskit/Aer inside Streamlit (macOS)
  notebooks/Quantum_Sudoku.ipynb
  tests/                  pytest suite
  .streamlit/config.toml  theme
  requirements.txt        pinned versions
```

## Notes

- Puzzles up to 10 blanks can be searched (4¹⁰ ≈ 1M fillings).
- If a puzzle has several solutions, Grover's round count is tuned for the known number of solutions (in practice that number would come from quantum counting).
- The "Classical pre-pass" option fills every cell the rules can decide before Grover runs. On 4×4 that usually leaves nothing to search, so it is off by default.
