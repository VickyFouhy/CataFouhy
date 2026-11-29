/*
  game.js - runs in each player's BROWSER.

  Its whole job:
    1. Tell the server when you click or type something  (socket.emit)
    2. When the server sends a new snapshot, redraw     (socket.on("state"))

  It never decides the rules. It just draws whatever the server says.
*/

// ===================================================================
// 1. Who am I?
// ===================================================================
// Each browser tab gets a random id, saved in sessionStorage so a page refresh
// keeps you in your game. sessionStorage is separate for each TAB, so you can
// test on your own by opening two tabs and pretending to be two players.
let myId = sessionStorage.getItem("player_id");
if (!myId) {
  myId = Math.random().toString(36).slice(2) + Date.now().toString(36);
  sessionStorage.setItem("player_id", myId);
}

// ===================================================================
// Light / dark mode
// ===================================================================
// This is just how the page LOOKS, so it never talks to the server.
// The choice is saved in localStorage (shared by every tab, and kept after you
// close the browser), unlike sessionStorage above, which is one per tab.
function toggleTheme() {
  const goDark = document.documentElement.dataset.theme !== "dark";
  if (goDark) document.documentElement.dataset.theme = "dark";
  else delete document.documentElement.dataset.theme;
  localStorage.setItem("theme", goDark ? "dark" : "light");
  showThemeIcon();
}
// The button shows what you'd switch TO: a moon in light mode, a sun in dark mode.
function showThemeIcon() {
  const dark = document.documentElement.dataset.theme === "dark";
  document.getElementById("theme-toggle").textContent = dark ? "☀️" : "🌙";
}
showThemeIcon();

// ===================================================================
// 2. Connect to the server and listen for messages
// ===================================================================
const socket = io();          // opens the live connection
let state = null;             // the latest snapshot from the server (null = not in a game)
let answersBuiltFor = null;   // which round the answer boxes on screen belong to
let countdown = null;         // the repeating timer that updates the clock

socket.on("connect", () => {
  // If we were in a game before a refresh, ask to be put back in it.
  const code = sessionStorage.getItem("game_code");
  if (code) socket.emit("rejoin", { player_id: myId, code: code });
});

socket.on("state", (newState) => {
  state = newState;
  if (state) sessionStorage.setItem("game_code", state.code);
  else sessionStorage.removeItem("game_code");
  render();
});

socket.on("error_msg", (message) => showToast(message));

// ===================================================================
// 3. Things you can do: each one sends an event to the server
// ===================================================================
function nameTyped() {
  return document.getElementById("name-input").value.trim();
}

function createGame() {
  socket.emit("create_game", { player_id: myId, name: nameTyped() });
}

function joinGame() {
  const code = document.getElementById("code-input").value.trim();
  socket.emit("join_game", { player_id: myId, name: nameTyped(), code: code });
}

function leaveGame() {
  socket.emit("leave_game");
  sessionStorage.removeItem("game_code");
  state = null;
  render();
}

function saveSettings() {
  socket.emit("update_settings", {
    mode: document.querySelector("input[name=mode]:checked").value,
    timer_seconds: document.getElementById("timer-select").value,
    total_rounds: document.getElementById("rounds-select").value,
    alliteration: document.getElementById("allit-check").checked,   // true or false
    clever_bonus: document.getElementById("clever-check").checked,
  });
}

function setJudge(playerId) { socket.emit("set_judge", { player_id: playerId }); }
function cleverVote(cat, slot) { socket.emit("clever_vote", { cat: cat, slot: slot }); }

function startGame()        { socket.emit("start_game"); }
function voteList(index)    { socket.emit("vote_list", { index: index }); }
function lockInList()       { socket.emit("lock_in_list"); }
function newLetter()        { socket.emit("new_letter"); }
function keepLetter()       { socket.emit("keep_letter"); }
function nextCategory()     { socket.emit("next_category"); }
function nextRound()        { socket.emit("next_round"); }
function playAgain()        { socket.emit("play_again"); }
// vote is true (Yes) or false (No). "slot" is the answer's position on screen:
// we never know WHO wrote it, which keeps it anonymous.
function voteAnswer(cat, slot, vote) { socket.emit("vote_answer", { cat: cat, slot: slot, vote: vote }); }

