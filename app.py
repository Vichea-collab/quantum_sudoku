"""Quantum Sudoku — one page: play the puzzle, solve it both ways, look inside Grover's search.

Run:  streamlit run app.py
"""
from __future__ import annotations

import base64
import io
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from qsudoku import puzzle as pz
from qsudoku import render as R
from qsudoku import viz
from qsudoku.classical import solve as classical_solve
from qsudoku.compare import benchmark
from qsudoku.game import Game
from qsudoku.play import UiState, apply_action, board_props, new_game_request
from qsudoku.puzzle import new_puzzle, rc
from qsudoku.quantum import (AER_QUBIT_LIMIT, SearchProblem, circuit_stats,
                             compare_aer_noise, optimal_iterations, run_grover)
from qsudoku.runtime import run_big_stack

st.set_page_config(page_title="Quantum Sudoku", page_icon="⚛️", layout="wide",
                   initial_sidebar_state="collapsed")

ss = st.session_state
board_component = components.declare_component(
    "qsudoku_board", path=str(Path(__file__).parent / "components" / "board"))


def heavy(fn, *args, **kwargs):
    """Qiskit-heavy work runs on a big-stack thread (see qsudoku.runtime)."""
    return run_big_stack(fn, *args, **kwargs)


# ================================================================ state ======
def init_state() -> None:
    if "game" in ss:
        return
    ss.game = Game(new_puzzle("Easy"))
    ss.ui = UiState()


def start(level: str) -> None:
    puzzle = new_puzzle(level)
    while puzzle.grid == ss.game.puzzle.grid:
        puzzle = new_puzzle(level)
    ss.game = Game(puzzle)
    ss.ui = UiState(game_no=ss.ui.game_no + 1, last_nonce=ss.ui.last_nonce)
    ss.ui.say("info", f"New {level} puzzle.")


def on_board() -> None:
    """The board component sent an action (a digit, a new game, a measurement, ...)."""
    action = ss.get("board")
    level = new_game_request(ss.ui, action)
    if level:
        start(level)
        return
    apply_action(ss.game, ss.ui, action,
                 grover=lambda grid: heavy(run_grover, grid, shots=256),
                 measure=lambda grid, k: heavy(run_grover, grid, iterations=k, shots=1024))


# =============================================================== caching =====
@st.cache_resource(max_entries=32, show_spinner=False)
def solve_both(grid: pz.Grid, cpr: bool, gpr: bool, backend: str):
    cl = classical_solve(grid, pruning=cpr, record_trace=True)
    gr = heavy(run_grover, grid, prune=gpr, shots=1024, backend=backend, seed=7)
    return cl, gr


def _circuit_png(grid: pz.Grid, expand: bool) -> bytes:
    fig = viz.plot_circuit(SearchProblem.from_grid(grid), expand_oracle=expand)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=130, bbox_inches="tight")
    plt.close(fig)
    return buf.getvalue()


@st.cache_data(max_entries=24, show_spinner=False)
def circuit_png(grid: pz.Grid, expand: bool) -> bytes:
    return heavy(_circuit_png, grid, expand)


@st.cache_data(max_entries=24, show_spinner=False)
def cost_at(grid: pz.Grid, k: int):
    return heavy(circuit_stats, SearchProblem.from_grid(grid), k)


@st.cache_data(show_spinner=False)
def bench_rows(n: int):
    return benchmark(n_puzzles=n, backend="fast", seed=100)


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
.note{border-left:4px solid var(--qubit); background:var(--surface); padding:.75rem 1rem;
  border-radius:0 12px 12px 0; margin-top:1rem; font-size:.97rem; line-height:1.45;}
.note-warn{border-color:var(--amber);}

/* ---------- sections ---------- */
.rule{border:0; border-top:1px solid var(--line); margin:2.4rem 0 0;}
.sec{margin:1.2rem 0 .7rem;}
.sec h2{font-size:1.75rem; font-weight:600; letter-spacing:-.01em; margin:0; padding:0;}
.panel{background:var(--surface); border:1px solid var(--line); border-radius:14px; padding:1.25rem 1.4rem;}
.panel h3{font-size:1.1rem; font-weight:600; margin:0 0 1rem; padding:0;}
.panel .row{display:flex; gap:1.6rem; align-items:flex-start; flex-wrap:nowrap;}
.panel.duo{display:grid; grid-template-columns:1fr 1fr; gap:2.5rem;}
@media (max-width:760px){ .panel.duo{grid-template-columns:1fr; gap:1.5rem;} }
.hb-row .hb-val{min-width:3.6rem;}

