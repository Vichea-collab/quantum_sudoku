import {useState} from "react";

const STAGES = [["prepare", "H"], ["oracle", "Oracle"], ["diffuser", "Diffuser"], ["measure", "Measure"]];
const WIDTH = 560, HEIGHT = 190, LEFT = 40, RIGHT = 12, TOP = 12, BOTTOM = 28;

function successProbability(search, rounds) {
  const theta = Math.asin(Math.sqrt(Math.min(1, search.M / search.N)));
  return Math.sin((2 * rounds + 1) * theta) ** 2;
}

export function marginals(search, rounds) {
  const success = successProbability(search, rounds);
  const other = search.N - search.M;
  return search.sol.map((row, i) => row.map((solved, digit) => {
    const matched = search.M ? success * solved / search.M : 0;
    return matched + (other ? (1 - success) * search.non[i][digit] / other : 0);
  }));
}

export function pct(value) {
  if (value >= 0.999 && value < 1) return `${Math.min(99.99, 100 * value).toFixed(2)}%`;
  return `${(100 * value).toFixed(value < 0.1 ? 2 : 1)}%`;
}

const roundUnit = rounds => rounds === 1 ? "round" : "rounds";

function GroverCurve({search, rounds, onRoundsChange}) {
  const {kMax, kOpt} = search;
  const plotWidth = WIDTH - LEFT - RIGHT;
  const x = k => LEFT + plotWidth * k / kMax;
  const y = probability => TOP + (HEIGHT - TOP - BOTTOM) * (1 - probability);
  const points = Array.from({length: kMax + 1}, (_, k) => `${x(k).toFixed(1)},${y(successProbability(search, k)).toFixed(1)}`).join(" ");
  const bestX = x(kOpt), anchor = bestX > WIDTH - 60 ? "end" : "start";
  const currentX = x(rounds), currentY = y(successProbability(search, rounds));

  function pickRound(event) {
    const box = event.currentTarget.getBoundingClientRect();
    const plotX = (event.clientX - box.left) / box.width * WIDTH;
    onRoundsChange(Math.round((plotX - LEFT) / plotWidth * kMax));
  }

  return (
    <svg className="curve" id="g-curve" viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="img"
         aria-label="Success probability by number of rounds"
         onPointerDown={event => { pickRound(event); event.currentTarget.setPointerCapture(event.pointerId); }}
         onPointerMove={event => { if (event.buttons) pickRound(event); }}>
      {[0, 0.5, 1].map(level => <g key={level}>
        <line className="gl" x1={LEFT} x2={WIDTH - RIGHT} y1={y(level)} y2={y(level)} />
        <text className="ax" x={LEFT - 8} y={y(level) + 4} textAnchor="end">{level * 100}%</text>
      </g>)}
      <polygon className="area" points={`${x(0)},${y(0)} ${points} ${x(kMax)},${y(0)}`} />
      <line className="best" x1={bestX} x2={bestX} y1={TOP} y2={HEIGHT - BOTTOM} />
      <text className="best-lbl" x={bestX + (anchor === "end" ? -6 : 6)} y={TOP + 10} textAnchor={anchor}>best</text>
      <polyline className="line" points={points} />
      <line className="now" x1={currentX} x2={currentX} y1={currentY} y2={HEIGHT - BOTTOM} />
      <circle className="dot" cx={currentX} cy={currentY} r="6.5" />
      {[...new Set([0, kOpt, kMax])].map(k => (
        <text key={k} className="ax" x={x(k)} y={HEIGHT - 8} textAnchor="middle">{k}</text>
      ))}
    </svg>
  );
}

function Histogram({measurement}) {
  const [percent, setPercent] = useState(false);
  return (
    <figure className="mres" id="g-mres" aria-labelledby="g-hist-title" hidden={!measurement}>
      <div className="hist-head">
        <h3 id="g-hist-title">Measurement histogram</h3>
        <label className="hist-scale">
          <input type="checkbox" id="g-hist-percent" checked={percent} onChange={event => setPercent(event.target.checked)} /> Percent
        </label>
      </div>
      {measurement && <HistogramPlot measurement={measurement} percent={percent} />}
      <figcaption className="hist-legend">Amber marks valid fillings.</figcaption>
    </figure>
  );
}

function HistogramPlot({measurement, percent}) {
  const {outcomes, shots, k, hit, backend} = measurement;
  const labelWidth = Math.max(...outcomes.map(item => item.bits.length));
  return <>
    <p id="g-hist-summary" role="status">{pct(hit)} valid · {shots.toLocaleString()} shots · {k} {roundUnit(k)} · {backend}</p>
    <div className="hist-plot">
      <div className="hist-axis" id="g-hist-axis" aria-hidden="true">
        {[0, 25, 50, 75, 100].map(offset => (
          <span key={offset} style={{top: `${offset}%`}}>
            {percent ? `${100 - offset}%` : Math.round(shots * (100 - offset) / 100).toLocaleString()}
          </span>
        ))}
      </div>
      <div className="hist-scroll" id="g-hist-scroll" role="region" aria-label="Measured bitstrings" tabIndex={0}>
        <div className="hist-grid ket" id="g-hist-grid" style={{"--columns": outcomes.length, "--label-width": `${labelWidth}ch`}}>
          {outcomes.map(({bits, digits, count, ok}) => {
            const fraction = count / shots;
            const category = digits ? `Bitstring ${bits}, puzzle digits ${digits}` : "Other bitstrings";
            const detail = `${category}, ${count.toLocaleString()} shots (${pct(fraction)})${ok ? ", valid filling" : ""}`;
            const color = ok ? " valid" : digits ? "" : " other";
            return <div key={bits} className="hist-col" role="img" aria-label={detail} title={detail}>
              <div className="hist-slot"><span className={`hist-bar${color}`} style={{height: `${100 * fraction}%`}} /></div>
              <span className="hist-label">{bits}</span>
            </div>;
          })}
        </div>
      </div>
    </div>
  </>;
}

