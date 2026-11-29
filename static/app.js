// app.js - draws what the server sends, and sends it what people click.
// The server decides everything; this file only displays.

const socket = io();
const el = (id) => document.getElementById(id);
let view = null;            // latest room view from the server
let builtRound = null;      // which round's answer boxes are on screen (so typing isn't wiped)
let countdown = null;
let hostMode = "DEMOCRACY";  // the host's choices, kept so a redraw doesn't reset them
let hostJudge = null;

// ---------------------------------------------------------------- //
// Theme
// ---------------------------------------------------------------- //
function toggleTheme() {
  const dark = document.documentElement.dataset.theme !== "dark";
  if (dark) document.documentElement.dataset.theme = "dark";
  else delete document.documentElement.dataset.theme;
  localStorage.setItem("theme", dark ? "dark" : "light");
  themeIcon();
}
function themeIcon() {
  el("theme-toggle").textContent = document.documentElement.dataset.theme === "dark" ? "☀️" : "🌙";
}
themeIcon();

// ---------------------------------------------------------------- //
// Joining (the token is kept per BROWSER, in localStorage)
// ---------------------------------------------------------------- //
// Opened from a /room/CODE link: only offer to join that room (no Create).
const linkCode = location.pathname.match(/^\/room\/([A-Za-z]{4})$/);
if (linkCode) {
  el("code").value = linkCode[1].toUpperCase();
  el("code").readOnly = true;
  el("create-part").hidden = true;
  el("home-title").textContent = `Join room ${linkCode[1].toUpperCase()}`;
}

socket.on("connect", () => {
  const token = localStorage.getItem("token");
  if (token) socket.emit("hello", { token }, (res) => { if (res.error) { forget(); toast(res.error); } });
});
socket.on("room", (v) => { view = v; render(); });
socket.on("exited", () => { forget(); view = null; render(); });

function createRoom() { socket.emit("create", who(), entered); }
function joinRoom()   { socket.emit("join", { ...who(), code: el("code").value }, entered); }
function who()        { return { name: el("name").value, viewer: el("as-viewer").checked }; }
function entered(res) {
  if (res.error) return toast(res.error);
  localStorage.setItem("token", res.token);
}
function forget()   { localStorage.removeItem("token"); }
function exitRoom() { if (confirm("Exit this room for good?")) send("exit"); }
function endRound() { if (confirm("End this round and go back to the lobby?")) send("end_round"); }

// Send an event; show the error, if any, as a toast.
function send(event, data) {
  socket.emit(event, data || {}, (res) => res && res.error && toast(res.error));
}

// ---------------------------------------------------------------- //
// Drawing
// ---------------------------------------------------------------- //
function render() {
  const screen = !view ? "home" : !view.round ? "lobby" : view.round.phase === "PLAYING" ? "playing" : "review";
  for (const s of ["home", "lobby", "playing", "review"]) el("screen-" + s).hidden = s !== screen;
  el("room-info").innerHTML = !view ? "" : `
    ${isHost() && view.round ? '<button class="btn-danger btn-sm" onclick="endRound()">End round</button>' : ""}
    <span class="muted small">Room</span> <span class="code">${view.code}</span>
    <button class="btn-link" onclick="exitRoom()">Exit</button>`;
  if (screen !== "playing") { stopCountdown(); builtRound = null; }
  if (screen === "lobby") renderLobby();
  if (screen === "playing") renderPlaying();
  if (screen === "review") renderReview();
}

const me = () => view.members.find((m) => m.id === view.me);
const isHost = () => view.host === view.me;
const fmt = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
const pts = (n) => (Number.isInteger(n) ? String(n) : n.toFixed(1));

