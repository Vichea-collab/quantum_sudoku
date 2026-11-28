# Quantum Sudoku Solver

A playable 4×4 Sudoku with two solvers that attack the same puzzle: a **classical backtracking** solver and a **Grover quantum search** built in Qiskit and run on Qiskit Aer. Group 7 · Quantum Computing.

## Set up

On a new machine (Python 3.13):

```bash
python3.13 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## Run it

Run these commands from the project root.

```bash
.venv/bin/streamlit run app.py        # the app
.venv/bin/jupyter lab notebooks/      # the notebook (Quantum_Sudoku.ipynb)
.venv/bin/python -m pytest -q tests   # the test suite
```

## The app (one page)

Everything follows the puzzle you are playing.

**At the top: one board, two views.**

- **Your board.** The app starts with a random Easy puzzle. Choose Easy, Medium, or Hard for a puzzle with 4, 6, or 8 empty cells. **New game** draws another puzzle at the current level. Play with the mouse or the keyboard: arrows move, 1–4 fill, N notes, Backspace erase, Z undo, H hint. Notes show as a 2×2 grid. Hints explain *why*. **Quantum hint** runs Grover on your current board and reveals a cell. Three mistakes allowed; the board lights up when you win.

  Win scores start at 100 points per blank. The final score deducts one point per second, 50 per mistake, and 75 per hint, down to zero.
- **Grover's view** (press G). The same board, drawn as pencil marks whose size follows how likely each digit is after *k* rounds of Grover's search on **your current board**. Drag the rounds slider, click the curve, or press ▶ to watch the right digits grow from 25% to almost 100% (and fade again if you go past the best number of rounds). **Measure** shows a vertical histogram of sampled bitstrings from Qiskit Aer or NumPy, with a choice of shot counts or percentages. Large searches show the eight most frequent bitstrings and group the rest under Other. Scrubbing is instant because Grover's state only ever holds two amplitudes, so every round has a closed-form answer (tested against the full simulation).

**Below, computed automatically:**

| Section | What it shows |
|---|---|
| **Solver comparison** | Backtracking and Grover on the same puzzle, with answers, search effort, success rates, and a backtracking replay. Settings cover pruning, shots, and simulator. |
| **Grover circuit** | Qiskit diagram, oracle gates, and circuit estimates. |
| **Solver benchmark** | A batch of random puzzles per level solved both ways. |

Design: IBM Plex Sans (Qiskit's typeface), the colours from the proposal slides (navy, qubit blue, measurement amber, oracle magenta), HTML/SVG charts that match the page, and a layout that works down to phone width.

## How the quantum solver works

- **Encoding.** Each blank holds 1–4 in 2 qubits (`1→00 … 4→11`).
- **Oracle.** One helper qubit per rule — *two blanks that see each other must differ* and *a blank must not equal a clue that sees it*. A flag goes up when its rule is broken; the oracle flips the sign of the state when no flag is up, then undoes the checks.
- **Diffuser.** Inversion about the mean.
- **Rounds.** `round(π/(4θ) − ½)` with `sin θ = √(M/N)`: **12 / 50 / 201** for Easy / Medium / Hard.

## Two backends — be aware of this

| Backend | What it simulates | When |
|---|---|---|
| `aer` | The real gate-level circuit (search + helper qubits) on Qiskit Aer | Automatic up to 18 qubits (Easy, ~1 s) |
| `fast` | Only the search register with NumPy: oracle = sign flip on valid fillings, diffuser = inversion about the mean | Medium and Hard (23–39 qubits) |

Gate-level Aer on Medium took about **45 minutes** on the development machine and Hard does not fit in memory, which is why `fast` exists. The tests check that, on Easy, the circuit and `fast` give identical probabilities (difference below 1e-9) and that the oracle flips exactly the valid fillings. The Circuit Viewer still draws and costs out the real circuit for every level.

## What the numbers say (honestly)

Backtracking solves these 4×4 puzzles in roughly 10–30 tries by pruning branches that break the rules. Grover's query advantage applies to unstructured search (201 oracle queries versus about 32,768 guesses on Hard). Grover returns a solution when at least one shot measures a valid filling. The app's solver comparison and notebook §12 show both approaches, and notebook §13 simulates how gate noise affects the result.

## Layout

```
quantum_sudoku/
  app.py                  Streamlit app (one page)
  components/board/       the top of the page: app bar, board with both views, controls (HTML + JS, no build step)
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