function sendAnswers() {
  // Runs on every keystroke, so the server always has your latest answers
  // even if the timer runs out mid-word.
  const boxes = document.querySelectorAll(".answer-input");
  socket.emit("save_answers", { answers: Array.from(boxes, (box) => box.value) });
}

function imDone() {
  sendAnswers();
  socket.emit("done");
}

// ===================================================================
// 4. Drawing the screen
// ===================================================================
function render() {
  const phase = state ? state.phase : "home";

  // Show the one <section> for this phase and hide the rest.
  for (const section of document.querySelectorAll("main > section")) {
    section.hidden = section.id !== "screen-" + phase;
  }

  // The little bar in the top corner.
  document.getElementById("room-info").innerHTML = !state ? "" : `
    Room <span class="code">${state.code}</span>
    ${state.round > 0 ? ` · Round ${state.round}/${state.total_rounds}` : ""}
    <button class="link" onclick="leaveGame()">Leave</button>`;

  if (phase !== "playing") stopCountdown();
  if (phase !== "round_results" && phase !== "final") editingScores = false;

  if (phase === "lobby") renderLobby();
  if (phase === "list_vote") renderListVote();
  if (phase === "playing") renderPlaying();
  if (phase === "review") renderReview();
  if (phase === "round_results") renderRoundResults();
  if (phase === "final") renderFinal();
}

function renderLobby() {
  const s = state;
  const players = s.players.map((p) => `
    <li>${esc(p.name)}
      ${p.id === s.host_id ? (s.mode === "judge" ? '<span class="tag">⚖️ judge</span>' : '<span class="tag">👑 host</span>') : ""}
      ${p.id === myId ? '<span class="muted">(you)</span>' : ""}
      ${p.connected ? "" : '<span class="muted">(away)</span>'}
    </li>`).join("");

  let settings;
  if (s.is_host) {
    settings = `
      <label class="choice">
        <input type="radio" name="mode" value="vote" ${s.mode === "vote" ? "checked" : ""} onchange="saveSettings()">
        <span><b>🗳️ Player vote</b><br><span class="muted">Everyone plays. Players vote out answers they don't buy.</span></span>
      </label>
      <label class="choice">
        <input type="radio" name="mode" value="judge" ${s.mode === "judge" ? "checked" : ""} onchange="saveSettings()">
        <span><b>⚖️ Judge mode</b><br><span class="muted">One person judges instead of playing. Their word is final.</span></span>
      </label>
      ${s.mode === "judge" ? `
      <label class="field">Who's the judge?
        <select id="judge-select" onchange="setJudge(this.value)">
          ${s.players.filter((p) => p.connected).map((p) =>
            `<option value="${esc(p.id)}" ${p.id === s.host_id ? "selected" : ""}>${esc(p.name)}${p.id === myId ? " (you)" : ""}</option>`).join("")}
        </select>
        <span class="muted small">Picking someone else makes them the host too, so they'll run the game.</span>
      </label>` : ""}
      <h3>Bonus points <span class="muted small">(optional)</span></h3>
      <label class="choice">
        <input type="checkbox" id="allit-check" ${s.alliteration ? "checked" : ""} onchange="saveSettings()">
        <span><b>✨ Alliteration</b><br><span class="muted">1 point for every word starting with the letter: "Elly Elephant" for E = 2 points.</span></span>
      </label>
      <label class="choice">
        <input type="checkbox" id="clever-check" ${s.clever_bonus ? "checked" : ""} onchange="saveSettings()">
        <span><b>⭐ Clever bonus</b><br><span class="muted">A ⭐ button while reviewing. A really clever answer can earn +1.</span></span>
      </label>
      <div class="row">
        <label class="field">Timer
          <select id="timer-select" onchange="saveSettings()">
            ${options([60, 90, 120, 180, 240], s.timer_seconds, (v) => formatTime(v))}
          </select>
        </label>
        <label class="field">Rounds
          <select id="rounds-select" onchange="saveSettings()">
            ${options([1, 2, 3, 4, 5, 6, 8, 10], s.total_rounds)}
          </select>
        </label>
      </div>
      <button class="big" onclick="startGame()">Start game</button>`;
  } else {
    settings = `
      <p>${s.mode === "judge"
        ? `⚖️ Judge mode: <b>${esc((s.players.find((p) => p.id === s.host_id) || {}).name || "the host")}</b> judges every answer`
        : "🗳️ Player vote: everyone votes on answers"}</p>
      <p>⏱️ ${formatTime(s.timer_seconds)} per round · ${s.total_rounds} rounds</p>
      <p>✨ Alliteration bonus: <b>${s.alliteration ? "on" : "off"}</b> · ⭐ Clever bonus: <b>${s.clever_bonus ? "on" : "off"}</b></p>
      <p class="muted">Waiting for the host to start…</p>`;
  }

  el("screen-lobby").innerHTML = `
    <p class="center">Tell your friends to join with code <span class="code big-code">${s.code}</span></p>
    <div class="card"><h2>Players (${s.players.length})</h2><ul class="players">${players}</ul></div>
    <div class="card"><h2>Settings</h2>${settings}</div>`;
}

