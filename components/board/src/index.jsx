import {createRoot} from "react-dom/client";
import {GroverPanel} from "./grover";
import {PlayPanel, PuzzleBoard, PuzzleControls} from "./play";

const root = createRoot(document.getElementById("root"));
const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const send = (type, data) => window.parent.postMessage({isStreamlitMessage: true, type, ...data}, "*");

let board = null;
let selected = null;
let lens = "play";
let rounds = 0;
let stage = "prepare";
let clockAt = 0;
let busyHint = false;
let busyMeasure = false;
let won = false;
let playback = null;
let lastHeight;
let nonce = Date.now() % 1e9;

const activeSearch = (props = board) => props?.lens || props?.puzzleLens || null;

function render() {
  if (!board) return;
  const search = activeSearch();
  root.render(<>
    <PuzzleControls level={board.level} onNewGame={level => act("new", {level})} />
    <main className="stage">
      <PuzzleBoard board={board} lens={lens} search={search} rounds={rounds} selected={selected} won={won}
                   onSelect={selectCell} onLens={setLens} />
      <PlayPanel board={board} visible={lens === "play"} clockAt={clockAt} busyHint={busyHint}
                 onAction={act} onQuantumHint={quantumHint} />
      <GroverPanel board={board} visible={lens === "grover"} search={search} rounds={rounds} stage={stage}
                   playing={playback !== null} busyMeasure={busyMeasure} onRoundsChange={seek}
                   onPlay={togglePlayback} onStep={step} onReset={() => seek(0)} onMeasure={measure} />
    </main>
  </>);
}

function resizeFrame() {
  const height = Math.ceil(document.body.getBoundingClientRect().height) + 4;
  if (height !== lastHeight) {
    lastHeight = height;
    send("streamlit:setFrameHeight", {height});
  }
}

function act(type, extra) {
  if (!board) return;
  nonce += 1;
  send("streamlit:setComponentValue", {value: {type, sel: selected, nonce, ...extra}, dataType: "json"});
}

function selectCell(index, focus = false) {
  selected = index;
  if (focus) document.querySelectorAll("#board .cell")[index]?.focus();
  render();
}

function quantumHint() {
  busyHint = true;
  render();
  act("qhint");
}

function setLens(next) {
  if (next === lens) return;
  stopPlayback();
  lens = next;
  render();
}

function setRounds(next) {
  const search = activeSearch();
  if (!search) return;
  rounds = Math.max(0, Math.min(search.kMax, next));
  stage = rounds === 0 ? "prepare" : "diffuser";
  render();
}

function seek(next) {
  stopPlayback();
  setRounds(next);
}

function measure() {
  if (!activeSearch() || busyMeasure) return;
  stopPlayback();
  busyMeasure = true;
  stage = "measure";
  render();
  act("measure", {k: rounds});
}

function step() {
  const search = activeSearch();
  if (!search || busyMeasure) return;
  stopPlayback();
  if (stage === "measure") setRounds(0);
  else if (stage === "oracle") setRounds(rounds + 1);
  else if (rounds < search.kOpt) {
    stage = "oracle";
    render();
  } else measure();
}

function stopPlayback() {
  if (playback === null) return;
  clearInterval(playback);
  playback = null;
}

function togglePlayback() {
  if (playback !== null) {
    stopPlayback();
    render();
    return;
  }
  const search = activeSearch();
  if (!search) return;
  const target = search.kOpt;
  if (reducedMotion) {
    setRounds(target);
    return;
  }
  setRounds(rounds >= target ? 0 : rounds);
  if (rounds >= target) return;
  const interval = Math.max(12, Math.min(160, 2600 / (2 * (target - rounds))));
  playback = setInterval(() => {
    if (stage === "oracle") {
      if (rounds + 1 >= target) stopPlayback();
      setRounds(rounds + 1);
    } else {
      stage = "oracle";
      render();
    }
  }, interval);
  render();
}

document.addEventListener("keydown", event => {
  if (!board || event.metaKey || event.ctrlKey || event.altKey) return;
  const key = event.key.toLowerCase();
  if (key === "g") {
    setLens(lens === "play" ? "grover" : "play");
    return;
  }
  if (lens === "grover") {
    if (key === "arrowleft" || key === "arrowright") {
      if (event.target.id === "g-hist-scroll" || (event.target.id === "g-k" && !event.shiftKey)) return;
      event.preventDefault();
      const direction = key === "arrowright" ? 1 : -1;
      seek(rounds + direction * (event.shiftKey ? 10 : 1));
    } else if (key === " " && !event.target.closest?.("button, summary, input, .hist-scroll")) {
      event.preventDefault();
      togglePlayback();
    } else if (key === "m") measure();
    return;
  }

  if (["arrowleft", "arrowright", "arrowup", "arrowdown"].includes(key)) {
    event.preventDefault();
    if (selected === null) {
      selectCell(0, true);
      return;
    }
    let row = Math.floor(selected / 4), column = selected % 4;
    if (key === "arrowleft") column = (column + 3) % 4;
    if (key === "arrowright") column = (column + 1) % 4;
    if (key === "arrowup") row = (row + 3) % 4;
    if (key === "arrowdown") row = (row + 1) % 4;
    selectCell(row * 4 + column, true);
  } else if (/^[1-4]$/.test(key)) {
    event.preventDefault();
    act("digit", {digit: Number(key)});
  } else if (key === "backspace" || key === "delete" || key === "0") {
    event.preventDefault();
    act("erase");
  } else if (key === "n") act("notes");
  else if (key === "z") act("undo");
  else if (key === "h") act("hint");
  else if (key === "escape") selectCell(null);
});

window.addEventListener("message", event => {
  const message = event.data;
  if (event.source !== window.parent || message?.type !== "streamlit:render") return;
  const next = message.args.props;
  const newGame = next.gameId !== board?.gameId;
  if (newGame) {
    selected = null;
    won = false;
  } else {
    if (next.selToken !== board.selToken) selected = next.sel;
    if (board.status === "playing" && next.status === "won" && lens === "play") won = true;
  }
  const search = activeSearch(next);
  if (newGame || search?.key !== activeSearch()?.key) {
    stopPlayback();
    rounds = search?.kOpt ?? 0;
    stage = rounds ? "diffuser" : "prepare";
  }
  board = next;
  clockAt = performance.now();
  busyHint = false;
  busyMeasure = false;
  render();
});

new ResizeObserver(resizeFrame).observe(document.body);
send("streamlit:componentReady", {apiVersion: 1});
