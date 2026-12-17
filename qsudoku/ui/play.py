"""Play-area controller: turns UI actions into Game moves and Game state into board props.

Kept free of Streamlit so it can be unit-tested. The board component sends actions like
{"type": "digit", "digit": 3, "sel": 5, "nonce": 17}; `apply_action` updates the Game and the
UI state; `board_props` is everything the component needs to draw itself.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from ..classical_solver.game import Game
from ..classical_solver.puzzle import CELLS, DIGITS, LEVELS, PEERS, rc
from ..classical_solver.solver import solve

GroverFn = Callable[[tuple[int, ...]], object]          # grid -> GroverResult
MeasureFn = Callable[[tuple[int, ...], int], object]    # (grid, rounds) -> GroverResult


@dataclass
class UiState:
    sel: int | None = None
    sel_token: int = 0            # bumped when the server moves the selection (e.g. a hint)
    note_mode: bool = False
    msg_kind: str = "info"
    msg_text: str = "Select a cell, then enter a digit."
    last_nonce: int = -1
    game_no: int = 0              # bumped on every new game so the board resets its local state
    measure: dict | None = None   # last measurement result for Grover's view

    def say(self, kind: str, text: str) -> None:
        self.msg_kind, self.msg_text = kind, text

    def select(self, cell: int | None) -> None:
        self.sel = cell
        self.sel_token += 1


def new_game_request(ui: UiState, action: dict | None) -> str | None:
    """Return the requested difficulty for a new game action with a fresh nonce."""
    if not isinstance(action, dict) or action.get("type") != "new":
        return None
    nonce = action.get("nonce")
    if not isinstance(nonce, int) or nonce == ui.last_nonce:
        return None
    level = action.get("level")
    if not isinstance(level, str) or level not in LEVELS:
        return None
    ui.last_nonce = nonce
    return level


def _where(i: int) -> str:
    r, c = rc(i)
    return f"row {r + 1}, column {c + 1}"


def apply_action(game: Game, ui: UiState, action: dict | None, grover: GroverFn | None = None,
                 measure: MeasureFn | None = None) -> bool:
    """Apply one action. Returns False if it was a repeat (same nonce) or malformed."""
    if not isinstance(action, dict):
        return False
    nonce = action.get("nonce")
    if not isinstance(nonce, int) or nonce == ui.last_nonce:
        return False
    ui.last_nonce = nonce

    sel = action.get("sel")
    ui.sel = sel if isinstance(sel, int) and 0 <= sel < CELLS else None
    kind = action.get("type")

    if kind == "digit":
        _digit(game, ui, int(action.get("digit", 0)))
    elif kind == "erase":
        if ui.sel is None or not game.erase(ui.sel):
            ui.say("warn", "Select a cell you filled to erase it.")
        else:
            ui.say("info", "Cell cleared.")
    elif kind == "undo":
        if not game.undo():
            ui.say("warn", "Nothing to undo yet.")
        else:
            ui.say("info", "Undid the last move.")
    elif kind == "notes":
        ui.note_mode = not ui.note_mode
        ui.say("info", "Notes on." if ui.note_mode else "Notes off.")
    elif kind == "autonotes":
        game.auto_notes()
        ui.say("info", "Candidate notes added.")
    elif kind == "hint":
        h = game.hint(prefer=ui.sel)
        if h:
            cell, _, why = h
            ui.select(cell)
            ui.say("info", why)
    elif kind == "chint":
        _classical_hint(game, ui)
    elif kind == "qhint":
        _quantum_hint(game, ui, grover)
    elif kind == "measure":
        _measure(game, ui, measure, action.get("k"))
    else:
        return False
    return True


def _digit(game: Game, ui: UiState, d: int) -> None:
    if d not in DIGITS or game.over:
        return
    i = ui.sel
    if i is None:
        ui.say("warn", "Select a cell first, then press a number.")
        return
    if game.is_given(i):
        ui.say("warn", "That cell is part of the puzzle and can't be changed.")
        return
    if ui.note_mode:
        game.toggle_note(i, d)
        return
    res = game.place(i, d)
    if res == "wrong":
        ui.say("error", f"Incorrect digit. Mistake {game.mistakes} of {game.max_mistakes}.")
    elif res == "ok":
        ui.say("ok", "Correct.")


def _classical_hint(game: Game, ui: UiState) -> None:
    """Backtracking on the current board, the classical counterpart of the quantum hint."""
    grid = game.solver_grid
    cells = [i for i, v in enumerate(grid) if v == 0]
    if game.over or not cells:
        return
    res = solve(grid)
    if not res.solved:
        ui.say("warn", "Backtracking found no valid filling for this board.")
        return
    cell = ui.sel if ui.sel in cells else cells[0]
    game.reveal(cell, res.solution[cell])
    ui.select(cell)
    ui.say("classical", f"Backtracking filled {_where(cell)} after {res.tries} digit tries "
                        f"({res.elapsed * 1000:.2f} ms).")


def _quantum_hint(game: Game, ui: UiState, grover: GroverFn | None) -> None:
    grid = game.solver_grid
    cells = [i for i, v in enumerate(grid) if v == 0]
    if game.over or not cells or grover is None:
        return
    res = grover(grid)
    if not res.solved:
        ui.say("warn", "No valid filling measured. Try again.")
        return
    cell = ui.sel if ui.sel in cells else cells[0]
    game.reveal(cell, res.solution[cell])
    ui.select(cell)
    ui.say("quantum", f"Grover filled {_where(cell)} after {len(res.attempts)} runs "
                       f"({res.oracle_queries} oracle queries).")


def _measure(game: Game, ui: UiState, measure: MeasureFn | None, k) -> None:
    grid = game.solver_grid if not all(game.solver_grid) else game.puzzle.grid
    if measure is None or not isinstance(k, int) or k < 0 or all(grid):
        return
    res = measure(grid, k)
    problem = res.problem
    if problem.space <= 16:
        counts = [(x, res.counts.get(x, 0)) for x in range(problem.space)]
    else:
        counts = sorted(res.top_outcomes[:8])
    outcomes = [
        {"bits": f"{x:0{problem.n_search}b}", "digits": "".join(map(str, problem.values(x))),
         "count": count, "ok": problem.is_valid_outcome(x)}
        for x, count in counts
    ]
    other = res.shots - sum(count for _, count in counts)
    if other:
        outcomes.append({"bits": "Other", "digits": "", "count": other, "ok": False})
    ui.measure = {"key": "".join(map(str, grid)), "k": k, "shots": res.shots, "outcomes": outcomes,
                  "hit": res.success_probability,
                  "backend": "Qiskit Aer" if res.backend == "aer" else "Oracle emulator"}


def _lens_for_grid(grid: tuple[int, ...]) -> dict | None:
    from ..quantum_circuit.grover import SearchProblem, optimal_iterations
    from ..simulation.emulator import oracle_marks
    from ..simulation.grover import AER_QUBIT_LIMIT, digit_counts

    if all(grid):
        return None
    sp = SearchProblem.from_grid(grid)
    sol, non = digit_counts(sp)
    m = int(oracle_marks(sp).sum())          # the simulator's count, for this visualisation
    k_opt = optimal_iterations(sp.space, max(m, 1))
    return {
        "key": "".join(map(str, grid)),
        "blanks": list(sp.blanks),
        "N": sp.space, "M": m,
        "sol": sol.tolist(), "non": non.tolist(),
        "kOpt": k_opt, "kMax": max(2 * k_opt + 2, 6),
        "searchQubits": sp.n_search, "helperQubits": sp.n_flags,
        "aer": sp.n_qubits <= AER_QUBIT_LIMIT,
    }


def lens_props(game: Game) -> dict | None:
    """Data for Grover's view of the CURRENT board: the browser turns it into probabilities."""
    return _lens_for_grid(game.solver_grid)


