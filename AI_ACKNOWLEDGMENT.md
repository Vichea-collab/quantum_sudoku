# AI Acknowledgment

**Group 7 · Quantum Sudoku Solver**

We used **OpenAI Codex (GPT-6)** to generate and revise parts of the Python implementation, write and run tests, explain solver behavior, and prepare parts of the report and presentation. This acknowledgment records the affected code for Section 5 of the Quantum Computing course’s AI Usage Policy 2026.

## Scope of recorded edits

We counted 46 of 138 top-level functions and class methods in `app.py` and `qsudoku/` with at least two retained lines in their bodies matching code added in recorded Codex edits. The count includes partial rewrites. Earlier project history also mentions Claude. Its version and affected code still need confirmation.

## Code generated or revised

| Component | Functions or methods | Codex contribution |
| --- | --- | --- |
| Classical backtracking | `solve()`, `propagate()` | Reviewed the existing recursive search, row, column and box checks, and propagation. [Solver source](qsudoku/classical_solver/solver.py) |
| Grover circuit | `SearchProblem.oracle_pairs`, `SearchProblem.n_flags`, `_clue_controls()`, `build_oracle()`, `build_grover_circuit()` | Generated clue-control logic and rewrote parts of the oracle to use search qubits directly for some checks and allocate helper qubits where needed. The oracle computes the constraint controls, applies a conditional phase flip, and uncomputes the checks. Codex also revised circuit assembly. [Circuit source](qsudoku/quantum_circuit/grover.py) |
| Simulation | `_aer_counts()`, `run_grover()` | Wrote the Qiskit Aer count helper and revised how the runner selects a backend and processes measured candidates. [Simulation source](qsudoku/simulation/grover.py) |
| Noise and error mitigation | `noise_problem()`, `_noise_simulator()`, `_compare_aer_noise()`, `_run_aer_noise_lab()`, `run_aer_noise_lab()` | Added or revised the two-blank experiment setup, CX depolarizing noise model, and Qiskit transpiler comparisons at levels 0–3. Implemented unitary folding at scales 1, 3, and 5 and linear zero-noise extrapolation using Mitiq. [Noise experiment source](qsudoku/simulation/noise.py) |
| Game and interface | `Game.score`, `Game.place()`, `Game.solver_grid`, `_measure()`, `play_area()`, `solve_section()`, `circuit_section()`, `noise_section()` | Added scoring and revised incorrect-entry handling, the board passed to the solver, the measurement display, and the Streamlit sections for comparison, circuit viewing, and the noise experiment. [Game source](qsudoku/classical_solver/game.py) · [UI source](qsudoku/ui/play.py) · [Streamlit app](app.py) |
| Visualization | `plot_constraint_graph()`, `mini_grid()`, `_bar_row()` | Added or revised the constraint graph and the rendering of Sudoku boards and comparison bars. [Plot source](qsudoku/ui/viz.py) · [Rendering source](qsudoku/ui/render.py) |
| Tests | `test_oracle_marks_only_solutions_and_restores_helpers()`, `test_circuit_matches_fast_simulator_exactly()`, `test_noise_lab_compares_all_levels_and_fits_scaled_cx_noise()` | Added or revised regression tests for oracle phase marking, helper-qubit reset, agreement between the Qiskit statevector and NumPy simulation, and the noise experiment. [Quantum tests](tests/test_quantum.py) |

## Example prompts

| Original prompt | How the output was used |
| --- | --- |
| “make sure the qubit have used is useful and save the opt without wasting qubut , make sure it use exact as requirement” | Revised helper-qubit allocation and oracle controls. |
| “ok do it and update the frontend the app too if need” | Implemented the Aer noise and mitigation experiment and connected it to the app. |
| “wait for this sudoku game it should has win score something like this?” | Added game scoring and related tests. |
| “i want to know my project use bruteforce or not” | Reviewed the existing classical solver and the exhaustive candidate check used by the NumPy simulation. |

## Verification and project materials

- Codex ran the repository’s test suite. All 71 tests passed. The suite covers known Sudoku solutions, oracle marking and uncomputation, simulator agreement, backend selection, and the noise and mitigation flow. [Classical tests](tests/test_classical.py) · [Quantum tests](tests/test_quantum.py) · [App tests](tests/test_app.py)
- Codex reran `circuit_stats()` for Easy 1, Medium 1, and Hard 1 to check the reported qubit counts and estimated CX totals. Codex also helped revise report formatting, diagrams, and references and prepare presentation slides and figures. [Notebook](notebooks/Quantum_Sudoku.ipynb) · [Circuit statistics source](qsudoku/simulation/grover.py)

**Group 7 members** — Chhoeun Venghourt, Luch Tithvichea, Heng Hakley, and Keng Puthearith. The group confirmed its use of AI and remains responsible for the submitted code and results.
