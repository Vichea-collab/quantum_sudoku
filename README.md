# Quantum Sudoku Solver

A playable 4×4 Sudoku web application, Jupyter research notebook, and experimental testbed comparing **classical backtracking** against **Grover's quantum search** built with Qiskit, Qiskit Aer, Mitiq, Streamlit, and React.

Group 7 · Quantum Computing

---

## Tech Stack

- **Quantum & Simulation:** Python 3.12, Qiskit (`2.6.1`), Qiskit Aer (`0.18.0`), Mitiq (`1.1.0`), NumPy (`2.2.6`), Matplotlib (`3.11.2`)
- **Web Application & UI:** Streamlit (`1.67.0`), React (`19.3.1`), React DOM (`19.3.1`), `esbuild` (`0.28.2`), HTML/CSS/SVG
- **Analysis & QA:** JupyterLab (`4.6.6`), pandas (`2.3.3`), pytest (`9.2.0`) — **70 passing tests**

---

## Set up

Use **Python 3.12** for Qiskit, Qiskit Aer, and the Mitiq Zero-Noise Extrapolation (ZNE) lab.

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## Run it

Run these commands from the project root:

```bash
.venv/bin/streamlit run app.py        # launch the web app
.venv/bin/jupyter lab notebooks/      # open the walkthrough notebook (Quantum_Sudoku.ipynb)
.venv/bin/python -m pytest -q tests   # run the automated test suite (70 tests)
```

Streamlit serves the compiled React board bundle (`components/board/board.bundle.js`). Rebuild it after editing JSX files in `components/board/src/`:

```bash
npm ci --prefix components/board
npm run build --prefix components/board
```

---

## The App (`Play` · `Compare` · `Experiments`)

`Play`, `Compare`, and `Experiments` share the active puzzle across a three-tab Streamlit interface (`app.py`). Progress is preserved within the session, and the timer pauses automatically when you switch tabs.

### 1. Play Tab (React Board + Grover's View)
- **Your board:** Starts with a random **Easy** (4 blanks), **Medium** (6 blanks), or **Hard** (8 blanks) puzzle. Play with mouse or keyboard (`Arrows` move, `1–4` fill, `N` notes, `Backspace` erase, `Z` undo, `H` rule hint, **Quantum hint** runs Grover on the current board and reveals one cell). Three mistakes are allowed, and solving opens a win-summary dialog.
  - Win scoring starts at 100 points per blank, minus 1 point per second, 50 per mistake, and 75 per hint (floored at 0).
- **Grover's view** (press `G`): Visualizes closed-form per-cell digit probabilities after *k* Grover rounds. Scrub the slider, click the success probability curve, press ▶ to animate, **Step** through *H / Oracle / Diffuser / Measure*, **Reset** to uniform superposition, or click **Measure** for a 1,024-shot histogram.

### 2. Compare Tab
- Side-by-side comparison of **Backtracking** and **Grover's search** on the same starting clues, showing solutions, digit tries / oracle queries, success rates, log-scale search effort, settings (classical/Grover pruning toggle and simulator selection), and an interactive **Replay backtracking** step slider.

### 3. Experiments Tab
- **Grover circuit:** Toggle between the boxed (`H | Oracle | Diffuser | Measure`) and expanded gate-level oracle circuit, plus transpiled qubit/CX gate/depth estimates for the full round count.
- **Aer noise experiment (Mitiq ZNE lab):** Simulates a 2-blank subproblem under configurable CX depolarizing noise (`0.0%–2.0%`), compares Qiskit transpiler optimization levels **0–3**, and runs Mitiq's `LinearFactory` Zero-Noise Extrapolation across **1×, 3×, and 5×** unitary circuit folding.
- **Solver benchmark:** Solves batches of 3, 5, or 10 random puzzles per difficulty tier across both solvers and blind guessing.

---

## How the Quantum Solver Works

- **Encoding:** Each blank cell holds digits `1–4` in 2 qubits (`1→00`, `2→01`, `3→10`, `4→11`), spanning `2b` search qubits and `4^b` candidate fillings.
- **Domain-Aware Reversible Phase Oracle:**
  - Reuses the 2-qubit search wires directly for clue constraints with **1 or 2 allowed digits** (`_clue_controls`).
  - Allocates helper flag qubits only for blanks with **3 allowed digits** and overlapping peer pairs (`oracle_pairs`, where allowed digit domains intersect).
  - Applies multi-controlled *Z* when every check passes, then reverses all compute gates to restore every helper flag to `|0⟩`.