function renderLobby() {
  const v = view;
  const link = `${location.origin}/room/${v.code}`;
  const people = [...v.members].sort((a, b) => b.score - a.score).map((m) => `
    <li class="person ${m.present ? "" : "away"}">
      <span class="person-name">${esc(m.name)}${m.id === v.me ? ' <span class="muted">(you)</span>' : ""}</span>
      <span class="person-tags">
        ${m.id === v.host ? '<span class="tag tag-accent">Host</span>' : ""}
        ${m.role === "VIEWER" ? '<span class="tag">Viewer</span>' : ""}
        ${m.present ? "" : '<span class="tag">Away</span>'}
        ${v.round_winners.includes(m.id) ? '<span class="tag tag-good">Round winner</span>' : ""}
        ${isHost() && m.id !== v.me && m.present ? `<button class="btn-ghost btn-sm" onclick="send('transfer_host',{to:'${m.id}'})">Make host</button>` : ""}
        ${isHost() ? `<span class="score-edit">
          <button class="btn-ghost btn-sm" title="Take a point off" onclick="send('adjust_score',{member:'${m.id}',change:-1})">−</button>
          <button class="btn-ghost btn-sm" title="Add a point" onclick="send('adjust_score',{member:'${m.id}',change:1})">+</button></span>` : ""}
      </span>
      <span class="person-score">${pts(m.score)}${m.gained == null ? "" : ` <span class="gained">+${pts(m.gained)}</span>`}</span>
    </li>`).join("");

  const amPlayer = me().role === "PLAYER";
  const ballot = v.lists.map((l) => `
    <button class="list-option ${v.my_list_vote === l.index ? "chosen" : ""}"
            ${amPlayer ? `onclick="send('vote_list',{index:${l.index}})"` : "disabled"}>
      <span class="list-name">${esc(l.name)}</span>
      <span class="muted small">${l.votes ? `${l.votes} vote${l.votes === 1 ? "" : "s"}` : "No votes"}</span>
    </button>`).join("");

  const viewers = v.members.filter((m) => m.role === "VIEWER" && m.present);
  if (!viewers.some((m) => m.id === hostJudge)) hostJudge = viewers.length ? viewers[0].id : null;
  if (!viewers.length) hostMode = "DEMOCRACY";
  const bonusesOn = [v.alliteration && "alliteration", v.clever && "clever ⭐"].filter(Boolean);
  const hostCard = !isHost() ? `<p class="muted center">Waiting for the host to start the round…
      ${bonusesOn.length ? `<br>Bonuses on: ${bonusesOn.join(", ")}` : ""}</p>` : `
    <div class="card">
      <h2>Start a round</h2>
      <div class="choices">
        <label class="choice"><input type="radio" name="mode" value="DEMOCRACY" ${hostMode === "DEMOCRACY" ? "checked" : ""} onchange="hostMode=this.value">
          <span><b>Democracy</b><span class="muted">Players vote on each other's answers.</span></span></label>
        <label class="choice ${viewers.length ? "" : "disabled"}"><input type="radio" name="mode" value="JUDGE" ${hostMode === "JUDGE" ? "checked" : ""} ${viewers.length ? "" : "disabled"} onchange="hostMode=this.value">
          <span><b>Judge</b><span class="muted">${viewers.length ? "A viewer decides every answer." : "Needs a viewer to judge."}</span></span></label>
      </div>
      <div class="choices">
        <label class="choice"><input type="checkbox" id="bonus-allit" ${v.alliteration ? "checked" : ""} onchange="sendBonuses()">
          <span><b>✨ Alliteration bonus</b><span class="muted">"Big Blue Bus" for B scores 3: one per word starting with the letter.</span></span></label>
        <label class="choice"><input type="checkbox" id="bonus-clever" ${v.clever ? "checked" : ""} onchange="sendBonuses()">
          <span><b>⭐ Clever bonus</b><span class="muted">+1 if the judge stars an answer, or at least half the other players do.</span></span></label>
      </div>
      <div class="row">
        <label class="field">Judge
          <select id="judge" ${viewers.length ? "" : "disabled"} onchange="hostJudge=this.value">
            ${viewers.map((m) => `<option value="${m.id}" ${m.id === hostJudge ? "selected" : ""}>${esc(m.name)}</option>`).join("")}
          </select></label>
        <label class="field">Round length
          <select onchange="send('set_round_seconds',{seconds:+this.value})">
            ${v.round_lengths.map((s) => `<option value="${s}" ${s === v.round_seconds ? "selected" : ""}>${fmt(s)}</option>`).join("")}
          </select></label>
      </div>
      <div class="actions">
        <button class="btn-primary btn-lg" onclick="startRound()">Start round</button>
        <button class="btn-ghost" onclick="if(confirm('Reset everyone\\'s score to 0?'))send('reset_scores')">Reset scores</button>
      </div>
    </div>`;

  el("screen-lobby").innerHTML = `
    <div class="room-banner">
      <span class="muted small">Room code</span>
      <span class="room-code">${v.code}</span>
      <span class="muted small">${esc(link)}</span>
    </div>
    <div class="card">
      <div class="card-head"><h2>People</h2>
        <button class="btn-sm" onclick="send('set_role',{role:'${amPlayer ? "VIEWER" : "PLAYER"}'})">${amPlayer ? "Switch to viewer" : "Switch to player"}</button>
      </div>
      <ul class="people">${people}</ul>
    </div>
    <div class="card">
      <div class="card-head"><h2>Next list</h2>${amPlayer ? "" : '<span class="muted small">Players vote</span>'}</div>
      <div class="list-options">${ballot}</div>
    </div>
    ${hostCard}`;
}

