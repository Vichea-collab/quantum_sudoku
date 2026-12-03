import {useEffect, useState} from "react";
import {marginals, pct} from "./grover";

const LEVELS = ["Easy", "Medium", "Hard"];
const DIGITS = [1, 2, 3, 4];

export function BoardHeader({level, onNewGame}) {
  return (
    <header className="bar">
      <div className="brand">
        <svg width="38" height="38" viewBox="0 0 38 38" aria-hidden="true">
          <rect x="1.5" y="1.5" width="35" height="35" rx="9" fill="#161B3D" />
          <rect x="8" y="8" width="9.5" height="9.5" rx="2" fill="#FFFFFF" />
          <rect x="20.5" y="8" width="9.5" height="9.5" rx="2" fill="#3E5BDB" />
          <rect x="8" y="20.5" width="9.5" height="9.5" rx="2" fill="#3E5BDB" />
          <rect x="20.5" y="20.5" width="9.5" height="9.5" rx="2" fill="#E08A2E" />
        </svg>
        <h1>Quantum Sudoku</h1>
      </div>
      <nav className="pickers" aria-label="Choose a puzzle">
        <div className="seg" role="radiogroup" aria-label="Level" id="levels">
          {LEVELS.map(option => (
            <button key={option} role="radio" aria-label={`Level ${option}`} aria-checked={option === level}
                    onClick={() => { if (option !== level) onNewGame(option); }}>
              {option}
            </button>
          ))}
        </div>
        <button className="btn-primary" id="newgame" title="Generate a random puzzle at this level"
                onClick={() => onNewGame(level)}>New game</button>
      </nav>
    </header>
  );
}

function Cell({index, value, given, notes, selected, peer, same, wrong, over, lens, probabilities, onSelect}) {
  const play = lens === "play";
  const row = Math.floor(index / 4), column = index % 4;
  const location = `row ${row + 1}, column ${column + 1}`;
  const classes = ["cell", column === 1 && "bx-r", row === 1 && "bx-b",
    column === 3 && "last-c", row === 3 && "last-r"];
  let description;
  if (play) {
    classes.push(given && "given", !given && value && "user", !value && notes.length && "noted",
      peer && "peer", same && "same", selected && "sel", wrong && "wrong");
    const state = given ? ", given" : wrong ? ", incorrect" : "";
    const valueLabel = value ? `${value}${state}` : notes.length ? `empty, notes ${notes.join(", ")}` : "empty";
    description = `${location}: ${valueLabel}`;
  } else {
    classes.push(probabilities ? "blank" : "fixed");
    description = probabilities
      ? `${location}: ${probabilities.map((p, i) => `${i + 1} is ${pct(p)}`).join(", ")}`
      : `${location}: ${value}`;
  }
  const top = probabilities ? Math.max(...probabilities) : 0;
  const lead = top > 0.3 ? probabilities.indexOf(top) : -1;

  return (
    <button className={classes.filter(Boolean).join(" ")} style={{"--i": row + column}} role="gridcell"
            tabIndex={play ? 0 : -1} disabled={over} aria-label={description}
            aria-selected={play ? selected : undefined} title={probabilities ? description : undefined}
            onClick={play ? () => onSelect(index) : undefined}>
      <span className="val">{value || ""}</span>
      <span className="pm">
        {DIGITS.map((digit, i) => (
          <span key={digit} className={i === lead ? "hot" : undefined} style={probabilities ? {
            fontSize: `${(0.78 + 1.55 * probabilities[i]).toFixed(2)}rem`,
            opacity: (0.16 + 0.84 * probabilities[i]).toFixed(2),
          } : undefined}>{probabilities || notes.includes(digit) ? digit : ""}</span>
        ))}
      </span>
      {probabilities && (
        <span className="pbar">
          {probabilities.map((p, i) => (
            <i key={DIGITS[i]} className={i === lead ? "lead" : undefined} style={{width: `${100 * p}%`}} />
          ))}
        </span>
      )}
    </button>
  );
}

export function PuzzleBoard({board, lens, search, rounds, selected, won, onSelect, onLens}) {
  const distributions = lens === "grover" && search ? marginals(search, rounds) : [];
  const probabilities = new Map((search?.blanks ?? []).map((cell, i) => [cell, distributions[i]]));
  const peers = selected === null ? [] : board.peers[selected];
  const selectedValue = selected === null ? 0 : board.values[selected];
  return (
    <section aria-label="Board">
      <div className="lensbar">
        <div className="seg" role="tablist" aria-label="View">
          <button role="tab" id="lens-play" aria-selected={lens === "play"} onClick={() => onLens("play")}>
            Your board
          </button>
          <button role="tab" id="lens-grover" aria-selected={lens === "grover"} onClick={() => onLens("grover")}>
            <span className="lens-dot" aria-hidden="true" />Grover's view
          </button>
        </div>
      </div>
      <div className={`board ${lens}${won ? " won" : ""}`} id="board" role="grid" aria-label="Sudoku board, 4 by 4">
        {board.values.map((value, i) => (
          <Cell key={i} index={i} value={value} given={board.given[i]} notes={board.notes[i]}
                selected={i === selected} peer={peers.includes(i)} same={selectedValue > 0 && value === selectedValue && i !== selected}
                wrong={board.wrong.includes(i)} over={board.status !== "playing"} lens={lens}
                probabilities={probabilities.get(i)} onSelect={onSelect} />
        ))}
      </div>
    </section>
  );
}