- **Diffuser & Rounds:** Inversion about the mean (`H → X → MCZ → X → H`) repeated `round(π/(4θ) − ½)` times with `sin θ = √(M/N)` (**12 / 50 / 201** rounds for Easy / Medium / Hard).

---

## Dual Simulation Backends

| Backend | What it simulates | When selected |
|---|---|---|
| `aer` | Gate-level circuit (search + helper qubits) on Qiskit Aer | `auto` up to **18 total qubits** (Easy 1: `10q`, Medium 1: `16q`) |
| `fast` | Exact search-register amplitudes with NumPy | Circuits above 18 qubits (Hard 1: `30q`) |

Unit tests verify `build_oracle` uncomputation across every assignment and confirm that Qiskit `Statevector` circuit probabilities match NumPy `simulate_fast` within `1e-9`.

---

## What the Numbers Say

Classical backtracking with constraint propagation solves 4×4 Sudoku presets and benchmark puzzles in roughly **9–26 digit tries** by exploiting row, column, and 2×2 box structure directly. Grover's quadratic speedup applies to unstructured black-box search (**201 oracle queries** vs. **32,768 average blind guesses** on Hard, with `>99.9%` ideal success at `k_opt`). Under depolarizing gate noise on a two-blank subproblem (`84` CX gates at optimization level 1, `0.5%` CX error), Aer measured success drops from **96.1%** (ideal) to **66.0%**, while Mitiq linear ZNE extrapolates a mitigated estimate of **75.1%**.

---

## Repository Layout

```text
quantum_sudoku/
  app.py                              Three-tab Streamlit web application (Play, Compare, Experiments)
  components/board/
    package.json                      React 19 + esbuild build configuration
    index.html                        Custom component host HTML/CSS
    board.bundle.js                   Compiled React bundle served by Streamlit
    src/                              React source (index.jsx, play.jsx, grover.jsx)
  qsudoku/
    puzzle.py                         4x4 grid model, peer units, generator, presets
    classical.py                      Backtracking + singles propagation + trace replay
    quantum.py                        Encoding, domain-aware oracle, diffuser, Aer/NumPy, noise & Mitiq ZNE
    game.py                           Game rules, notes, hints, mistakes, timer, scoring
    play.py                           Board action dispatcher and React props builder
    compare.py                        Side-by-side comparison and multi-level benchmark
    viz.py                            Shared Matplotlib circuit, graph, histogram, and effort plots
    render.py                         HTML/CSS rendering helpers for Streamlit panels and tables
    runtime.py                        256 MB big-stack thread wrapper for Qiskit/Aer on macOS
  notebooks/
    Quantum_Sudoku.ipynb              49-cell interactive notebook walkthrough & experiments
  docs/
    Quantum_Sudoku_Solver-Report.docx Final project report (Word)
    Quantum_Sudoku_Solver-Report.pdf  Exported project report (PDF)
    Quantum-Sudoku-App-Demo*.mp4      Recorded application demo videos (1.0x & 1.5x)
    diagram/                          System architecture & activity diagrams (SVG + PNG)
  slides/
    index.html, deck.css, deck.js     Interactive HTML presentation deck & media assets
    *.pdf                             Exported presentation slide decks
  output/
    pdf/, pptx/                       Exported Group 7 presentation decks (PDF & editable PPTX)
    quantum-sudoku-app-benchmark.png  Captured application benchmark chart
  tests/                              70 automated unit & Streamlit AppTest integration tests
  .streamlit/config.toml              Streamlit theme configuration
  requirements.txt                    Pinned Python 3.12 dependencies
```

---

## Notes

- Puzzles up to `10` blanks (`4^10 ≈ 1M` candidate fillings) can be simulated cleanly in `fast` mode.
- Optimal Grover round calculation assumes known solution multiplicity *M* (in general, unknown *M* requires quantum counting or exponential-backoff round schedules).
- Classical pruning (`Prune before Grover`) is off by default so Grover searches the full unpruned blank cells rather than letting deterministic rules solve Easy boards trivially.