def board_props(game: Game, ui: UiState) -> dict:
    """JSON-safe description of the play area for the board component."""
    status = game.status
    if status == "won":
        msg = ("won", f"Solved in {game.clock()}.")
    elif status == "lost":
        msg = ("lost", "Game over. Start a new game to try again.")
    else:
        msg = (ui.msg_kind, ui.msg_text)
    grid = game.solver_grid
    lens = _lens_for_grid(grid)
    return {
        "values": list(game.values),
        "given": [game.is_given(i) for i in range(CELLS)],
        "notes": [sorted(n) for n in game.notes],
        "conflicts": sorted(game.conflicts_now()),
        "wrong": [i for i, v in enumerate(game.values) if v and not grid[i]],
        "peers": [sorted(PEERS[i]) for i in range(CELLS)],
        "sel": ui.sel,
        "selToken": ui.sel_token,
        "noteMode": ui.note_mode,
        "remaining": {str(d): game.remaining(d) for d in DIGITS},
        "mistakes": game.mistakes,
        "maxMistakes": game.max_mistakes,
        "hints": game.hints_used,
        "score": game.score,
        "blanksLeft": grid.count(0),
        "totalBlanks": game.puzzle.n_blanks,
        "elapsed": round(game.elapsed, 2),
        "running": status == "playing",
        "status": status,
        "msgKind": msg[0],
        "msgText": msg[1],
        "gameId": ui.game_no,
        "lens": lens,
        "puzzleLens": _lens_for_grid(game.puzzle.grid) if lens is None else None,
        "measure": ui.measure,
    }
