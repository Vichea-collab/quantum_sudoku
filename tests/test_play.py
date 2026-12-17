from types import SimpleNamespace

from qsudoku.classical_solver import puzzle as p
from qsudoku.classical_solver.game import Game
from qsudoku.ui.play import UiState, apply_action, board_props


def setup(level="Easy"):
    return Game(p.PRESETS[level][0]), UiState()


def blank(g):
    return next(i for i, v in enumerate(g.values) if v == 0)


def act(g, ui, n, **kw):
    return apply_action(g, ui, {"nonce": n, **kw})


def test_digit_places_correct_value_and_counts_mistakes():
    g, ui = setup()
    i = blank(g)
    wrong = next(d for d in (1, 2, 3, 4) if d != g.puzzle.solution[i])
    assert act(g, ui, 1, type="digit", digit=wrong, sel=i)
    assert g.mistakes == 1 and ui.msg_kind == "error"
    assert act(g, ui, 2, type="digit", digit=g.puzzle.solution[i], sel=i)
    assert g.values[i] == g.puzzle.solution[i] and ui.msg_kind == "ok"


def test_same_nonce_is_ignored():
    g, ui = setup()
    i = blank(g)
    wrong = next(d for d in (1, 2, 3, 4) if d != g.puzzle.solution[i])
    act(g, ui, 7, type="digit", digit=wrong, sel=i)
    assert not act(g, ui, 7, type="digit", digit=wrong, sel=i)
    assert g.mistakes == 1


def test_digit_without_selection_or_on_given_warns():
    g, ui = setup()
    act(g, ui, 1, type="digit", digit=1, sel=None)
    assert ui.msg_kind == "warn"
    given = next(i for i, v in enumerate(g.values) if v)
    act(g, ui, 2, type="digit", digit=1, sel=given)
    assert ui.msg_kind == "warn" and g.mistakes == 0


def test_notes_mode_toggles_pencil_marks():
    g, ui = setup()
    i = blank(g)
    act(g, ui, 1, type="notes", sel=i)
    assert ui.note_mode
    act(g, ui, 2, type="digit", digit=3, sel=i)
    assert 3 in g.notes[i] and g.values[i] == 0


def test_erase_undo_autonotes_hint():
    g, ui = setup("Hard")
    i = blank(g)
    act(g, ui, 1, type="digit", digit=g.puzzle.solution[i], sel=i)
    act(g, ui, 2, type="erase", sel=i)
    assert g.values[i] == 0
    act(g, ui, 3, type="undo", sel=i)
    assert g.values[i] == g.puzzle.solution[i]
    act(g, ui, 4, type="autonotes", sel=None)
    assert any(g.notes)
    token = ui.sel_token
    act(g, ui, 5, type="hint", sel=None)
    assert g.hints_used == 1 and ui.sel_token == token + 1 and g.values[ui.sel]


def test_quantum_hint_uses_solver_result():
    g, ui = setup()
    sol = g.puzzle.solution
    fake = lambda grid: SimpleNamespace(solved=True, solution=sol, attempts=(None,) * 3, oracle_queries=17,
                                        problem=SimpleNamespace(space=256, n_blanks=4))
    act(g, ui, 1, type="qhint", sel=None)            # no solver given: nothing happens
    assert g.hints_used == 0
    i = blank(g)
    wrong = next(d for d in p.DIGITS if d != sol[i])
    act(g, ui, 2, type="digit", digit=wrong, sel=i)
    apply_action(g, ui, {"nonce": 3, "type": "qhint", "sel": i}, grover=fake)
    assert g.hints_used == 1 and ui.msg_kind == "quantum" and g.values[i] == sol[i]
    assert "3 runs" in ui.msg_text and "17 oracle queries" in ui.msg_text


def test_unknown_or_malformed_actions_are_rejected():
    g, ui = setup()
    assert not apply_action(g, ui, None)
    assert not apply_action(g, ui, {"type": "digit"})          # no nonce
    assert not act(g, ui, 1, type="explode")


def test_board_props_are_json_safe_and_complete():
    import json
    g, ui = setup()
    props = board_props(g, ui)
    json.dumps(props)
    assert len(props["values"]) == 16 and props["status"] == "playing"
    assert props["score"] is None
    assert props["remaining"]["2"] == 0          # Easy 1 already has every 2
    i = blank(g)
    for d in (1, 2, 3, 4):
        if d != g.puzzle.solution[i]:
            g.place(i, d)
    props = board_props(g, ui)
    assert props["status"] == "lost" and props["msgKind"] == "lost" and not props["running"]


