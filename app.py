"""Quantum Sudoku — play, compare solvers, and run experiments in one app.

Run:  streamlit run app.py
"""
from __future__ import annotations

import base64
import io
import random
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from PIL import Image
import streamlit as st
import streamlit.components.v1 as components

from qsudoku.classical_solver import puzzle as pz
from qsudoku.classical_solver.compare import benchmark
from qsudoku.classical_solver.game import Game
from qsudoku.classical_solver.puzzle import rc
from qsudoku.classical_solver.runtime import run_big_stack
from qsudoku.classical_solver.solver import solve as classical_solve
from qsudoku.quantum_circuit.grover import SearchProblem, build_diffuser, optimal_iterations
from qsudoku.quantum_algorithms.counting import min_counting_qubits, quantum_count
from qsudoku.quantum_algorithms.scaling import fit_exponent, grover_trials, query_scaling
from qsudoku.quantum_algorithms.search import run_grover
from qsudoku.simulation.grover import AER_QUBIT_LIMIT, circuit_stats
from qsudoku.simulation.hardware import device_experiment
from qsudoku.simulation.noise import noise_problem, run_aer_noise_lab
from qsudoku.ui import render as R
from qsudoku.ui import viz
from qsudoku.ui.play import UiState, apply_action, board_props, new_game_request

st.set_page_config(page_title="Quantum Sudoku", page_icon="⚛️", layout="wide",
                   initial_sidebar_state="collapsed")

ss = st.session_state
board_component = components.declare_component(
    "qsudoku_board", path=str(Path(__file__).parent / "components" / "board"))


def heavy(fn, *args, **kwargs):
    """Qiskit-heavy work runs on a big-stack thread."""
    return run_big_stack(fn, *args, **kwargs)


# ================================================================ state ======
def demo_mode() -> bool:
    return st.query_params.get("demo") == "1"


def init_state() -> None:
    if "game" in ss:
        return
    ss.game = Game(pz.pick_puzzle("Easy"), start_timer=False)
    ss.game_started = False
    ss.ui = UiState()


def start(level: str) -> None:
    ss.game = Game(pz.pick_puzzle(level, ss.game.puzzle))
    ss.ui = UiState(game_no=ss.ui.game_no + 1, last_nonce=ss.ui.last_nonce)
    ss.ui.say("info", f"New {level} puzzle.")


def on_board() -> None:
    """The board component sent an action (a digit, a new game, a measurement, ...)."""
    if not ss.get("game_started", True):
        return
    action = ss.get("board")
    level = new_game_request(ss.ui, action)
    if level:
        start(level)
        return
    seed = 7 if demo_mode() else None
    apply_action(ss.game, ss.ui, action,
                 grover=lambda grid: heavy(run_grover, grid, seed=seed),
                 measure=lambda grid, k: heavy(run_grover, grid, iterations=k, shots=1024, seed=seed))


# =============================================================== caching =====
@st.cache_resource(max_entries=32, show_spinner=False)
def solve_both(grid: pz.Grid, cpr: bool, gpr: bool, backend: str):
    cl = classical_solve(grid, pruning=cpr, record_trace=True)
    gr = heavy(run_grover, grid, prune=gpr, shots=1024, backend=backend, seed=7)
    return cl, gr


@st.cache_resource(max_entries=32, show_spinner=False)
def grover_spread(grid: pz.Grid, gpr: bool):
    return heavy(grover_trials, grid, trials=20, prune=gpr)


@st.cache_resource(max_entries=16, show_spinner=False)
def counting_result(grid: pz.Grid, t: int):
    return quantum_count(SearchProblem.from_grid(grid), t=t, seed=7)


@st.cache_resource(max_entries=1, show_spinner=False)
def scaling_rows():
    return heavy(query_scaling)


@st.cache_resource(max_entries=16, show_spinner=False)
def device_result(grid: pz.Grid):
    return device_experiment(SearchProblem.from_grid(grid))


def _circuit_png(grid: pz.Grid, view: str) -> tuple[bytes, int]:
    problem = SearchProblem.from_grid(grid)
    if view == "Diffuser gates":
        fig = build_diffuser(problem.n_search).draw("mpl", fold=-1, style=viz.CIRCUIT_STYLE)
    else:
        fig = viz.plot_circuit(problem, expand_oracle=(view == "Oracle gates"))
    buf = io.BytesIO()
    render_dpi = 130
    fig.savefig(buf, format="png", dpi=render_dpi, bbox_inches="tight")
    plt.close(fig)
    with Image.open(buf) as image:
        display_width = round(image.width * 80 / render_dpi)
    return buf.getvalue(), display_width