function sendBonuses() {
  send("set_bonuses", { alliteration: el("bonus-allit").checked, clever: el("bonus-clever").checked });
}

function startRound() {
  send("start_round", { mode: hostMode, judge: hostMode === "JUDGE" ? hostJudge : null });
}

function renderPlaying() {
  const r = view.round;
  if (builtRound !== r.no) {           // build once per round, or typing would be wiped
    builtRound = r.no;
    const body = r.i_play
      ? r.categories.map((c, i) => `
          <label class="answer-row"><span class="num">${i + 1}</span><span class="cat">${esc(c)}</span>
            <input class="answer-input" maxlength="60" autocomplete="off" placeholder="${r.letter}…"
                   value="${esc(r.my_answers[i])}" oninput="saveAnswers()"></label>`).join("")
      : `<p class="muted small">You're watching. Answers appear as people type.</p><div id="watch"></div>`;
    el("screen-playing").innerHTML = `
      <div class="sticky-bar">
        ${letterBox(r.letter)}
        <div class="bar-middle"><div class="list-title">${esc(r.list_name)}</div>
          <div class="muted small">Everything must start with <b>${r.letter}</b></div></div>
        <div id="timer" class="timer"></div>
      </div>
      ${r.quote ? `<blockquote class="quote">“${esc(r.quote)}”${r.artist ? `<span class="muted"> · ${esc(r.artist)}</span>` : ""}</blockquote>` : ""}
      <div class="answers">${body}</div>`;
    startCountdown(r.seconds_left);
  }
  if (!r.i_play && r.table) renderWatchTable(r);   // watchers: redraw on every update
}

// Viewers and the judge: categories down the side, one column per player.
function renderWatchTable(r) {
  const head = r.table.map((p) => `<th>${esc(p.name)}</th>`).join("");
  const rows = r.categories.map((c, i) => `
    <tr><th scope="row">${esc(c)}</th>
      ${r.table.map((p) => {
        const a = (p.answers[i] || "").trim();
        const off = a && !startsRight(a, r.letter);
        return `<td class="${a ? (off ? "off" : "") : "empty"}">${a ? esc(a) : "—"}</td>`;
      }).join("")}</tr>`).join("");
  el("watch").innerHTML = `<div class="table-wrap"><table class="watch">
    <thead><tr><th></th>${head}</tr></thead><tbody>${rows}</tbody></table></div>`;
}

// Same idea as the server's check: ignore a leading The/A/An. (Display only; the server decides.)
function startsRight(text, letter) {
  const t = text.toLowerCase().replace(/^(the|a|an)\s+/, "");
  return t[0] && t[0].toUpperCase() === letter;
}

// Send what you've typed, at most every 250ms (watchers see it live).
let saveTimer = null;
function saveAnswers() {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => {
    const answers = [...document.querySelectorAll(".answer-input")].map((b) => b.value);
    send("save_answers", { answers });
  }, 250);
}

const STATUS = { blank: "Blank", wrong_letter: "Wrong letter", duplicate: "Duplicate" };