/* mini read-only grid */
.mg{display:grid; grid-template-columns:repeat(4,2.4rem); border:2px solid var(--ink); border-radius:8px; overflow:hidden;}
.mg-cell{height:2.4rem; display:flex; align-items:center; justify-content:center; font-weight:600;
  border-right:1px solid var(--line); border-bottom:1px solid var(--line); font-variant-numeric:tabular-nums;}
.mg-given{background:#EEF1F8;}
.mg-new.mg-qubit{color:var(--qubit);} .mg-new.mg-amber{color:var(--amber);}

/* shared box lines for 4x4 html grids */
.bx-r{border-right:2px solid var(--ink) !important;} .bx-b{border-bottom:2px solid var(--ink) !important;}
.last-c{border-right:none !important;} .last-r{border-bottom:none !important;}

/* bars */
.hb-row{display:grid; grid-template-columns:7.6rem 1fr 4.2rem; align-items:center; gap:.8rem; margin:.45rem 0;}
.hb-name{font-weight:500;}
.hb-track{height:.9rem; background:#EDF0F6; border-radius:999px; overflow:hidden;}
.hb-fill{display:block; height:100%; border-radius:999px;}
.hb-val{text-align:right; font-variant-numeric:tabular-nums; color:var(--ink2);}

.circuit{background:#fff; border:1px solid var(--line); border-radius:14px; padding:1.2rem; overflow:auto;}
.circuit img{display:block; margin:0 auto; width:auto; max-width:100%; max-height:520px;}
.circuit.wide img{max-height:none; width:100%; min-width:900px;}

.bench-scroll{max-width:100%; overflow-x:auto;}
table.bench{width:100%; border-collapse:collapse; font-variant-numeric:tabular-nums;}
table.bench th, table.bench td{padding:.6rem .7rem; text-align:left; border-bottom:1px solid var(--line); font-size:.95rem;}
table.bench thead th{font-weight:500; color:var(--ink2); font-size:.85rem;}
.lbw{display:flex; align-items:center; gap:.5rem;} .lbw span:last-child{min-width:3.5rem;}
.lb{display:block; height:.6rem; border-radius:999px; min-width:3px;}

[data-testid="stExpander"] details{border-radius:12px; border-color:var(--line); background:var(--surface);}
@media (max-width: 640px){
  .stats{gap:1.2rem;} .panel .row{flex-wrap:wrap;}
  .hb-row{grid-template-columns:4.8rem 1fr 3.2rem;}
}
</style>
"""


# ============================================================== sections =====
def play_area() -> None:
    g: Game = ss.game
    g.resume()
    props = board_props(g, ss.ui)
    props["level"] = g.puzzle.level
    board_component(props=props, key="board", on_change=on_board, default=None)


def solve_section() -> None:
    grid = ss.game.puzzle.grid
    st.markdown('<hr class="rule">', unsafe_allow_html=True)
    head, opts = st.columns([5, 1.3], vertical_alignment="bottom")
    head.markdown(R.section_head("Solver comparison"), unsafe_allow_html=True)
    with opts.popover("Settings", use_container_width=True):
        cpr = st.toggle("Prune before backtracking", value=False,
                        help="Fill cells that the rules determine before searching.")
        gpr = st.toggle("Prune before Grover", value=False,
                        help="Fill cells the rules determine. This often solves the board.")
        n_q = SearchProblem.from_grid(grid, gpr).n_qubits
        if n_q <= AER_QUBIT_LIMIT:
            backend = st.radio("Grover simulator", ["auto", "aer", "fast"], horizontal=True,
                               help="Aer simulates circuit gates. Fast simulates amplitudes with NumPy.")
        else:
            backend = "fast"
            st.caption(f"NumPy selected for this {n_q}-qubit circuit.")

    with st.spinner("Solving…"):
        cl, gr = solve_both(grid, cpr, gpr, backend)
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
                       ("Qubits", f"{sp.n_search} + {sp.n_flags} helpers"),
                       ("Simulator", "Qiskit Aer" if gr.backend == "aer" else
                        "NumPy (exact)" if gr.backend == "fast" else "none needed")])
            + "</div></div>", unsafe_allow_html=True)

    effort = ""
    if sp.n_blanks:
        blind = (sp.space + 1) / (sp.n_solutions + 1) if sp.n_solutions else sp.space
        effort = ('<div><h3>Search effort</h3>'
                  + R.effort_bars([("Backtracking", cl.tries, "digits tried", R.QUBIT),
                                   ("Grover", gr.oracle_queries, "oracle queries", R.AMBER),
                                   ("Blind guessing", blind, "guesses on average", "#AEB5CB")])
                  + "</div>")
    st.markdown(
        f'<div class="panel{" duo" if effort else ""}" style="margin-top:1rem">'
        '<div><h3>Success rate</h3>'
        + R.solver_bars([("Backtracking", 1.0 if cl.solved else 0.0, R.QUBIT),
                         ("Grover", gr.success_probability, R.AMBER)])
        + "</div>" + effort + "</div>",
        unsafe_allow_html=True)
    for n in gr.notes:
        st.markdown(R.note("warn", R.esc(n)), unsafe_allow_html=True)

    if cl.trace:
        with st.expander("Replay backtracking"):
            n = len(cl.trace)
            step = st.slider("Step", 0, n, min(n, 1), key=f"replay_{pz.to_string(grid)}_{cpr}")
            g_now, text = replay(grid, cl.trace, step)
            x, y = st.columns([1, 3], vertical_alignment="center")
            x.markdown(R.mini_grid(g_now, grid), unsafe_allow_html=True)
            y.markdown(f"**Step {step} of {n}.** {text}")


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
    st.markdown('<hr class="rule">', unsafe_allow_html=True)
    sp = SearchProblem.from_grid(grid)
    k = optimal_iterations(sp.space, max(sp.n_solutions, 1))
    st.markdown(R.section_head("Grover circuit"), unsafe_allow_html=True)
    expand = st.toggle("Show oracle gates", value=False,
                       help="The oracle marks valid fillings, then resets the helper qubits.")
    png = base64.b64encode(circuit_png(grid, expand)).decode()
    st.markdown(f'<div class="circuit{" wide" if expand else ""}"><img alt="Grover circuit diagram" '
                f'src="data:image/png;base64,{png}"></div>',
                unsafe_allow_html=True)
    if not expand:
        st.caption(f"One round shown. The full circuit uses {k}.")
    st.markdown(f"### Estimates for {k} rounds")
    s = cost_at(grid, k)
    resources = {
        "Resource": ["Total qubits", "Helper qubits", "Two-qubit gates", "Circuit depth", "Aer available"],
        "Value": [str(s.qubits), str(s.flag_qubits), f"{s.total_cx:,}", f"{s.total_depth:,}",
                  "Yes" if s.qubits <= AER_QUBIT_LIMIT else "—"],
    }
    st.table(pd.DataFrame(resources).set_index("Resource"))
    st.caption("Gate counts and depth are estimated from one transpiled round.")
    noise_section()


def noise_section() -> None:
    puzzle = ss.game.puzzle
    holes = pz.blanks(puzzle.grid)[:2]
    grid = tuple(0 if i in holes else digit for i, digit in enumerate(puzzle.solution))
    with st.expander("Aer noise experiment"):
        st.caption("Two blanks · CX depolarizing noise")
        with st.form("aer_noise"):
            error = st.slider("CX error rate (%)", 0.0, 2.0, 0.5, 0.1)
            submitted = st.form_submit_button("Run experiment")
        key = (grid, error)
        if submitted:
            with st.spinner("Measuring both circuits…"):
                result = compare_aer_noise(SearchProblem.from_grid(grid), error / 100)
            ss.aer_noise_result = (key, result)
        previous = ss.get("aer_noise_result")
        if previous is None or previous[0] != key:
            return

        result = previous[1]
        ideal, noisy = st.columns(2)
        ideal.metric("Ideal success", f"{result.success_rate(result.ideal):.1%}")
        noisy.metric("Noisy success", f"{result.success_rate(result.noisy):.1%}")
        data = pd.DataFrame({
            "Bitstring": [f"{x:0{result.problem.n_search}b}" for x in range(result.problem.space)],
            "Ideal": [result.ideal.get(x, 0) for x in range(result.problem.space)],
            "Noisy": [result.noisy.get(x, 0) for x in range(result.problem.space)],
        })
        st.bar_chart(data, x="Bitstring", y=["Ideal", "Noisy"], y_label="Shots", stack=False,
                     color=["#3E5BDB", "#E08A2E"], height=340,
                     alt="Ideal and noisy measurement shot counts for each bitstring.")
        st.caption(f"{result.shots} shots per run · {result.iterations} rounds · {result.cx_gates:,} CX gates")


def levels_section() -> None:
    st.markdown('<hr class="rule">', unsafe_allow_html=True)
    head, opts = st.columns([5, 1.3], vertical_alignment="bottom")
    head.markdown(R.section_head("Solver benchmark"), unsafe_allow_html=True)
    n = opts.select_slider("Puzzles per level", [3, 5, 10], value=5)
    with st.spinner("Solving puzzles…"):
        st.markdown(R.bench_table(bench_rows(n)), unsafe_allow_html=True)


# ================================================================== main =====
def main() -> None:
    init_state()
    st.markdown(CSS, unsafe_allow_html=True)
    play_area()
    solve_section()
    circuit_section()
    levels_section()


main()
