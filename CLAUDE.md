# Instructions for agents working on Fattegories

The game's rules and code layout are in [README.md](README.md). The rules there are agreed:
don't change them without asking.

## Working agreement

The developer supervises every change.

1. **One small step at a time.** Before writing code, say what will change, file by file, in a
   few lines, and **wait for an explicit yes**.
2. **Ask questions one at a time**, short and concrete. No walls of text.
3. **Don't invent rules or features.** If something must be decided, ask. If you had to fill a
   gap, say so plainly when handing over.
4. **The developer tests by hand** in the browser. Keep `tests/` passing as your own check
   (`python -m unittest`), but don't present test counts as proof, and don't take UI
   screenshots. Tell the developer what to try.
5. **Git:** never run `fetch`, `pull` or `push`; the developer does all remote operations.
   Commit locally only when asked.
6. **Servers:** don't start, stop or kill the developer's server; say when to restart it.
   To test from phones on the same Wi-Fi, the developer starts it with
   `env HOST=0.0.0.0 python app.py` and opens `http://<this Mac's IP>:5050`.

## Code principles

- Rules live in `rooms.py` (one room) and `game.py` (one round). They never read the clock or
  global randomness: time and RNG are passed in.
- All data goes through `store.py`.
- `app.py` is routing only, with no game logic.
- Secret tokens never appear in any view. Players never receive other players' answers during play.
- The production server runs **one process** (rooms are in memory).

## People

Two people work on this project: the developer, and a non-coding colleague who designs the
game's content (the song lists and categories) and extra rules. Explain things to the colleague
in plain English. When helping with lists, suggest options and let them choose; don't write
lists for them unless asked.

## To do

1. Stop showing member ids on screen.
2. Upgrade Python locally (the local venv is 3.9; production needs 3.10+). Code must still run on 3.9 until then.

## Branches

- `main`: current version.
- `dev`: behind `main`; bring it up to date before using it.
- `scratch`: the earlier prototype, kept for reference.