function GameClock({elapsed, clockAt, running}) {
  const [now, setNow] = useState(() => performance.now());
  useEffect(() => {
    if (!running) return;
    const timer = setInterval(() => setNow(performance.now()), 500);
    return () => clearInterval(timer);
  }, [running]);

  const seconds = Math.floor(elapsed + (running ? Math.max(0, now - clockAt) / 1000 : 0));
  const minutes = String(Math.floor(seconds / 60)).padStart(2, "0");
  return <span className="v" id="time">{minutes}:{String(seconds % 60).padStart(2, "0")}</span>;
}

function Tool({id, title, disabled, onClick, pressed, children, icon}) {
  return (
    <button className="tool" id={id} title={title} disabled={disabled} aria-pressed={pressed} onClick={onClick}>
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9"
           strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{icon}</svg>
      {children}
    </button>
  );
}

export function PlayPanel({board, visible, clockAt, busyHint, onAction, onQuantumHint}) {
  const over = board.status !== "playing";
  const filled = board.totalBlanks - board.blanksLeft;
  return (
    <aside className="panel" id="panel-play" aria-label="Play controls" hidden={!visible}>
      <div className="stats">
        <div><span className="k">Time</span><GameClock elapsed={board.elapsed} clockAt={clockAt} running={board.running} /></div>
        <div><span className="k">Mistakes</span>
          <span className="dots" id="dots" aria-label={`${board.mistakes} of ${board.maxMistakes} mistakes`}>
            {Array.from({length: board.maxMistakes}, (_, i) => <i key={i} className={i < board.mistakes ? "on" : ""} />)}
          </span>
        </div>
        <div><span className="k">Filled</span><span className="v" id="filled">{filled}<small> / {board.totalBlanks}</small></span></div>
        <div><span className="k">Hints</span><span className="v" id="hints">{board.hints}</span></div>
      </div>
      <div className="progress" aria-hidden="true">
        <i id="prog" style={{width: `${board.totalBlanks ? 100 * filled / board.totalBlanks : 100}%`}} />
      </div>
      <div className={`pad${board.noteMode ? " notes-on" : ""}`} id="pad">
        {DIGITS.map(digit => {
          const left = board.remaining[digit];
          return <button key={digit} className="key" disabled={over || (left === 0 && !board.noteMode)}
                         aria-label={`Enter ${digit}, ${left} left`} onClick={() => onAction("digit", {digit})}>
            <b>{digit}</b><small>{left} left</small>
          </button>;
        })}
      </div>
      <div className="tools">
        <Tool id="t-notes" title="Toggle pencil marks (N)" disabled={over} pressed={board.noteMode}
              onClick={() => onAction("notes")}
              icon={<><path d="M4 20h4L19.5 8.5a2.1 2.1 0 0 0-3-3L5 17v3z" /><path d="M14.5 7.5l3 3" /></>}>
          <span id="notes-label">{board.noteMode ? "Notes on" : "Notes"}</span>
        </Tool>
        <Tool id="t-erase" title="Erase the selected cell (Backspace)" disabled={over} onClick={() => onAction("erase")}
              icon={<><path d="M20 20H9L4.5 15.5a2 2 0 0 1 0-2.8l8-8a2 2 0 0 1 2.8 0L19.5 9" /><path d="M8.5 9.5l6 6" /></>}>
          Erase
        </Tool>
        <Tool id="t-undo" title="Undo the last move (Z)" disabled={over} onClick={() => onAction("undo")}
              icon={<><path d="M9 14L4 9l5-5" /><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11" /></>}>
          Undo
        </Tool>
        <Tool id="t-hint" title="Reveal a cell the rules can decide (H)" disabled={over} onClick={() => onAction("hint")}
              icon={<><path d="M9 18h6M10 21h4" /><path d="M12 3a6 6 0 0 0-3.6 10.8c.6.5 1.2 1.2 1.2 2V16h5.2v-.2c0-.8.4-1.5 1-2A6 6 0 0 0 12 3z" /></>}>
          Hint
        </Tool>
        <Tool id="t-auto" title="Pencil in every digit each empty cell can still take" disabled={over}
              onClick={() => onAction("autonotes")}
              icon={<><rect x="4" y="4" width="16" height="16" rx="3" /><path d="M8.5 9h.01M15.5 9h.01M8.5 15h.01M15.5 15h.01" strokeWidth="2.6" /></>}>
          Auto notes
        </Tool>
      </div>
      <button className="qbtn" id="t-qhint" title="Run Grover's search on your board and reveal one cell"
              disabled={over || busyHint} onClick={onQuantumHint}>
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true">
          <circle cx="12" cy="12" r="1.8" fill="currentColor" />
          <ellipse cx="12" cy="12" rx="10" ry="4" />
          <ellipse cx="12" cy="12" rx="10" ry="4" transform="rotate(60 12 12)" />
          <ellipse cx="12" cy="12" rx="10" ry="4" transform="rotate(-60 12 12)" />
        </svg>
        <span id="qhint-label">{busyHint ? "Searching…" : "Quantum hint"}</span>
      </button>
      <div className={`note ${board.msgKind}`} id="msg" role="status" aria-live="polite">
        <strong id="win-score" className="win-score" hidden={board.score == null}>
          {board.score != null && `Score ${board.score.toLocaleString()}`}
        </strong>
        <span id="msg-text">{board.msgText}</span>
      </div>
      <details className="keys">
        <summary>Keyboard shortcuts</summary>
        <p><kbd>←</kbd><kbd>↑</kbd><kbd>→</kbd><kbd>↓</kbd> move, <kbd>1</kbd>–<kbd>4</kbd> fill,
          <kbd>N</kbd> notes, <kbd>Backspace</kbd> erase, <kbd>Z</kbd> undo, <kbd>H</kbd> hint,
          <kbd>G</kbd> switch view.</p>
      </details>
    </aside>
  );
}