export function GroverPanel({visible, board, search, rounds, stage, playing, busyMeasure,
                             onRoundsChange, onPlay, onStep, onReset, onMeasure}) {
  const simulator = search?.aer ? "Qiskit Aer" : "Oracle emulator";
  const stageNote = {
    prepare: "Hadamards create a uniform superposition.",
    oracle: `Round ${rounds + 1} · Oracle flips valid phases.`,
    diffuser: `Round ${rounds} · Diffuser updates probabilities.`,
    measure: busyMeasure ? `Sampling after ${rounds} ${roundUnit(rounds)}…` : `Measured after ${rounds} ${roundUnit(rounds)}.`,
  }[stage];

  return (
    <aside className="panel" id="panel-grover" aria-label="Grover's search" hidden={!visible}>
      {search ? <div id="g-body">
        <div className="note ok g-banner" id="g-solved-note" role="status" hidden={Boolean(board.lens)}>
          Board solved — showing Grover's search on the starting puzzle.
        </div>
        <div className="scrub">
          <button className="playbtn" id="g-play" onClick={onPlay}
                  aria-label={playing ? "Pause the rounds" : "Play the rounds from 0 to the best number"}>
            <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" id="g-play-icon">
              {playing ? <><rect x="3.5" y="2.5" width="3" height="11" fill="currentColor" />
                <rect x="9.5" y="2.5" width="3" height="11" fill="currentColor" /></>
                : <path d="M4 2.5v11l9-5.5z" fill="currentColor" />}
            </svg>
          </button>
          <input type="range" id="g-k" min="0" max={search.kMax} step="1" value={rounds} aria-label="Grover rounds"
                 aria-valuetext={`${rounds} ${roundUnit(rounds)}, ${pct(successProbability(search, rounds))} chance of the answer`}
                 style={{"--fill": `${100 * rounds / search.kMax}%`}} onChange={event => onRoundsChange(Number(event.target.value))} />
          <div className="kread"><b id="g-kval">{rounds}</b> <span id="g-kunit">{roundUnit(rounds)}</span></div>
        </div>
        <ol className="grover-stages" aria-label="Grover circuit stages">
          {STAGES.map(([id, label]) => (
            <li key={id} data-stage={id} aria-current={stage === id ? "step" : "false"}
                title={id === "prepare" ? "Hadamard gates" : undefined}>{label}</li>
          ))}
        </ol>
        <div className="step-controls">
          <button className="mbtn" id="g-step" type="button" disabled={busyMeasure} onClick={onStep}>Step</button>
          <button className="mbtn" id="g-reset" type="button" disabled={busyMeasure} onClick={onReset}>Reset</button>
          <p className="stage-note" id="g-stage-note">{stageNote}</p>
        </div>
        <div className="stats gstats">
          <div><span className="k">Success probability</span><span className="v" id="g-p">{pct(successProbability(search, rounds))}</span></div>
          <div><span className="k">Optimal rounds</span><span className="v" id="g-best">{search.kOpt}</span></div>
          <div><span className="k">Candidate fillings</span><span className="v" id="g-n">{search.N.toLocaleString()}</span></div>
          <div><span className="k">Qubits</span><span className="v" id="g-q">
            {search.searchQubits + search.helperQubits}<small> ({search.searchQubits} + {search.helperQubits} helpers)</small>
          </span></div>
        </div>
        <GroverCurve search={search} rounds={rounds} onRoundsChange={onRoundsChange} />
        <p className="curve-cap">Click or drag the curve to inspect any round.</p>
        <p className="curve-cap" id="g-sim-view">Simulator's-eye view. A quantum computer can't show these
          probabilities; each shot returns one measured filling.</p>
        <div className="measure">
          <div className="measure-row">
            <button className="mbtn" id="g-measure" title={`${rounds} ${roundUnit(rounds)} on ${simulator}`}
                    disabled={busyMeasure} onClick={onMeasure}>{busyMeasure ? "Measuring…" : "Measure"}</button>
            <span className="stage-note" id="g-measure-info">1,024 shots · {simulator}</span>
          </div>
          <Histogram measurement={board.measure?.key === search.key ? board.measure : null} />
        </div>
        <details className="keys">
          <summary>Keyboard shortcuts</summary>
          <p><kbd>←</kbd><kbd>→</kbd> one round, <kbd>Shift</kbd>+<kbd>←</kbd><kbd>→</kbd> ten rounds,
            <kbd>Space</kbd> play, <kbd>M</kbd> measure, <kbd>G</kbd> switch view.</p>
        </details>
      </div> : (
        <div className="note g-banner" id="g-empty">No blank cells to search. Start a new game to run Grover again.</div>
      )}
    </aside>
  );
}
