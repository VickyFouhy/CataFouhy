# Fattegories

A Scattergories-style party game played in the browser, with category lists named after songs.

## ▶ [Play now: casa.graphsandpolynomials.xyz](https://casa.graphsandpolynomials.xyz)

One person creates a room and shares the 4-letter code or link. Everyone else joins on
their phone or laptop. No sign-up needed.

---

## How to play

1. **Create or join a room.** Join as a *player*, or tick *viewer* to watch (or to judge).
2. **Vote for a list.** Players vote in the lobby for which song's list to play next.
3. **The host starts the round.** A random letter is drawn and the clock starts.
   Write one answer per category, each starting with that letter.
4. **Review.** When time's up, answers are reviewed one category at a time, anonymously.
   Players vote on each other's answers (*democracy*), or a viewer decides (*judge*).
5. **Back to the lobby.** Everyone sees their total and what they gained that round
   (e.g. `23 +7`), and the round winner is marked. Play as many rounds as you like.

### Scoring

| Answer | Points |
|---|---|
| Accepted | 1 |
| Vote tied | ½ |
| Rejected, blank, wrong letter, or the same as someone else's | 0 |
| ✨ **Alliteration** bonus (if on): "Big Blue Bus" for B | 3 (1 per word starting with the letter) |
| ⭐ **Clever** bonus (if on): the judge stars it, or at least half the other players do | +1 |

"The", "A" and "An" at the start are ignored, and so are capital letters and extra spaces.
So "The Beatles" counts for B, and is the same answer as "beatles".

---

## Full rules

**Rooms**
- Join with a 4-letter code or a `/room/CODE` link. No size limit.
- A room is deleted 30 seconds after everyone has left.

**People**
- Joining makes you a **player** unless you choose **viewer**. Anyone who joins during a round is a viewer.
- You can switch between player and viewer in the lobby.
- Closing the tab or losing connection marks you as *away*. Come back in the same browser and you're the same person.
- The **Exit** button removes you from the room for good.
- The creator starts as **host** and can hand the role to anyone. If the host leaves, someone else present becomes host.

**A round**
- The list with the most player votes is played (ties broken at random).
- The host picks the round length (1–4 minutes), the mode (democracy or judge) and the bonuses.
  Judge mode needs a viewer to be the judge.
- The letter is random and never Q, U, V, X, Y or Z.
- The round ends when the timer runs out. The host can end it early.
- Viewers and the judge can watch everyone's answers appear live. Players can't.

**Review**
- Blank answers, wrong letters and duplicates score 0 automatically.
- **Democracy:** players vote yes or no on everyone else's answers. Majority wins, and a tie gets ½ point.
  An answer is settled as soon as the remaining votes can't change it.
- **Judge:** the judge says yes or no. If the judge is away, the host decides.
- The host (or judge) moves to the next category once every answer is settled.
- Scores carry over between rounds. The host can adjust a score by a point, or reset everyone's, in the lobby.

---

## Run it yourself

Needs Python 3.9 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate          # fish: source .venv/bin/activate.fish
pip install -r requirements.txt
python app.py
```

Open http://localhost:5050. Each browser counts as one person, so use different browsers
to test with several people.

Tests: `python -m unittest`

To host it publicly behind Caddy, see [deploy/README.md](deploy/README.md).

### Add or edit lists

All lists are in [`data/lists.json`](data/lists.json). Each has a song name, artist, a short
quote shown during the round, and its categories. Restart the server after editing.

---

## How the code is organised

| File | Job |
|---|---|
| `store.py` | All data, in memory: lists, rooms, player tokens, connections. |
| `rooms.py` | Rules for one room: members, host, roles, lobby, starting and ending rounds, what each person sees. |
| `game.py` | Rules for one round: answers, letter and duplicate checks, voting, judging, bonuses, scoring. |
| `app.py` | Routing only: Socket.IO events in, each person's view out. |
| `wsgi.py`, `gunicorn.conf.py`, `deploy/` | Production hosting. |
| `templates/`, `static/` | The web page. It only displays what the server sends. |
| `data/lists.json` | The song lists and categories. |

The game rules (`rooms.py`, `game.py`) don't know about the web server, the clock or randomness:
time and random numbers are passed in, which keeps them easy to test.

## Known limits

- Restarting the server ends all games, because rooms are kept in memory.
- There are no accounts: anyone with a room's code can join it.
- Member ids are still shown on screen; they'll be hidden.

## License

[MIT](LICENSE)