function renderReview() {
  const r = view.round;
  const judging = r.mode === "JUDGE" && r.acting_judge === view.me;
  const rows = r.entries.map((e) => {
    let pill, detail = "", controls = "";
    if (e.status !== "vote") {
      pill = `<span class="pill pill-bad">${STATUS[e.status]} · 0</span>`;
    } else {
      pill = e.base === null ? '<span class="pill">Undecided</span>'
        : `<span class="pill ${e.base === 1 ? "pill-good" : e.base === 0 ? "pill-bad" : "pill-warn"}">${pts(e.points)} pt</span>`;
      if (r.mode === "DEMOCRACY") detail = `<span class="tally">✓ ${e.yes} &nbsp;✗ ${e.no} &nbsp;of ${e.voters}</span>`;
      if (r.clever && r.mode === "DEMOCRACY" && e.stars) detail += `<span class="tally">⭐ ${e.stars}</span>`;
      if (e.is_clever) detail += '<span class="pill pill-star">⭐ Clever</span>';
      const star = r.clever ? `<button class="vote-btn star ${e.my_star ? "on" : ""}" onclick="send('star_answer',{slot:${e.slot}})">⭐ Clever</button>` : "";
      if (r.mode === "DEMOCRACY" && r.i_play && !e.mine) {
        controls = yesNo("vote_answer", e.slot, e.my_vote === true, e.my_vote === false) + star;
      } else if (judging) {
        controls = yesNo("judge_answer", e.slot, e.decision === true, e.decision === false) + star;
      }
    }
    const cls = e.status !== "vote" ? "settled" : e.base === null ? "" : e.base === 0 ? "rejected" : "accepted";
    return `<li class="entry ${cls}">
      <div class="entry-main">
        <span class="answer">${e.answer ? esc(e.answer) : "—"}</span>
        ${e.mine ? '<span class="mine">Your answer</span>' : ""}
      </div>
      <div class="entry-meta">${pill}${detail}</div>
      ${controls ? `<div class="controls">${controls}</div>` : ""}</li>`;
  }).join("");

  const canNext = isHost() || judging;
  const last = r.index === r.categories.length - 1;
  el("screen-review").innerHTML = `
    <div class="sticky-bar">
      ${letterBox(r.letter)}
      <div class="bar-middle"><div class="muted small">Category ${r.index + 1} of ${r.categories.length}
        · ${r.mode === "JUDGE" ? "Judge" : "Democracy"}${r.alliteration ? " · ✨ Alliteration" : ""}${r.clever ? " · ⭐ Clever" : ""}</div>
        <div class="list-title">${esc(r.category)}</div></div>
    </div>
    <ul class="entries">${rows}</ul>
    ${canNext
      ? `<button class="btn-primary btn-lg btn-block" onclick="send('next')" ${r.all_decided ? "" : "disabled"}>
           ${r.all_decided ? (last ? "Finish round" : "Next category") : "Waiting for every answer to be decided…"}</button>`
      : `<p class="muted center">${r.all_decided ? "Waiting for the host to move on…" : "Voting in progress…"}</p>`}`;
}

function yesNo(event, slot, yesOn, noOn) {
  return `<button class="vote-btn yes ${yesOn ? "on" : ""}" onclick="send('${event}',{slot:${slot},yes:true})">✓ Yes</button>
          <button class="vote-btn no ${noOn ? "on" : ""}" onclick="send('${event}',{slot:${slot},yes:false})">✗ No</button>`;
}

function letterBox(letter) {
  return `<div class="letter"><span class="letter-label">LETTER</span>${letter}</div>`;
}

// ---------------------------------------------------------------- //
// Helpers
// ---------------------------------------------------------------- //
function startCountdown(seconds) {
  stopCountdown();
  const endsAt = Date.now() + seconds * 1000;
  const tick = () => {
    const left = Math.max(0, Math.round((endsAt - Date.now()) / 1000));
    const t = el("timer");
    if (t) { t.textContent = fmt(left); t.classList.toggle("urgent", left <= 10); }
  };
  tick();
  countdown = setInterval(tick, 250);
}
function stopCountdown() { clearInterval(countdown); countdown = null; }

let toastTimer = null;
function toast(msg) {
  const t = el("toast");
  t.textContent = msg.replaceAll("_", " ").toLowerCase();
  t.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (t.hidden = true), 3000);
}

// Make text safe to put in the page (a name can't inject HTML).
function esc(text) {
  return String(text ?? "").replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}
