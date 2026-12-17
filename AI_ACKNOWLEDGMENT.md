# AI Acknowledgment

**Group 7 · Quantum Sudoku Solver**

We used **OpenAI Codex (GPT-6)** to review code, generate and revise parts of the implementation, write and run tests, and help prepare the report and slides. This file records those contributions for Section 5 of the Quantum Computing course’s AI Usage Policy 2026.

## Code contributions

- **Classical solver.** Codex explained the existing backtracking and propagation in `solve()` and `propagate()`. [Solver](qsudoku/classical_solver/solver.py)
- **Grover circuit.** Codex generated clue-control logic in `_clue_controls()`, rewrote parts of `build_oracle()` to revise helper-qubit allocation, and revised `build_grover_circuit()`. [Grover circuit](qsudoku/quantum_circuit/grover.py)
- **Simulation and mitigation.** Codex revised Qiskit Aer backend and measurement code, added CX noise and transpiler comparisons, and implemented circuit folding and Mitiq zero-noise extrapolation in `_run_aer_noise_lab()`. [Simulation](qsudoku/simulation/grover.py) · [Noise experiment](qsudoku/simulation/noise.py)
- **App and tests.** Codex contributed to scoring, entry handling, the Streamlit interface, circuit and measurement displays, and regression tests. [Game](qsudoku/classical_solver/game.py) · [App](app.py) · [Tests](tests/test_quantum.py)

## Example prompts

- “make sure the qubit have used is useful and save the opt without wasting qubut , make sure it use exact as requirement” led to the oracle and helper-qubit changes.
- “wait for this sudoku game it should has win score something like this?” led to the scoring changes and related tests.

Codex ran the repository test suite, which passed all 71 tests, and reran the circuit-cost calculations used in the report and slides. Earlier project history mentions Claude, whose version and code contributions still need confirmation. [Notebook](notebooks/Quantum_Sudoku.ipynb)

**Group 7 members** — Chhoeun Venghourt, Luch Tithvichea, Heng Hakley, and Keng Puthearith. The group confirmed its use of AI and remains responsible for the submitted code and results.