@st.cache_data(max_entries=24, show_spinner=False)
def circuit_png(grid: pz.Grid, view: str) -> tuple[bytes, int]:
    return heavy(_circuit_png, grid, view)


@st.cache_data(max_entries=24, show_spinner=False)
def cost_at(grid: pz.Grid, k: int):
    return heavy(circuit_stats, SearchProblem.from_grid(grid), k)


@st.cache_data(show_spinner=False)
def bench_rows(n: int, seed: int):
    return benchmark(n_puzzles=n, backend="emulator", seed=seed)


# ================================================================ styling =====
CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@500&family=IBM+Plex+Sans:wght@400;500;600;700&display=swap');
:root{
  --bg:#F3F5FA; --surface:#FFFFFF; --ink:#161B3D; --ink2:#4A5275; --line:#DCE1EC;
  --qubit:#3E5BDB; --amber:#E08A2E;
}
.stApp{background:var(--bg);}
.stApp, .stApp p, .stApp li, .stApp label, .stApp button, .stApp input,
.stApp h1, .stApp h2, .stApp h3, .stApp td, .stApp th, .stMarkdown{
  font-family:'IBM Plex Sans', system-ui, sans-serif; color:var(--ink);}
header[data-testid="stHeader"]{display:none;}
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"]{display:none;}
.block-container{max-width:1180px; padding:1.6rem 1.5rem 5rem;}
.app-brand{display:flex; align-items:center; gap:.75rem;}
.app-brand svg{flex:none;}
.app-brand h1{font-size:1.65rem; font-weight:700; letter-spacing:-.02em; margin:0; padding:0; line-height:1.1;}
.st-key-app_tab [role="tab"]{font-weight:600; min-height:2.75rem; padding-inline:clamp(.65rem,2vw,1.2rem);}
.st-key-app_tab [role="tab"][aria-selected="true"]{color:var(--qubit);}
iframe[title="app.qsudoku_board"]{display:block;}
.stApp .muted{color:var(--ink2);} .stApp .small{font-size:.85rem;}
[data-testid="stHeaderActionElements"]{display:none;}
[data-testid="stPopover"] button, .stButton button{border-radius:12px; border:1px solid var(--line);
  background:var(--surface); color:var(--ink); font-weight:500; min-height:2.75rem; box-shadow:none;}
[data-testid="stPopover"] button:hover, .stButton button:hover{border-color:var(--qubit); color:var(--qubit);}
/* ---------- shared readouts ---------- */
.stats{display:flex; gap:2rem; flex-wrap:wrap; margin:.2rem 0 1rem;}
.stats .k{display:block; font-size:.82rem; color:var(--ink2);}
.stats .v{display:block; font-size:1.55rem; font-weight:600; font-variant-numeric:tabular-nums;}
.panel .stats{flex-direction:column; gap:.85rem; margin:0;} .panel .stats .v{font-size:1.2rem;}
[data-testid="stDialog"]:has(.start-intro, .win-summary){align-items:safe center;}
.start-intro{margin:0; color:var(--ink2);}
.win-summary .stats{display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:.75rem;
  margin:0; padding:1rem; border-radius:14px; background:var(--bg); text-align:center;}