function renderListVote() {
  const s = state;
  const cards = s.list_options.map((o) => `
    <button class="list-option ${s.my_list_vote === o.index ? "chosen" : ""} ${o.played ? "played" : ""}" onclick="voteList(${o.index})">
      <span class="list-name">${esc(o.name)}${o.played ? ' <span class="tag">played</span>' : ""}</span>
      <span class="muted">${o.votes ? "🗳️".repeat(o.votes) : "no votes yet"}</span>
    </button>`).join("");

  el("screen-list_vote").innerHTML = `
    <h2 class="center">Round ${s.round + 1}: which list?</h2>
    <p class="center muted">${s.votes_in} of ${s.voters} voted</p>
    <div class="list-options">${cards}</div>
    ${s.is_host ? '<p class="center"><button onclick="lockInList()">Stop waiting, lock it in</button></p>' : ""}`;
}

function renderPlaying() {
  const s = state;

  // IMPORTANT: we only build the answer boxes ONCE per round. If we rebuilt
  // them every time a snapshot arrived (e.g. someone else pressed "done"),
  // whatever you were halfway through typing would get wiped!
  // The key also includes letter_confirmed, so the screen is redrawn exactly once
  // more when the host presses "Keep it" (letter screen gone, clock starts).
  const buildKey = `${s.round_token}:${s.letter_confirmed}`;
  if (answersBuiltFor !== buildKey) {
    answersBuiltFor = buildKey;
    let body;
    if (s.i_am_playing) {
      body = s.categories.map((cat, i) => `
        <label class="answer-row">
          <span class="num">${i + 1}</span>
          <span class="cat">${esc(cat)}</span>
          <input class="answer-input" maxlength="60" autocomplete="off"
                 placeholder="${s.letter}…"
                 value="${esc(s.my_answers[i])}" oninput="sendAnswers()">
        </label>`).join("") +
        `<button class="big" id="done-btn" onclick="imDone()">I'm done!</button>`;
    } else {
      const why = s.mode === "judge" && s.is_host
        ? "You're the judge. Sit back and get ready to be ruthless. ⚖️"
        : "You joined mid-round, so you'll play from the next one.";
      body = `<p class="muted">${why}</p><ol class="judge-cats">${s.categories.map((c) => `<li>${esc(c)}</li>`).join("")}</ol>`;
    }
    // Until the host keeps the letter, the big "Your letter is" screen covers everything.
    // The host gets Keep / Switch buttons; everyone else waits.
    let splash = "";
    if (!s.letter_confirmed) {
      const host = (s.players.find((p) => p.id === s.host_id) || {}).name || "the host";
      const choice = s.is_host
        ? `<div class="splash-buttons">
             <button onclick="keepLetter()">✓ Keep ${s.letter}</button>
             <button onclick="newLetter()">🔀 Switch letter</button>
           </div>`
        : `<p class="splash-wait">Waiting for ${esc(host)} to keep or switch the letter…</p>`;
      splash = `
      <div id="letter-splash" class="splash waiting">
        <div>Your letter is</div>
        <div class="splash-letter">${s.letter}</div>
        ${s.list_quote ? `
        <blockquote class="splash-quote">
          “${esc(s.list_quote)}”
          <footer>${esc(s.list_name)}${s.list_artist ? `, ${esc(s.list_artist)}` : ""}</footer>
        </blockquote>` : ""}
        ${choice}
      </div>`;
    }
    // "sticky-bar" stays pinned to the top of the screen while you scroll (see style.css).
    el("screen-playing").innerHTML = `
      <div class="sticky-bar">
        ${letterBox(s.letter)}
        <div class="bar-middle">
          <div class="list-title">${esc(s.list_name)}</div>
          <div class="muted">Everything must start with <b>${s.letter}</b></div>
        </div>
        <div id="timer" class="timer"></div>
      </div>
      <p id="done-list" class="muted"></p>
      <div class="answers">${body}</div>
      ${splash}`;
    if (s.letter_confirmed) {
      startCountdown(s.seconds_left);
    } else {
      stopCountdown();
      el("timer").textContent = formatTime(s.timer_seconds);   // full time, not ticking yet
    }
  }

  // These bits CAN change while you're typing, so we update them on their own.
  const finished = s.players.filter((p) => p.done).map((p) => esc(p.name));
  el("done-list").innerHTML = finished.length ? "✅ Done: " + finished.join(", ") : "";
  if (s.i_am_done) {
    document.querySelectorAll(".answer-input").forEach((box) => (box.disabled = true));
    const btn = el("done-btn");
    if (btn) { btn.disabled = true; btn.textContent = "Waiting for everyone else…"; }
  }
}

