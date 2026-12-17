"""HTML / SVG fragments for the single-page app. Pure functions that return strings."""
from __future__ import annotations

import html
import math

import numpy as np

from ..classical_solver.puzzle import N, Grid, rc
from ..classical_solver.solver import Step

QUBIT, AMBER = "#3E5BDB", "#E08A2E"


def esc(s) -> str:
    return html.escape(str(s))


def _box_classes(i: int) -> list[str]:
    r, c = rc(i)
    out = []
    if c == 1:
        out.append("bx-r")
    if r == 1:
        out.append("bx-b")
    if c == N - 1:
        out.append("last-c")
    if r == N - 1:
        out.append("last-r")
    return out


# ----------------------------------------------------------------- grids ----
def mini_grid(grid: Grid, given: Grid | None = None, accent: str = "qubit", *,
              active: Step | None = None) -> str:
    """Small read-only board with an optional highlighted replay event."""
    cells = []
    for i, v in enumerate(grid):
        cls = ["mg-cell", *_box_classes(i)]
        if v and given is not None and not given[i]:
            cls.append(f"mg-new mg-{accent}")
        elif v:
            cls.append("mg-given")
        if active is not None and active.cell == i:
            cls.extend(("mg-active", f"mg-{active.kind}"))
            if active.kind in ("try", "clash"):
                v = active.value
        cells.append(f'<div class="{" ".join(cls)}">{v or ""}</div>')
    return f'<div class="mg">{"".join(cells)}</div>'


# ----------------------------------------------------------------- charts ----
def _bar_row(name: str, width_pct: float, colour: str, value: str, unit: str = "") -> str:
    label = f'<span class="hb-unit">{esc(unit)}</span>' if unit else ""
    return (f'<div class="hb-row"><span class="hb-name">{esc(name)}{label}</span>'
            f'<span class="hb-track"><span class="hb-fill" style="width:{width_pct:.1f}%;background:{colour}">'
            f'</span></span><span class="hb-val">{value}</span></div>')


def solver_bars(rows: list[tuple[str, float, str]]) -> str:
    """[(name, fraction, colour)] -> horizontal bars like the proposal mockup."""
    out = [_bar_row(name, 100 * frac, colour, f"{100 * frac:.1f}%") for name, frac, colour in rows]
    return f'<div class="hb">{"".join(out)}</div>'


def effort_bars(rows: list[tuple[str, float, str, str]]) -> str:
    """[(name, steps, unit, colour)] on a log scale, so 12 and 32,768 can share one axis."""
    top = math.log10(max(v for _, v, _, _ in rows) + 1)
    out = [_bar_row(name, 100 * math.log10(v + 1) / top if top else 0, colour, f"{v:,.0f}", unit)
           for name, v, unit, colour in rows]
    return f'<div class="hb">{"".join(out)}</div><p class="hb-scale">Log scale</p>'


def _ms(seconds: float) -> str:
    ms = seconds * 1000
    return f"{ms:,.0f} ms" if ms >= 100 else f"{ms:.1f} ms" if ms >= 1 else f"{ms:.2f} ms"


def time_bars(rows: list[tuple[str, float, str]]) -> str:
    """[(name, seconds, colour)] on a log scale from 1 µs, so 0.07 ms and 2 s can share one axis."""
    floor = 1e-6
    top = math.log10(max(max(v for _, v, _ in rows), floor * 10) / floor)
    out = [_bar_row(name, 100 * math.log10(max(v, floor) / floor) / top, colour, _ms(v))
           for name, v, colour in rows]
    return f'<div class="hb">{"".join(out)}</div><p class="hb-scale">Log scale</p>'


# ------------------------------------------------------------------ text ----
def note(kind: str, text: str) -> str:
    return f'<div class="note note-{esc(kind)}" role="status">{text}</div>'


def stats(items: list[tuple[str, str]]) -> str:
    """Compact label/value pairs in a row."""
    cells = "".join(f'<div><span class="k">{esc(k)}</span><span class="v">{esc(v)}</span></div>'
                    for k, v in items)
    return f'<div class="stats">{cells}</div>'


def section_head(title: str) -> str:
    return f'<div class="sec"><h2>{esc(title)}</h2></div>'


def bench_table(rows: list[dict]) -> str:
    levels = list(dict.fromkeys(r["level"] for r in rows))
    body = []
    for lv in levels:
        rs = [r for r in rows if r["level"] == lv]
        tries = np.mean([r["classical_tries"] for r in rs])
        q = np.mean([r["grover_queries"] for r in rs])
        brute = np.mean([r["brute_force_avg"] for r in rs])
        ok = all(r["grover_correct"] and r["classical_correct"] for r in rs)
        succ = np.mean([r["grover_success"] for r in rs])
        top = math.log10(max(brute, 10))
        bar = lambda v, col: (f'<span class="lb" style="width:{100 * math.log10(max(v, 1)) / top:.0f}%;'
                              f'background:{col}"></span>')
        body.append(
            f'<tr><th>{esc(lv)}</th><td>{rs[0]["fillings"]:,}</td>'
            f'<td><div class="lbw">{bar(tries, QUBIT)}<span>{tries:.1f}</span></div></td>'
            f'<td><div class="lbw">{bar(q, AMBER)}<span>{q:.1f}</span></div></td>'
            f'<td><div class="lbw">{bar(brute, "#AEB5CB")}<span>{brute:,.0f}</span></div></td>'
            f'<td>{100 * succ:.1f}%</td><td>{"All correct" if ok else "Mismatch"}</td></tr>')
    return ('<div class="bench-scroll" role="region" aria-label="Benchmark results" tabindex="0">'
            '<table class="bench"><thead><tr><th>Level</th><th>Fillings</th><th>Backtracking tries</th>'
            '<th>Grover queries (avg)</th><th>Blind guessing (avg)</th><th>Grover success</th><th>Answers</th>'
            f'</tr></thead><tbody>{"".join(body)}</tbody></table></div>'
            '<p class="muted small">Log scale within each level.</p>')