def test_incorrect_entries_stay_visible_until_corrected():
    g, ui = setup()
    i, j, *_ = p.blanks(g.puzzle.grid)
    wrong = next(d for d in (1, 2, 3, 4) if d != g.puzzle.solution[i])
    other_wrong = next(d for d in p.DIGITS if d != g.puzzle.solution[j])
    act(g, ui, 1, type="digit", digit=wrong, sel=i)
    act(g, ui, 2, type="digit", digit=other_wrong, sel=j)
    props = board_props(g, ui)
    assert props["values"][i] == wrong and props["values"][j] == other_wrong
    assert props["wrong"] == [i, j]
    assert props["blanksLeft"] == props["totalBlanks"]
    assert i in props["lens"]["blanks"] and j in props["lens"]["blanks"]
    act(g, ui, 3, type="digit", digit=g.puzzle.solution[i], sel=i)
    assert board_props(g, ui)["wrong"] == [j]
    assert g.values[i] == g.puzzle.solution[i] and g.values[j] == other_wrong


def test_lens_props_follow_the_current_board():
    from qsudoku.ui.play import lens_props
    g, ui = setup()
    lens = lens_props(g)
    assert lens["N"] == 256 and lens["M"] == 1 and lens["kOpt"] == 12 and len(lens["blanks"]) == 4
    i = blank(g)
    g.place(i, g.puzzle.solution[i])
    lens = lens_props(g)
    assert lens["N"] == 64 and i not in lens["blanks"]
    for c in lens["blanks"]:
        g.place(c, g.puzzle.solution[c])
    props = board_props(g, ui)
    assert lens_props(g) is None and props["lens"] is None
    assert props["puzzleLens"]["N"] == 256 and len(props["puzzleLens"]["blanks"]) == 4
    assert props["score"] == g.score


def test_measure_action_stores_result_for_the_board():
    from qsudoku.quantum_algorithms.search import run_grover
    g, ui = setup()
    fn = lambda grid, k: run_grover(grid, iterations=k, backend="emulator", seed=1)
    apply_action(g, ui, {"nonce": 1, "type": "measure", "k": 12, "sel": None}, measure=fn)
    m = board_props(g, ui)["measure"]
    assert m["k"] == 12 and m["hit"] > 0.99
    assert any(o["ok"] and o["count"] / m["shots"] > 0.99 for o in m["outcomes"])
    assert m["key"] == "".join(map(str, g.values))

    apply_action(g, ui, {"nonce": 2, "type": "measure", "k": 0}, measure=fn)
    m = board_props(g, ui)["measure"]
    assert len(m["outcomes"]) == 9
    assert m["outcomes"][-1]["bits"] == "Other"
    assert sum(o["count"] for o in m["outcomes"]) == m["shots"]

    for cell in p.blanks(g.puzzle.grid):
        g.place(cell, g.puzzle.solution[cell])
    apply_action(g, ui, {"nonce": 3, "type": "measure", "k": 12}, measure=fn)
    m = board_props(g, ui)["measure"]
    assert m["key"] == "".join(map(str, g.puzzle.grid)) and m["hit"] > 0.99


def test_small_measurement_histogram_includes_zero_count_outcomes():
    from qsudoku.quantum_algorithms.search import run_grover
    g, ui = setup()
    for cell in p.blanks(g.puzzle.grid)[:2]:
        g.place(cell, g.puzzle.solution[cell])
    fn = lambda grid, k: run_grover(grid, iterations=k, backend="emulator", shots=8, seed=1)
    apply_action(g, ui, {"nonce": 1, "type": "measure", "k": 0}, measure=fn)
    outcomes = board_props(g, ui)["measure"]["outcomes"]
    assert [o["bits"] for o in outcomes] == [f"{x:04b}" for x in range(16)]
    assert outcomes[1]["digits"] == "21"
    assert any(o["count"] == 0 for o in outcomes)
    assert sum(o["count"] for o in outcomes) == 8


def test_new_game_request_validates_and_dedupes():
    from qsudoku.ui.play import new_game_request
    ui = UiState()
    assert new_game_request(ui, {"type": "new", "level": "Hard", "nonce": 5}) == "Hard"
    assert new_game_request(ui, {"type": "new", "level": "Hard", "nonce": 5}) is None
    assert new_game_request(ui, {"type": "new", "level": "Huge", "nonce": 6}) is None
    assert new_game_request(ui, {"type": "new", "level": [], "nonce": 7}) is None
    assert new_game_request(ui, {"type": "digit", "nonce": 8}) is None


def test_classical_hint_runs_backtracking_and_reveals_one_cell():
    g, ui = setup()
    sol = g.puzzle.solution
    i = blank(g)
    assert act(g, ui, 1, type="chint", sel=i)
    assert g.values[i] == sol[i] and g.hints_used == 1 and ui.msg_kind == "classical"
    assert "Backtracking filled" in ui.msg_text and "digit tries" in ui.msg_text and " ms)" in ui.msg_text


def test_classical_hint_does_nothing_on_a_finished_board():
    g, ui = setup()
    for cell in p.blanks(g.puzzle.grid):
        g.place(cell, g.puzzle.solution[cell])
    act(g, ui, 1, type="chint", sel=None)
    assert g.hints_used == 0
