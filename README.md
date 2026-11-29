# Fattegories

A Scattergories-style party game played in the browser. One person creates a room,
others join with a 4-letter code or a link, and rounds are played and scored together.

Status: the basic game is playable (rooms, list voting, timed rounds, democracy and judge
review, scores). See [Next work](#next-work) for what's left.

---

## Run it

```bash
python3 -m venv .venv
source .venv/bin/activate          # fish: source .venv/bin/activate.fish
pip install -r requirements.txt
python app.py
```

Open http://localhost:5050. Other devices on the same Wi-Fi use `http://<this machine's IP>:5050`.
Each browser is one person (the identity token is kept in `localStorage`), so to play several
people on one machine use different browsers or browser profiles.

Checks: `python -m unittest` (run from the project root).

---

## How the code is organised

| File | Job |
|---|---|
| `store.py` | **The one place data lives** (in memory): the lists, rooms, secret tokens, open connections. |
| `rooms.py` | Rules for one room: members, roles, host, drop vs exit, lobby settings, starting/ending rounds, what each person may see (`view`). |
| `game.py` | Rules for one round: answers, letter check, duplicates, democracy votes, judge decisions, scoring. |
| `app.py` | **Routing only.** Socket.IO events → store/room → send each person their own view. |
| `data/lists.json` | Game content: lists (name, artist, quote, categories). Each new room takes a copy. |
| `templates/index.html`, `static/app.js`, `static/style.css` | The page. `app.js` only displays what the server sends. |
| `tests/` | The agent's own checks (the developer tests by hand in the browser). |

Principles to keep:
- Rules live in `rooms.py` / `game.py`; they never read the clock or global randomness: time and RNG are passed in.
- `app.py` contains no game logic.
- All data goes through `store.py`.
- Secret tokens never appear in any view. Players never receive other players' answers during play.

---

## Agreed rules (the source of truth)

**Rooms**
- Room states: `LOBBY` or `IN_GAME` (a round is being played). The room returns to the lobby between rounds.
- Found by 4-letter code or a link `/room/CODE`. A link only offers *Join* (no *Create*).
- Deleted 30 seconds after nobody is present. No size limit.
- Names aren't unique and can't be changed; member ids are the unique key.

**People**
- Joining defaults to **player**; **viewer** must be chosen. Joining during a round always makes you a viewer.
- Roles persist; people switch player/viewer themselves in the lobby.
- **Drop** (closed tab, lost connection, refresh) = shown as away; the same browser comes back as the same person (secret token in `localStorage`), as a player if they were one.
- **Exit** (button) = removed for good; the token stops working and every open tab of that browser returns to the start screen.
- The creator starts as host and can hand the role to anyone. If the host drops or exits, a random present member becomes host. The last person present is host.

**A round**
- Players vote for the next list in the lobby; the host presses *Start round*: the list with the most votes wins (random tie-break; random list if no votes).
- The host picks the round length (1–4 min) and the mode each round: **democracy** or **judge**. The judge must be a present **viewer**; with no viewers there's no judge mode.
- Letter: uniform random, never Q U V X Y Z. Nobody can change it.
- The round ends only when the timer runs out. The host can **End round** at any time (points from categories already finished in review are kept).
- Viewers and the judge watch a live table of everyone's answers (categories × players). Players never see it.

**Review** (one category at a time, answers anonymous)
- Blank, wrong letter and duplicates score 0 automatically and skip the vote. Duplicates and the letter check ignore case, extra spaces and a leading "The/A/An".
- Democracy: present players vote, never on their own answer. Majority yes = 1, majority no = 0, **tie = 0.5**. An answer is decided once the remaining votes can't change its result. Only present players count, so a review can't get stuck. Votes can be changed until *Next*.
- Judge: the judge says yes (1) or no (0). If the judge isn't present, the host judges.
- *Next* is manual (host, or the judge in judge mode) and only possible once every answer in the category is decided.
- Scores carry over between rounds until the host resets them (lobby).

---

## Working agreement for agents

The developer supervises every change. Work like this:

1. **One small step at a time.** Before writing any code, say what will change, file by file, in a few lines, and **wait for an explicit yes**.
2. **Ask questions one at a time**, short and concrete. No walls of text.
3. **Don't invent rules or features.** If something must be decided to make code work, ask; if you must fill a gap, say so plainly when handing over.
4. **The developer tests by hand** in the browser. Keep `tests/` passing as your own check (`python -m unittest`), but don't present test counts as proof, and don't take UI screenshots. Tell the developer what to try.
5. **Git:** never run `fetch`, `pull` or `push`. The developer does all remote operations (the SSH key has a passphrase). Commit locally only when asked.
6. **Servers:** don't start, stop or kill the developer's server; tell them when to restart.
7. Keep the structure above: rules in `rooms.py`/`game.py`, data in `store.py`, routing only in `app.py`.

Two people use this project: the developer, and a non-coding colleague who designed the game's
content and extra rules (the song lists, bonuses). Explain things to the colleague in plain English.

---

## Next work

In order, each as small supervised steps:

1. **Hosting behind Caddy** on the home server (developer leads). Notes:
   - Bind to `127.0.0.1` behind Caddy (currently `0.0.0.0` for LAN testing) and `reverse_proxy` to it; Caddy passes WebSockets through.
   - State is in memory, so run **exactly one process**. The current server is Werkzeug's dev server (`allow_unsafe_werkzeug=True`); choose a production setup that keeps a single process.
   - Read the host/port from the environment rather than hard-coding them.
2. **Bring back the colleague's extras** (they're agreed): alliteration bonus, clever ⭐ bonus, host score edits, and the song quote on the letter screen (`quote` and `artist` are already in `data/lists.json`). The earlier prototype on the `scratch` branch implements all four: `git show scratch:game.py`.
3. **Stop showing member ids** on screen.
4. **Upgrade Python.** The current venv is 3.9 (end of life); code is written to run on it.

Known, accepted for now: a server restart loses all rooms; the judge sees who wrote each answer while watching.

## Branches

- `main` / `dev`: this version.
- `scratch`: the earlier prototype, kept for reference (includes the extras and a plain-English guide).