const STATUS_LABELS = {
  ok: "✓ 1 pt",
  blank: "blank",
  wrong_letter: "wrong letter",
  rejected: "rejected",
  duplicate: "same as someone else: 0 pts",
};

function renderReview() {
  const s = state;
  const cat = s.review_index;
  const isLast = cat === s.categories.length - 1;

  const rows = s.entries.map((e) => {
    // Blank and wrong-letter answers are out automatically, so there's nothing to vote on.
    const canBeJudged = e.status !== "blank" && e.status !== "wrong_letter";
    const iCanVote = canBeJudged && ((s.mode === "judge" && s.is_host) || (s.can_vote && !e.is_mine));
    let controls = "";

    if (iCanVote) {
      controls = s.mode === "judge"
        ? yesNoButtons(cat, e.slot, !e.rejected, e.rejected)               // judge: current decision highlighted
        : yesNoButtons(cat, e.slot, e.my_vote === true, e.my_vote === false); // player: YOUR vote highlighted
      if (s.clever_bonus) {
        const count = s.mode === "vote" ? ` · ${e.clever_votes}` : "";
        controls += `<button class="vote-btn clever ${e.my_clever ? "on" : ""}" onclick="cleverVote(${cat}, ${e.slot})">⭐ Clever +1${count}</button>`;
      }
    } else if (e.is_mine) {
      controls = '<span class="mine">your answer</span>';
    }

    // What this answer is worth right now, e.g. "✓ 2 pts ⭐ clever"
    let worth = STATUS_LABELS[e.status];
    if (e.status === "ok") worth = `✓ ${e.points} pt${e.points === 1 ? "" : "s"}${e.is_clever ? " · ⭐ clever!" : ""}`;
    const tally = s.mode === "vote" && canBeJudged
      ? `<span class="tally">✓ ${e.yes} · ✗ ${e.no}</span>` : "";

    return `
      <li class="entry ${e.status} ${e.is_clever ? "is-clever" : ""}">
        <span class="answer">${e.answer ? esc(e.answer) : "-"}</span>
        <span class="badge">${worth} ${tally}</span>
        <span class="controls">${controls}</span>
      </li>`;
  }).join("");

  // Keep it short: the Yes / No buttons explain themselves.
  // Players waiting on the judge have no buttons, so they get told what's happening.
  // Everyone who CAN vote gets one line about the ⭐, if the clever bonus is on.
  const waitingOnJudge = s.mode === "judge" && !s.is_host;
  let hint = "";
  if (waitingOnJudge) hint = "The judge is deciding… ⚖️";
  else if (s.clever_bonus) hint = "Tap ⭐ for a clever answer: +1 extra point.";

  el("screen-review").innerHTML = `
    <div class="sticky-bar">
      ${letterBox(s.letter)}
      <div class="bar-middle">
        <div class="muted">Category ${cat + 1} of ${s.categories.length}</div>
        <div class="list-title">${esc(s.categories[cat])}</div>
      </div>
    </div>
    ${hint ? `<p class="muted">${hint}</p>` : ""}
    <ul class="entries">${rows}</ul>
    ${s.is_host
      ? `<button class="big" onclick="nextCategory()">${isLast ? "Finish round →" : "Next category →"}</button>`
      : '<p class="muted center">The host will move on when everyone is ready.</p>'}`;
}

