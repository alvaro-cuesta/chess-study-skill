// The page of live_board.py. The server knows the rules and holds the moves: this shows the
// state it sends, and tells it what the user does. Text from PGNs and notes is only ever set as
// text, never as HTML, because games come from the internet.
import { Chessground } from "/chessground.js";
import { analysisGlyphs, endgameGlyphs, glyphToSvg } from "/glyph.js";

const $ = id => document.getElementById(id);
const key = new URLSearchParams(location.search).get("key") ?? "";
const SVGS = { ...glyphToSvg(4), ...analysisGlyphs(4), ...endgameGlyphs(4) };
let state = null;

async function send(action, data = {}) {
  let answer;
  try {
    answer = await fetch(`/user/${action}`, {
      method: "POST",
      headers: { "X-Key": key, "Content-Type": "application/json" },
      body: JSON.stringify(data),
    });
  } catch {
    draw(); // put back a piece that was moved
    return "The board isn't running. Ask in the chat to open it again.";
  }
  if (answer.ok) return "";
  draw();
  return (await answer.json()).error ?? "Something went wrong.";
}

// ---- the board

const ground = Chessground($("board"), {
  movable: { free: false, events: { after: moved } },
  premovable: { enabled: false },
  drawable: { onChange: drew },
});

// ---- the user's theme

const BRUSHES = structuredClone(ground.state.drawable.brushes);
let themed = null;

/** What Chessground has to be told, because its CSS can't say it: the arrows' colors, and coordinates on all squares. */
function tell() {
  const style = getComputedStyle(document.documentElement);
  ground.set({ coordinatesOnSquares: style.getPropertyValue("--coordinates").trim() === "squares" });
  for (const name of ["green", "red", "blue", "yellow"]) {
    const color = style.getPropertyValue(`--arrow-${name}`).trim();
    ground.state.drawable.brushes[name] = color ? {
      ...BRUSHES[name], key: name + color.slice(1), color: color.slice(0, 7),
      opacity: color.length > 7 ? parseInt(color.slice(7), 16) / 255 : 1,
    } : BRUSHES[name];
  }
  ground.redrawAll();
}

function dress(version) {
  if (version === themed) return;
  themed = version;
  const old = $("theme"), next = old.cloneNode();
  next.href = `/theme.css?${version}`;
  next.onload = () => { old.remove(); tell(); };
  old.after(next);
}

// ---- the board

function parseShape(text) {
  const [squares, brush] = text.split(":");
  const shape = { orig: squares.slice(0, 2), brush };
  if (squares.length > 2) shape.dest = squares.slice(2);
  return shape;
}

/** Signs and icons. The server sends their names, and the drawings are Chessground's own. */
const glyphs = () => state.glyphs.map(([orig, name, place]) => ({ orig, customSvg: { html: SVGS[name](place) } }));

const signColor = () => state.sign ? SVGS[state.sign](0).match(/fill="(#\w+)"/)[1] : "";

function drew(shapes) {
  const text = shapes.filter(s => ["green", "red", "blue", "yellow"].includes(s.brush))
    .map(s => `${s.orig}${s.dest ?? ""}:${s.brush}`);
  send("draw", { board: state.board, at: state.current, shapes: text });
}

function moved(from, to) {
  const piece = ground.state.pieces.get(to);
  if (piece?.role === "pawn" && (to[1] === "8" || to[1] === "1")) promote(from, to, piece.color);
  else play(from + to);
}

function play(uci) {
  send("play", { at: state.current, moves: uci }).then(say);
}

function promote(from, to, color) {
  const box = $("promotion");
  box.replaceChildren(...["queen", "knight", "rook", "bishop"].map(role => {
    const button = document.createElement("button");
    const piece = document.createElement("piece");
    piece.className = `${role} ${color}`;
    button.title = role;
    button.append(piece);
    button.onclick = event => {
      event.stopPropagation();
      box.hidden = true;
      play(from + to + { queen: "q", knight: "n", rook: "r", bishop: "b" }[role]);
    };
    return button;
  }));
  box.onclick = () => { box.hidden = true; draw(); };
  box.hidden = false;
}

// ---- showing the state

function draw(old = null) {
  if (!state) return;
  const drawn = ground.state.drawable.shapes;
  ground.set({
    fen: state.fen,
    orientation: state.orientation,
    turnColor: state.turn,
    check: state.check,
    lastMove: state.last,
    movable: { color: state.turn, dests: new Map(Object.entries(state.dests)) },
  });
  ground.setAutoShapes([...state.arrows.map(parseShape), ...glyphs()]);
  // Chessground forgets the user's arrows each time it's given a position. While it's the same
  // one, keep what is on the screen: the server may not have heard of the last arrow yet.
  // Each game has its own n0, so the board has to be the same too.
  const same = old && old.board === state.board && old.current === state.current && old.fen === state.fen;
  ground.setShapes(same ? drawn : state.drawn.map(parseShape));
  if (!same) $("promotion").hidden = true;
}

const children = id => state.moves.filter(m => m.parent === id).sort((a, b) => a.order - b.order);
const byId = id => state.moves.find(m => m.id === id);

