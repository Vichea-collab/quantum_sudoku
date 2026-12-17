# AI Acknowledgment

**Group 7 · Quantum Sudoku Solver**

This file follows Section 5 of the Quantum Computing course’s AI Usage Policy 2026, which asks us to record which parts of the code received AI assistance.

We used **OpenAI Codex (GPT-6)** while building our 4×4 Sudoku project, which compares classical backtracking with Grover’s search. Earlier project records also mention Claude. Its version and specific contributions are unconfirmed.

**Labels used below**

- **AI-assisted** means Codex helped write or revise parts of the code or materials.
- **AI-generated** means Codex wrote the specific code identified in the entry.
- **Explanation only** means the recorded use was to explain existing code.

## Summary

| Area | Label |
| --- | --- |
| Classical backtracking and constraint propagation | Explanation only |
| Grover oracle clue-check code | AI-generated |
| Grover oracle helper qubits and circuit assembly | AI-assisted |
| Qiskit Aer simulation and noise mitigation | AI-assisted |
| Sudoku game and Streamlit interface | AI-assisted |
| Submission materials | AI-assisted |

## 1. Classical Sudoku solver

**Label** — Explanation only

**File** — [`qsudoku/classical_solver/solver.py`](qsudoku/classical_solver/solver.py)

Codex explained how `solve()` backtracks when a digit breaks a Sudoku rule and how `propagate()` fills cells whose values can be determined from the current board.

## 2. Grover circuit

**File** — [`qsudoku/quantum_circuit/grover.py`](qsudoku/quantum_circuit/grover.py)

- **Clue checks (AI-generated).** Codex wrote the clue-control logic in `_clue_controls()`, which checks candidate digits against fixed clues.
- **Helper qubits and circuit assembly (AI-assisted).** Codex revised parts of `build_oracle()` to adjust how helper qubits are allocated and helped revise `build_grover_circuit()`.

## 3. Qiskit Aer simulation and noise mitigation

**Label** — AI-assisted

**Files** — [`qsudoku/simulation/grover.py`](qsudoku/simulation/grover.py), [`qsudoku/simulation/noise.py`](qsudoku/simulation/noise.py)

Codex helped revise how Qiskit Aer runs and measures the circuit. It also helped implement the CX gate noise experiment, compare transpiler optimization levels, and add circuit folding and zero-noise extrapolation with Mitiq.

## 4. Sudoku game and Streamlit interface

**Label** — AI-assisted

**Files** — [`qsudoku/classical_solver/game.py`](qsudoku/classical_solver/game.py), [`qsudoku/ui/play.py`](qsudoku/ui/play.py), [`app.py`](app.py)

Codex helped revise scoring and player input handling and worked on the circuit and measurement displays.

## 5. Submission materials

**Label** — AI-assisted

**Related files** — [Project diagrams](docs/diagram/)

Codex helped prepare the diagrams, report, and slides.

## Example prompts

- “make sure the qubit have used is useful and save the opt without wasting qubut , make sure it use exact as requirement” led to the oracle and helper-qubit changes.
- “wait for this sudoku game it should has win score something like this?” led to the scoring changes.

The members of Group 7 (Chhoeun Venghourt, Luch Tithvichea, Heng Hakley, and Keng Puthearith) take responsibility for the submitted work.