// The red box with "LETTER" written above the letter itself.
function letterBox(letter) {
  return `<div class="letter"><span class="letter-label">LETTER</span>${letter}</div>`;
}

function yesNoButtons(cat, slot, yesOn, noOn) {
  return `
    <button class="vote-btn yes ${yesOn ? "on" : ""}" onclick="voteAnswer(${cat}, ${slot}, true)">✓ Yes</button>
    <button class="vote-btn no ${noOn ? "on" : ""}" onclick="voteAnswer(${cat}, ${slot}, false)">✗ No</button>`;
}

function renderRoundResults() {
  const s = state;
  // One line per category. Each answer is a coloured "chip" with no name on it.
  const rows = s.summary.map((row) => `
    <div class="summary-row">
      <div class="cat">${esc(row.category)}</div>
      <div class="chips">
        ${row.answers.length
          ? row.answers.map((a) => `<span class="chip ${a.status} ${a.is_mine ? "mine" : ""}"
                                       title="${STATUS_LABELS[a.status]}">${esc(a.answer)}${
                                         a.points > 0 ? ` <b class="chip-pts">+${a.points}${a.is_clever ? "⭐" : ""}</b>` : ""
                                       }</span>`).join("")
          : '<span class="muted">nobody answered</span>'}
      </div>
    </div>`).join("");
  const isLast = s.round >= s.total_rounds;

  el("screen-round_results").innerHTML = `
    <div class="sticky-bar">
      ${letterBox(s.letter)}
      <div class="bar-middle">
        <div class="muted">Round ${s.round} of ${s.total_rounds}</div>
        <div class="list-title">Results: ${esc(s.list_name)}</div>
      </div>
    </div>
    <div class="card">
      <p class="muted legend">
        <span class="chip ok">counted</span>
        <span class="chip duplicate">duplicate</span>
        <span class="chip rejected">rejected</span>
        <span class="chip mine">yours (outlined)</span>
      </p>
      ${rows}
    </div>
    ${scoreCard()}
    ${s.is_host
      ? `<button class="big" onclick="nextRound()">${isLast ? "See final scores 🏆" : "Next round →"}</button>`
      : '<p class="muted center">Waiting for the host…</p>'}`;
}

function renderFinal() {
  el("screen-final").innerHTML = `
    <h2 class="center">🏆 Final scores</h2>
    <div class="card">${standings()}</div>
    ${scoreCard()}
    ${state.is_host ? '<button class="big" onclick="playAgain()">Back to lobby</button>' : ""}`;
}