function moveButton(move, withNumber) {
  const out = [];
  if (move.white || withNumber) {
    const number = document.createElement("span");
    number.className = "number";
    number.textContent = `${move.number}${move.white ? "." : "..."} `;
    out.push(number);
  }
  const button = document.createElement("button");
  button.className = "move";
  button.classList.toggle("now", move.id === state.current);
  button.classList.toggle("noted", move.note);
  button.textContent = move.san + move.signs;
  button.onclick = () => go(move.id);
  out.push(button, " ");
  return out;
}

/** The moves from a position on, with each side line in a box after the move it replaces. */
function line(id, box, kids) {
  let number = true;
  for (let next = kids.get(id); next?.length; next = kids.get(next[0].id)) {
    box.append(...moveButton(next[0], number));
    number = false;
    for (const side of next.slice(1)) {
      const inner = document.createElement("div");
      inner.className = "side";
      inner.append(...moveButton(side, true));
      line(side.id, inner, kids);
      box.append(inner);
      number = true;
    }
  }
}

function drawMoves() {
  const kids = new Map(), ids = new Set(state.moves.map(m => m.id));
  for (const m of [...state.moves].sort((a, b) => a.order - b.order)) {
    if (!kids.has(m.parent)) kids.set(m.parent, []);
    kids.get(m.parent).push(m);
  }
  const box = $("moves"), root = state.moves.find(m => !ids.has(m.parent))?.parent;
  box.replaceChildren();
  if (root) line(root, box, kids);
  else {
    const text = document.createElement("p");
    text.className = "empty";
    text.textContent = state.hidden ? "The next moves are hidden." : "Play a move on the board.";
    box.append(text);
  }
  box.querySelector(".now")?.scrollIntoView({ block: "nearest" });
}

function show(next) {
  const old = state;
  state = next;
  dress(state.theme);
  document.title = $("title").textContent = state.title;
  $("opening").textContent = state.ended || state.opening;
  $("note").hidden = !state.note && !state.heading;
  $("heading").textContent = state.heading && `${state.sign} ${state.heading}`.trim();
  $("text").textContent = state.note;
  $("note").style.setProperty("--sign", signColor() || "var(--accent)");
  $("return").hidden = !state.behind;
  $("confirm").hidden = !state.confirm;
  $("confirm").textContent = state.confirm;
  $("reveal").hidden = !state.hidden;
  $("lichess").href = state.lichess;
  $("file").textContent = state.file ? `Saved in ${state.file}` : "";
  $("first").disabled = $("back").disabled = !byId(state.current);
  $("forward").disabled = $("last").disabled = !children(state.current).length;
  $("delete").disabled = !state.can_delete;
  draw(old);
  drawMoves();
  status();
}

function status() {
  $("status").textContent =
    state.ask === "read" ? "Read. The answer comes in the chat, or as a note here."
    : state.ask === "sent" ? (state.watching ? "Sent." : "Kept for later: nobody is listening. Write \u201clook\u201d in the chat.")
    : state.watching ? "" : "Nobody is listening right now. After you ask, write \u201clook\u201d in the chat.";
}

function say(problem) {
  if (problem) $("status").textContent = problem;
}

// ---- moving around

function go(id) {
  if (id && id !== state.current) send("go", { at: id }).then(say);
}
const back = () => go(byId(state.current)?.parent);
const forward = () => go(children(state.current)[0]?.id);
function first() {
  let id = state.current;
  for (let m = byId(id); m; m = byId(id)) id = m.parent;
  go(id);
}
function last() {
  let id = state.current;
  for (let next = children(id); next.length; next = children(id)) id = next[0].id;
  go(id);
}

for (const [id, action] of Object.entries({
  first, back, forward, last,
  flip: () => send("flip").then(say),
  reveal: () => send("reveal").then(say),
  confirm: () => send("confirmed").then(say),
  return: () => send("back").then(say),
  delete: () => send("delete", { at: state.current }).then(say),
  set: () => { $("problem").textContent = ""; $("setter").showModal(); $("position").select(); },
})) $(id).onclick = () => state && action();

document.addEventListener("keydown", event => {
  if (!state || event.ctrlKey || event.altKey || event.metaKey || $("setter").open
      || event.target.matches("textarea, input")) return;
  const action = { ArrowLeft: back, ArrowRight: forward, Home: first, End: last, f: () => $("flip").click() }[event.key];
  if (action) {
    event.preventDefault();
    action();
  }
});

$("ask").onsubmit = async event => {
  event.preventDefault();
  const problem = await send("question", { text: $("question").value });
  if (problem) say(problem);
  else $("question").value = "";
};
$("question").onkeydown = event => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    $("ask").requestSubmit();
  }
};

$("load").onclick = async event => {
  event.preventDefault();
  $("problem").textContent = await send("load", { text: $("position").value });
  if (!$("problem").textContent) $("setter").close();
};

// ---- listening to the server

function listen() {
  const stream = new EventSource(`/stream?key=${encodeURIComponent(key)}`);
  const again = () => {
    stream.close();
    $("status").textContent = "The board isn't running. Ask in the chat to open it again: this page will come back.";
    setTimeout(listen, 2000);
  };
  stream.onmessage = event => show(JSON.parse(event.data));
  stream.addEventListener("closed", again);
  stream.onerror = again;
}
listen();