.win-summary .stats > :first-child .v{color:var(--qubit);}
:is(.st-key-start_game, .st-key-win_play_again) button{border-color:var(--qubit); background:var(--qubit); color:#fff;}
:is(.st-key-start_game, .st-key-win_play_again) button:hover{border-color:#2F4BC4; background:#2F4BC4; color:#fff;}
@media (max-width:380px){ .win-summary .stats{grid-template-columns:repeat(2,minmax(0,1fr));} }
.note{border-left:4px solid var(--qubit); background:var(--surface); padding:.75rem 1rem;
  border-radius:0 12px 12px 0; margin-top:1rem; font-size:.97rem; line-height:1.45;}
.note-warn{border-color:var(--amber);}

/* ---------- sections ---------- */
.sec{margin:1.2rem 0 .7rem;}
.sec h2{font-size:1.75rem; font-weight:600; letter-spacing:-.01em; margin:0; padding:0;}
.panel{background:var(--surface); border:1px solid var(--line); border-radius:14px; padding:1.25rem 1.4rem;}
.panel h3{font-size:1.1rem; font-weight:600; margin:0 0 1rem; padding:0;}
.panel .row{display:flex; gap:1.6rem; align-items:flex-start; flex-wrap:nowrap;}
.puzzle-context{display:flex; align-items:center; gap:1rem; margin-bottom:.9rem;}
.puzzle-context .mg{--mini-cell:1.45rem; font-size:.87rem;}
.puzzle-context h3{margin:0 0 .2rem;}
.puzzle-context p{margin:0;}
.comparison-summary{margin:1rem 0 .8rem;}
.comparison-summary.duo{display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:1.5rem;}
.comparison-summary.duo > div + div{border-left:1px solid var(--line); padding-left:1.5rem;}
@media (max-width:760px){
  .comparison-summary.duo{grid-template-columns:1fr; gap:1rem;}
  .comparison-summary.duo > div + div{border-left:0; border-top:1px solid var(--line); padding:1rem 0 0;}
}

/* mini read-only grid */
.mg{--mini-cell:2.4rem; display:grid; width:max-content; grid-template-columns:repeat(4,var(--mini-cell));
  border:2px solid var(--ink); border-radius:8px; overflow:hidden;}
.mg-cell{height:var(--mini-cell); display:flex; align-items:center; justify-content:center; font-weight:600;
  border-right:1px solid var(--line); border-bottom:1px solid var(--line); font-variant-numeric:tabular-nums;}
.mg-given{background:#EEF1F8;}
.mg-new.mg-qubit{color:var(--qubit);} .mg-new.mg-amber{color:var(--amber);}

/* shared box lines for 4x4 html grids */
.bx-r{border-right:2px solid var(--ink) !important;} .bx-b{border-bottom:2px solid var(--ink) !important;}
.last-c{border-right:none !important;} .last-r{border-bottom:none !important;}

/* backtracking replay */
.replay-stage{display:grid; grid-template-columns:auto minmax(0,1fr); align-items:center;
  gap:clamp(.85rem,3vw,1.75rem); padding:clamp(.75rem,2vw,1.15rem); margin-bottom:.85rem;
  border:1px solid var(--line); border-radius:12px; background:var(--bg);}
.replay-stage .mg{--mini-cell:clamp(2.35rem,4vw,3rem); background:var(--surface);}
.replay-stage .mg-cell{font-size:1.15rem;}
.replay-step{display:block; margin-bottom:.3rem; color:var(--ink2); font-size:.85rem;
  font-weight:600; font-variant-numeric:tabular-nums;}
.replay-detail p{margin:0; line-height:1.45;}
.mg-cell.mg-active{background:#E8EEFF; color:var(--qubit); box-shadow:inset 0 0 0 2px var(--qubit);}
.mg-cell.mg-clash{background:#FBE7EB; color:#A42442; box-shadow:inset 0 0 0 2px #A42442;}
.mg-cell.mg-undo{background:#FFF1DD; color:#9A570C; box-shadow:inset 0 0 0 2px #B46A16;}
@media (max-width:520px){.replay-stage{grid-template-columns:1fr;}}

/* bars */
.hb{display:grid; gap:.75rem;}
.hb-row{display:grid; grid-template-columns:7.6rem minmax(0,1fr) 4.2rem; align-items:center; gap:.7rem;}
.hb-name{font-weight:500;}
.hb-unit{display:block; color:var(--ink2); font-size:.78rem;}
.hb-track{height:.55rem; background:#EDF0F6; border-radius:999px; overflow:hidden;}
.hb-fill{display:block; height:100%; border-radius:999px;}
.hb-val{text-align:right; font-variant-numeric:tabular-nums; color:var(--ink2);}
.stApp .hb-scale{margin:.65rem 0 0; color:var(--ink2); font-size:.8rem;}

.circuit{background:#fff; border:1px solid var(--line); border-radius:14px; padding:1.2rem; overflow:auto;}
.circuit img{display:block; margin:0 auto; width:auto; max-width:100%; max-height:520px;}
.circuit.gate-detail{width:fit-content; max-width:100%; max-height:min(70vh,40rem); margin-inline:auto;
  padding:clamp(.625rem,2vw,1.2rem);}
.circuit.gate-detail img{width:var(--gate-width); max-width:max(100%,calc(var(--gate-width) * .7));
  max-height:none; height:auto;}
.circuit.gate-detail:focus-visible{outline:2px solid var(--qubit); outline-offset:2px;}

.bench-scroll{max-width:100%; overflow-x:auto;}
table.bench{width:100%; border-collapse:collapse; font-variant-numeric:tabular-nums;}
table.bench th, table.bench td{padding:.6rem .7rem; text-align:left; border-bottom:1px solid var(--line); font-size:.95rem;}
table.bench thead th{font-weight:500; color:var(--ink2); font-size:.85rem;}
.lbw{display:flex; align-items:center; gap:.5rem;} .lbw span:last-child{min-width:3.5rem;}
.lb{display:block; height:.6rem; border-radius:999px; min-width:3px;}

[data-testid="stExpander"] details{border-radius:12px; border-color:var(--line); background:var(--surface);}
@media (max-width: 640px){
  .stats{gap:1.2rem;} .panel .row{flex-wrap:wrap;}
  .comparison-summary{padding:1rem;}
  .hb-row{grid-template-columns:6.25rem minmax(0,1fr) 3.5rem; gap:.55rem;}
  .hb-name{font-size:.9rem;}
}
</style>
"""


# ============================================================== sections =====
@st.dialog("Welcome to Quantum Sudoku", dismissible=False)
def start_dialog() -> None:
    st.markdown('<p class="start-intro">Fill every row, column, and 2×2 box with the digits 1–4.</p>',
                unsafe_allow_html=True)
    if st.button("Start", key="start_game", type="primary", width="stretch"):
        ss.game_started = True
        st.rerun()


@st.dialog("Puzzle solved!", icon=":material/emoji_events:")
def win_dialog(game: Game, score: int) -> None:
    summary = R.stats([("Score", f"{score:,}"), ("Time", game.clock()),
                       ("Mistakes", str(game.mistakes)), ("Hints", str(game.hints_used))])
    st.markdown(f'<div class="win-summary">{summary}</div>', unsafe_allow_html=True)
    view, again = st.columns(2)
    if view.button("View board", width="stretch"):
        st.rerun()
    if again.button("Play again", key="win_play_again", type="primary", width="stretch"):
        start(game.puzzle.level)
        st.rerun()


def play_area(active: bool) -> None:
    g: Game = ss.game
    props = board_props(g, ss.ui)
    props["level"] = g.puzzle.level
    props["running"] = active and props["running"]
    board_component(props=props, key="board", on_change=on_board, default=None)
    score = props["score"]
    if active and score is not None and ss.get("win_dialog_game") != ss.ui.game_no:
        ss.win_dialog_game = ss.ui.game_no
        win_dialog(g, score)


def solve_section(active: bool) -> None:
    puzzle = ss.game.puzzle
    grid = puzzle.grid
    head, opts = st.columns([5, 1.3], vertical_alignment="center")
    head.markdown(R.section_head("Solver comparison"), unsafe_allow_html=True)
    with opts.popover("Settings", use_container_width=True):
        cpr = st.toggle("Prune before backtracking", value=False,
                        help="Fill cells that the rules determine before searching.")
        gpr = st.toggle("Prune before Grover", value=False,
                        help="Fill cells the rules determine. This often solves the board.")
        n_q = SearchProblem.from_grid(grid, gpr).n_qubits
        if n_q <= AER_QUBIT_LIMIT:
            backend = st.radio("Grover simulator", ["auto", "aer", "emulator"], horizontal=True,
                               help="Aer simulates every gate. The emulator runs the oracle's gates on every possible filling, then applies the diffuser.")
        else:
            backend = "emulator"
            st.caption(f"Oracle emulator selected for this {n_q}-qubit circuit.")

    if not active:
        return

    st.markdown(
        '<div class="panel puzzle-context">' + R.mini_grid(grid)
        + f'<div><h3>Current puzzle · {R.esc(puzzle.level)}</h3>'
        f'<p class="muted">{puzzle.n_blanks} blanks. Both solvers start from these clues.</p></div></div>',
        unsafe_allow_html=True,
    )
    with st.spinner("Solving…"):
        cl, gr = solve_both(grid, cpr, gpr, backend)
        spread = grover_spread(grid, gpr)
    sp = gr.problem
    left, right = st.columns(2, gap="medium")
    with left:
        st.markdown(
            '<div class="panel"><h3>Backtracking</h3><div class="row">'
            f'{R.mini_grid(cl.solution or grid, grid, "qubit")}'
            + R.stats([("Digits tried", f"{cl.tries}"), ("Steps back", f"{cl.backtracks}"),
                       ("Time", f"{cl.elapsed * 1000:.2f} ms")])
            + "</div></div>", unsafe_allow_html=True)
    with right:
        body = (R.mini_grid(gr.solution, grid, "amber") if gr.solution else
                '<p class="muted">No valid filling was measured.</p>')
        st.markdown(
            '<div class="panel"><h3>Grover\'s search</h3><div class="row">' + body
            + R.stats([("Oracle queries", f"{gr.oracle_queries}"),
                       ("Runs", f"{len(gr.attempts)}"),
                       ("Time (simulated)", f"{gr.elapsed * 1000:.1f} ms"),
                       ("Qubits", f"{sp.n_search} + {sp.n_flags} helpers"),
                       ("Simulator", "Qiskit Aer" if gr.backend == "aer" else
                        "Oracle emulator" if gr.backend == "emulator" else "none needed")])
            + "</div></div>", unsafe_allow_html=True)

    effort = ""
    if sp.n_blanks:
        blind = sp.reference_blind_guesses     # reference baseline: uses the brute-force count
        effort = ('<div><h3>Search effort</h3>'
                  + R.effort_bars([("Backtracking", cl.tries, "digits tried", R.QUBIT),
                                   ("Grover", gr.oracle_queries, "oracle queries", R.AMBER),
                                   ("Blind guessing", blind,
                                    "guesses on average (reference: uses the brute-force solution count)",
                                    "#AEB5CB")])
                  + "</div>")
    # BBHT stops at the first valid measurement, so this is 1 / runs when it solves.
    g_runs = max(len(gr.attempts), 1)
    g_valid = sum(a.valid for a in gr.attempts) if gr.attempts else int(gr.solved)
    st.markdown(
        f'<div class="panel comparison-summary{" duo" if effort else ""}">'
        '<div><h3>Valid measurements per run</h3>'
        + R.solver_bars([("Backtracking", 1.0 if cl.solved else 0.0, R.QUBIT,
                          f"{int(cl.solved)} of 1 run"),
                         ("Grover", g_valid / g_runs, R.AMBER,
                          f"{g_valid} of {g_runs} run{'s' if g_runs != 1 else ''}")])
        + "</div>" + effort + "</div>",
        unsafe_allow_html=True)
    st.caption("Backtracking always does the same steps, and its one run ends on the solution. Grover is "
               "probabilistic: each run measures one random filling and checks it against the rules, so most "
               "runs measure a wrong filling. Over "
               f"{spread.trials} repeats, Grover solved within the query budget in "
               f"{round(spread.solved_rate * spread.trials)}/{spread.trials}, using "
               f"{spread.mean_queries:.0f} ± {spread.std_queries:.0f} oracle queries.")
    if gr.attempts:
        with st.expander("Grover runs"):
            st.table(pd.DataFrame([{
                "Run": i, "Rounds k": a.rounds, "Measured digits": "".join(map(str, sp.values(a.outcome))),
                "Valid": "Yes" if a.valid else "No",
            } for i, a in enumerate(gr.attempts, 1)]).set_index("Run"))
    for n in gr.notes:
        st.markdown(R.note("warn", R.esc(n)), unsafe_allow_html=True)

    if cl.trace:
        with st.expander("Replay backtracking", key="replay_backtracking"):
            replay_panel(grid, cl.trace, cpr)


@st.fragment
def replay_panel(grid: pz.Grid, trace, cpr: bool) -> None:
    """Update backtracking replay steps in place without rerunning the whole page."""
    n = len(trace)
    step = st.slider("Replay step", 0, n, 1, key=f"replay_{pz.to_string(grid)}_{cpr}")
    g_now, text = replay(grid, trace, step)
    active = trace[step - 1] if step else None
    st.markdown('<div class="replay-stage">' + R.mini_grid(g_now, grid, active=active)
                + '<div class="replay-detail" role="status">'
                f'<span class="replay-step">Step {step} of {n}</span><p>{R.esc(text)}</p>'
                '</div></div>', unsafe_allow_html=True)


def replay(grid: pz.Grid, trace, upto: int) -> tuple[pz.Grid, str]:
    g = list(grid)
    text = "The starting puzzle."
    for s in trace[:upto]:
        r, c = rc(s.cell)
        where = f"row {r + 1}, column {c + 1}"
        if s.kind == "prune":
            g[s.cell], text = s.value, f"The rules decide {s.value} for {where}."
        elif s.kind == "try":
            text = f"Try {s.value} in {where}."
        elif s.kind == "clash":
            text = f"{s.value} clashes with its row, column or box in {where}."
        elif s.kind == "place":
            g[s.cell], text = s.value, f"Place {s.value} in {where}."
        elif s.kind == "undo":
            g[s.cell], text = 0, f"Dead end: take {s.value} back out of {where}."
    return tuple(g), text


def circuit_section() -> None:
    grid = ss.game.puzzle.grid
    sp = SearchProblem.from_grid(grid)
    k = optimal_iterations(sp.space, 1)        # the original puzzle has one solution by construction
    view = st.radio("Circuit view", ["Overview", "Oracle gates", "Diffuser gates"],
                    horizontal=True, key="grover_circuit_view")
    image, display_width = circuit_png(grid, view)
    png = base64.b64encode(image).decode()
    diagram = {
        "Overview": "Grover circuit diagram",
        "Oracle gates": "Expanded oracle circuit",
        "Diffuser gates": "Expanded diffuser circuit",
    }[view]
    frame = 'class="circuit"'
    if view != "Overview":
        frame = (f'class="circuit gate-detail" role="region" aria-label="{diagram}" tabindex="0" '
                 f'style="--gate-width:{display_width}px"')
    st.markdown(f'<div {frame}><img alt="{diagram}" '
                f'src="data:image/png;base64,{png}"></div>',
                unsafe_allow_html=True)
    qubits = f"{sp.n_search} search qubits (two per blank) and {sp.n_flags} oracle helper qubits."
    captions = {
        "Overview": f"{qubits} One Grover round shown. Estimates below use {k} fixed rounds.",
        "Oracle gates": f"{qubits} The oracle flips the phase of valid fillings and uncomputes its checks.",
        "Diffuser gates": (f"The diffuser reflects amplitudes about their mean on the {sp.n_search} "
                           "search qubits."),
    }
    st.caption(captions[view])
    st.markdown(f"### Estimates for {k} rounds")
    s = cost_at(grid, k)
    resources = {
        "Resource": ["Total qubits", "Search qubits", "Helper qubits", "Two-qubit gates", "Circuit depth",
                     "Aer available"],
        "Value": [str(s.qubits), str(s.search_qubits), str(s.flag_qubits), f"{s.total_cx:,}", f"{s.total_depth:,}",
                  "Yes" if s.qubits <= AER_QUBIT_LIMIT else "—"],
    }
    st.table(pd.DataFrame(resources).set_index("Resource"))
    st.caption("Gate counts and depth are estimated from one transpiled round.")


def noise_section(active: bool) -> None:
    with st.expander("Aer noise experiment"):
        st.caption("Two blanks · CX depolarizing noise")
        with st.form("aer_noise"):
            error = st.slider("CX error rate (%)", 0.0, 2.0, 0.5, 0.1, format="%.2f%%")
            submitted = st.form_submit_button("Run experiment")
        if not active:
            return
        problem = noise_problem(ss.game.puzzle)
        key = (problem.grid, error)
        if submitted:
            with st.spinner("Comparing optimization levels and fitting ZNE…"):
                results = run_aer_noise_lab(problem, error / 100)
            ss.aer_noise_lab_result = (key, results)
        previous = ss.get("aer_noise_lab_result")
        if previous is None or previous[0] != key:
            return

        comparisons, mitigation = previous[1]
        result = comparisons[1]
        ideal, noisy, mitigated = st.columns(3)
        ideal.metric("Ideal success", f"{result.success_rate(result.ideal):.1%}")
        noisy.metric("Noisy success", f"{result.success_rate(result.noisy):.1%}")
        mitigated.metric("ZNE estimate", f"{mitigation.estimate:.1%}")
        data = pd.DataFrame({
            "Bitstring": [f"{x:0{result.problem.n_search}b}" for x in range(result.problem.space)],
            "Ideal": [result.ideal.get(x, 0) for x in range(result.problem.space)],
            "Noisy": [result.noisy.get(x, 0) for x in range(result.problem.space)],
        }).melt(id_vars="Bitstring", var_name="Condition", value_name="Shots")
        data["Share"] = data["Shots"] / result.shots
        conditions = ["Ideal", "Noisy"]
        st.vega_lite_chart(
            data,
            {
                "mark": "bar",
                "encoding": {
                    "x": {"field": "Bitstring", "type": "nominal"},
                    "xOffset": {"field": "Condition", "type": "nominal", "sort": conditions},
                    "y": {
                        "field": "Share", "type": "quantitative", "title": "Share of shots",
                        "scale": {"domain": [0, 1]},
                        "axis": {"format": ".0%", "tickCount": 6},
                    },
                    "color": {
                        "field": "Condition", "type": "nominal",
                        "scale": {"domain": conditions, "range": ["#3E5BDB", "#E08A2E"]},
                        "legend": {"orient": "bottom", "title": None},
                    },
                    "tooltip": [
                        {"field": "Bitstring", "type": "nominal"},
                        {"field": "Condition", "type": "nominal"},
                        {"field": "Share", "type": "quantitative", "title": "Share of shots", "format": ".1%"},
                        {"field": "Shots", "type": "quantitative", "format": ",d"},
                    ],
                },
            },
            width="stretch",
            height=340,
            alt="Percentage of ideal and noisy measurement shots for each bitstring.",
        )
        st.caption(f"Level 1 · {result.shots:,} shots per circuit · {result.iterations} Grover rounds")

        st.markdown("#### Transpiler optimization")
        st.table(pd.DataFrame([{
            "Level": row.optimization_level,
            "Depth": row.depth,
            "CX gates": row.cx_gates,
            "Ideal success": f"{row.success_rate(row.ideal):.1%}",
            "Noisy success": f"{row.success_rate(row.noisy):.1%}",
        } for row in comparisons]).set_index("Level"))

        st.markdown("#### Linear zero-noise extrapolation")
        st.caption("Mitiq makes the noise stronger on purpose (1×, 3×, 5×), fits a line through the results, "
                   "and estimates the success rate with zero noise.")
        st.table(pd.DataFrame([{
            "Noise scale": f"{sample.scale}×",
            "CX gates": sample.cx_gates,
            "Measured success": f"{sample.success:.1%}",
        } for sample in mitigation.samples]).set_index("Noise scale"))


def counting_section(active: bool) -> None:
    with st.expander("Quantum counting"):
        st.caption("Quantum counting uses phase estimation to estimate how many fillings are valid, so the "
                   "number of rounds comes from a quantum circuit instead of a classical count.")
        grid = ss.game.puzzle.grid
        sp = SearchProblem.from_grid(grid)
        t_min = min_counting_qubits(sp.space)
        t_max = min(7, AER_QUBIT_LIMIT - sp.n_qubits)
        if t_max < t_min:
            st.caption(f"This puzzle needs at least {t_min} counting qubits plus its {sp.n_qubits} circuit "
                       f"qubits. That is too wide for quantum counting on a laptop simulator (limit "
                       f"{AER_QUBIT_LIMIT} qubits). Try an Easy puzzle.")
            return
        with st.form("quantum_counting"):
            if t_max > t_min:
                t = st.slider("Counting qubits t", t_min, t_max, t_min,
                              help=f"At least {t_min}: we need 2^t ≥ π·√N to find a single solution.")
            else:
                t = t_min
                st.caption(f"{t} counting qubits")
            submitted = st.form_submit_button("Run quantum counting")
        if not active:
            return
        if submitted:
            with st.spinner("Running phase estimation…"):
                ss.counting = ((grid, t), counting_result(grid, t))
        previous = ss.get("counting")
        if previous is None or previous[0] != (grid, t):
            return
        r = previous[1]
        estimate, rounds, outcome = st.columns(3)
        estimate.metric("Estimated solutions", f"{r.rounded} (≈ {r.estimate:.2f})")
        rounds.metric("Suggested rounds", f"{r.suggested_rounds}")
        outcome.metric("Most frequent outcome", f"{r.best} of {2 ** r.t}")
        st.bar_chart(pd.DataFrame({"Shots": [r.counts.get(b, 0) for b in range(2 ** r.t)]},
                                  index=pd.Index(range(2 ** r.t), name="Counting register")))
        st.caption(f"{r.shots:,} shots · M ≈ N·sin²(π·b/2^t) with N = {sp.space:,}")


def scaling_section(active: bool) -> None:
    with st.expander("Query scaling"):
        st.caption("BBHT Grover runs on puzzles with 2–8 blanks (3 puzzles × 20 runs each, oracle emulator).")
        with st.form("query_scaling"):
            submitted = st.form_submit_button("Run scaling experiment")
        if not active:
            return
        if submitted:
            ss.scaling_ran = True
        if not ss.get("scaling_ran"):
            return
        with st.spinner("Running Grover on every puzzle size…"):
            rows = scaling_rows()
        spaces = [r.space for r in rows]
        grover, blind = st.columns(2)
        grover.metric("Grover exponent", f"{fit_exponent(spaces, [r.grover_mean for r in rows]):.2f}",
                      help="Growth rate a in queries ≈ N^a. Grover in theory: 0.5.")
        blind.metric("Blind-guessing exponent", f"{fit_exponent(spaces, [r.blind_mean for r in rows]):.2f}",
                     help="Growth rate a in guesses ≈ N^a. Blind guessing in theory: 1.")
        fig = viz.plot_query_scaling(rows)
        st.pyplot(fig)
        plt.close(fig)
        st.caption("Grover's advantage is over unstructured search, like blind guessing. Backtracking uses "
                   "the structure of Sudoku, so it is not a fair comparison for Grover.")


def device_section(active: bool) -> None:
    with st.expander("Device noise"):
        st.caption("Two blanks · the same Grover circuit, without noise and on a model of a real IBM chip")
        with st.form("device_noise"):
            submitted = st.form_submit_button("Run on IBM device model")
        if not active:
            return
        problem = noise_problem(ss.game.puzzle)
        if submitted:
            with st.spinner("Transpiling for the device and simulating its noise…"):
                ss.device = (problem.grid, device_result(problem.grid))
        previous = ss.get("device")
        if previous is None or previous[0] != problem.grid:
            return
        exp = previous[1]
        st.table(pd.DataFrame([{
            "Grover rounds": run.rounds,
            "Two-qubit gates": run.two_qubit_gates,
            "Depth": run.depth,
            "Ideal Aer": f"{run.success(problem, run.ideal):.1%}",
            "IBM device model": f"{run.success(problem, run.noisy):.1%}",
        } for run in exp.runs]).set_index("Grover rounds"))
        st.caption(f"{exp.backend_name} · {exp.runs[0].shots:,} shots per circuit · the model uses the real "
                   "chip's measured gate, readout and decoherence errors and its qubit layout.")


def levels_section(active: bool) -> None:
    st.markdown(R.section_head("Solver benchmark"), unsafe_allow_html=True)
    with st.form("solver_benchmark"):
        opts, action = st.columns([3, 1], vertical_alignment="bottom")
        n = opts.select_slider("Puzzles per level", [3, 5, 10], value=10 if demo_mode() else 5)
        submitted = action.form_submit_button("Run benchmark", width="stretch")
    if not active:
        return
    if submitted:
        ss.benchmark_size = n
        ss.benchmark_seed = random.randrange(1_000_000)     # new random puzzles on every run
    n = ss.get("benchmark_size")
    if n is None:
        return
    seed = ss.benchmark_seed
    st.caption(f"{n} random puzzles per difficulty level (seed {seed}). "
               f"Run benchmark(n_puzzles={n}, seed={seed}) to repeat it.")
    with st.spinner("Solving puzzles…"):
        st.markdown(R.bench_table(bench_rows(n, seed)), unsafe_allow_html=True)


# ================================================================== main =====
def main() -> None:
    init_state()
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown('''<div class="app-brand">
      <svg width="38" height="38" viewBox="0 0 38 38" aria-hidden="true">
        <rect x="1.5" y="1.5" width="35" height="35" rx="9" fill="#161B3D" />
        <rect x="8" y="8" width="9.5" height="9.5" rx="2" fill="#FFFFFF" />
        <rect x="20.5" y="8" width="9.5" height="9.5" rx="2" fill="#3E5BDB" />
        <rect x="8" y="20.5" width="9.5" height="9.5" rx="2" fill="#3E5BDB" />
        <rect x="20.5" y="20.5" width="9.5" height="9.5" rx="2" fill="#E08A2E" />
      </svg><h1>Quantum Sudoku</h1></div>''', unsafe_allow_html=True)
    play, compare, experiments = st.tabs(["Play", "Compare", "Experiments"],
                                         key="app_tab", on_change="rerun")
    started = ss.get("game_started", True)
    playing = started and play.open
    if playing:
        ss.game.resume()
    else:
        ss.game.pause()
    with play:
        play_area(playing)
    with compare:
        solve_section(compare.open)
    with experiments:
        circuit = st.expander("Grover circuit", key="circuit_details", on_change="rerun")
        if experiments.open and circuit.open:
            with circuit:
                circuit_section()
        noise_section(experiments.open)
        counting_section(experiments.open)
        scaling_section(experiments.open)
        device_section(experiments.open)
        levels_section(experiments.open)
    if not started:
        start_dialog()


main()