// ===================================================================
// 5. Little helpers
// ===================================================================
function el(id) {
  return document.getElementById(id);
}

// Turn special characters into safe ones before putting text into HTML.
// Without this, someone could name themselves <script>…</script> and run code
// on everyone else's screen. Always escape text that came from a user!
function esc(text) {
  return String(text ?? "")
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}

function options(values, current, label = (v) => v) {
  return values.map((v) => `<option value="${v}" ${v === current ? "selected" : ""}>${label(v)}</option>`).join("");
}

function formatTime(seconds) {
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

// Everyone who's being scored (in judge mode that's everyone except the judge), best first.
function rankedPlayers() {
  return [...state.players]
    .filter((p) => !(state.mode === "judge" && p.id === state.host_id))
    .sort((a, b) => b.score - a.score);
}

function standings() {
  const medals = ["🥇", "🥈", "🥉"];
  return `<ol class="standings">${rankedPlayers().map((p, i) =>
    `<li><span>${medals[i] || ""} ${esc(p.name)}</span><b>${p.score}</b></li>`).join("")}</ol>`;
}

// ---------- The round-by-round scoreboard (+ host editing) ----------
// editingScores lives only in the host's browser: it just decides whether the
// - / + buttons are showing. The actual points always live on the server.
let editingScores = false;

function toggleEditScores() {
  editingScores = !editingScores;
  render();
}

function adjustPoints(playerId, round, change) {
  socket.emit("adjust_points", { player_id: playerId, round: round, change: change });
}

function scoreCard() {
  const s = state;
  const editing = s.is_host && editingScores;
  const rounds = Array.from({ length: s.round }, (_, i) => i + 1);   // [1, 2, 3, ...]
  let anyEdited = false;

  const rows = rankedPlayers().map((p) => {
    const cells = rounds.map((r) => {
      const points = p.rounds[r - 1];
      const edited = p.edited[r - 1];
      if (edited) anyEdited = true;
      const shown = `${points}${edited ? '<sup title="changed by the host">*</sup>' : ""}`;
      if (!editing) return `<td>${shown}</td>`;
      return `<td><div class="edit-cell">
                <button class="adj" onclick="adjustPoints('${p.id}', ${r}, -1)">−</button>
                <span>${shown}</span>
                <button class="adj" onclick="adjustPoints('${p.id}', ${r}, 1)">+</button>
              </div></td>`;
    }).join("");
    return `<tr><td class="name">${esc(p.name)}</td>${cells}<td class="total">${p.score}</td></tr>`;
  }).join("");

  return `
    <div class="card">
      <div class="card-head">
        <h2>Scoreboard</h2>
        ${s.is_host ? `<button onclick="toggleEditScores()">${editing ? "✓ Done editing" : "✏️ Edit scores"}</button>` : ""}
      </div>
      <div class="table-wrap"><table class="scores">
        <tr><th></th>${rounds.map((r) => `<th>R${r}</th>`).join("")}<th>Total</th></tr>
        ${rows}
      </table></div>
      ${anyEdited ? '<p class="muted small">* changed by the host</p>' : ""}
    </div>`;
}

function startCountdown(seconds) {
  stopCountdown();
  const endsAt = Date.now() + seconds * 1000;
  const tick = () => {
    const left = Math.max(0, Math.round((endsAt - Date.now()) / 1000));
    const timer = el("timer");
    if (timer) {
      timer.textContent = formatTime(left);
      timer.classList.toggle("urgent", left <= 10);
    }
  };
  tick();
  countdown = setInterval(tick, 250);
}

function stopCountdown() {
  clearInterval(countdown);
  countdown = null;
}

let toastTimer = null;
function showToast(message) {
  const toast = el("toast");
  toast.textContent = message;
  toast.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (toast.hidden = true), 3500);
}

// Pressing Enter in the code box = clicking Join.
el("code-input").addEventListener("keydown", (e) => { if (e.key === "Enter") joinGame(); });
