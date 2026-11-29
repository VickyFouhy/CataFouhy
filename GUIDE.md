# Fattegories: the plain-English guide

Sections 1 to 5 need no coding knowledge: how to start the game, how to play,
how it works behind the scenes, and what you can safely change yourself.
**Section 6 is for learning the code.** It starts from the basics and points at the real files.

---

## 1. Starting the game

**Try the link first:** open **http://localhost:5050** in your browser.
If the game appears, it's already running and you can skip the rest of this section.

**If the page says it can't connect,** the game is switched off. To switch it on:

1. Open the **Terminal** app on your Mac.
2. Copy and paste these three lines, pressing Enter after each one:

   ```
   cd ~/scattergories
   source .venv/bin/activate
   python app.py
   ```

3. Leave that Terminal window open. Closing it switches the game off.
4. Now open **http://localhost:5050**.

**To switch the game off:** click the Terminal window and press **Ctrl + C**.

> **Who can play?** Right now, only people using **your Mac**. "localhost" just means
> "this computer". To test it on your own, open the game in **two browser tabs**:
> each tab counts as a different player. For friends on their own computers or phones,
> the game needs to be put on a proper web server.

---

## 2. How to play

**1. Make or join a game**
One person types their name and clicks **Create a new game**. They get a 4-letter
room code. Everyone else types their name and that code, then clicks **Join**.

**2. The lobby (the waiting room)**
The person who created the game is the **host** 👑. They choose the settings:

- **🗳️ Player vote:** everyone plays, and everyone votes on each other's answers.
- **⚖️ Judge mode:** one person doesn't play and decides on every answer instead.
  The host picks who that is. The judge also becomes the host, so they run the game.
- **✨ Alliteration bonus** (optional): extra points for answers where several words start
  with the letter.
- **⭐ Clever bonus** (optional): a gold star button for really clever answers.
- **Timer** (how long each round lasts) and **number of rounds**.

Then the host presses **Start game**.

**3. Pick a list**
All 9 lists appear. Everyone taps the one they want. The list with the most votes wins.
If there's a tie, the game picks one of the tied lists at random. Lists you've already
played are marked **"played"**, but you can still pick them. If someone is slow, the host
can press **Stop waiting, lock it in**.

**4. The letter**
A big screen shows the letter and a line from the song. The host decides:

- **✓ Keep:** the round starts and the clock begins.
- **🔀 Switch letter:** a different letter appears. The host can switch as often as they like.

The game never picks the really hard letters **Q, U, V, X, Y or Z**.

**5. Answer**
Fill in an answer for each category, each starting with the letter. Press **I'm done!**
when you've finished. The round ends when everyone's done or the clock runs out.

**6. Check the answers**
The game goes through the categories one at a time. Answers are shown **without names**,
so nobody knows who wrote what.

- **In player vote,** tap **✓ Yes** or **✗ No** on each answer. You can't vote on your own.
  An answer is out if it gets more No votes than Yes votes. A tie means it stays.
- **In judge mode,** the judge taps Yes or No, and their decision is final.
- **If the clever bonus is on,** tap **⭐** on an answer you think is brilliant.

The host presses **Next category** to move on.

**7. Scores**
After each round you'll see every answer and the scoreboard. If the game got a score wrong,
the host can press **✏️ Edit scores** and use the − and + buttons. Changed scores are
marked with a small star (*). After the last round, the final scores are shown.

### How points work

| What happened | Points |
|---|---|
| A good answer | **1** |
| Someone else wrote exactly the same answer | **0** for both of you |
| Blank, or doesn't start with the letter | **0** |
| Voted out (or the judge said no) | **0** |
| ✨ Alliteration on: "Big Blue Bus" for B | **3** (1 for each word starting with B) |
| ⭐ Clever: the judge starred it, or at least half the other players did | **+1 extra** |

When checking for duplicates, the game ignores capitals, extra spaces, and "The", "A" or "An"
at the start. So "The Beatles" and "beatles" count as the same answer. "Apple" and "Apples"
are different.

---

## 3. How it works behind the scenes

Think of the game like a **board game with a referee**.

```
   Player's browser ─┐
   Player's browser ─┼───  the referee  ───  the rulebook
   Player's browser ─┘
```

- **The rulebook** knows all the rules: whose turn it is, which letters are allowed,
  how to count points. It also holds the real scores.
- **The referee** sits in the middle. When a player does something, like tapping a list,
  the referee checks it against the rulebook and then tells **everyone** what happened.
- **Each player's browser** is like a player's view of the table. It shows what the referee
  says, and passes on whatever the player taps.

Three simple ideas make it all work:

1. **The referee is the boss.** A browser can only *ask* ("I'd like to vote for this list").
   It can't change the scores itself, so nobody can cheat by fiddling with their browser.
2. **Every tap sends a little note.** Tapping a button sends a short message to the referee,
   like passing a note across the table.
3. **Everyone gets a fresh picture.** After anything changes, the referee sends each player
   an up-to-date picture of the game, and their screen redraws to match. That's why when one
   person votes, everyone's screen updates straight away.

**Each player gets their own picture.** While you're answering, your picture includes your
own answers but never anyone else's. When answers are checked, the pictures don't include
names, which keeps it anonymous.

**The clock is kept by the referee,** not by each browser. That way everyone's round ends
at exactly the same moment, even if one computer's clock is a bit off.

### Which file is which

You don't need to open these, but this is what each one does:

| File | Think of it as | What's in it |
|---|---|---|
| `data/lists.json` | **The question cards** | Your 9 song lists, their categories and quotes |
| `store.py` | **The filing cabinet** | The one place the server keeps its data: the lists, games in progress, and which tab belongs to which player |
| `game.py` | **The rulebook** | All the rules and scoring |
| `app.py` | **The referee** | Passes messages between the players and the rulebook |
| `templates/index.html` | **The empty game board** | The basic layout of the page |
| `static/game.js` | **Each player's hands and eyes** | Sends taps to the referee and draws the screen |
| `static/style.css` | **The paint** | Colours, sizes, light and dark mode |

---

## 4. Things you can change yourself

### Edit a list, a category or a quote

Everything about the lists is in **`data/lists.json`**. Open it in any text editor, such as
TextEdit or VS Code. Each list looks like this:

```
  {
    "name": "Here Comes the Sun",
    "artist": "The Beatles",
    "quote": "Little darling, it's been a long cold lonely winter",
    "categories": [
      "Something at the beach", "Something in the desert", "An ice cream flavour", "A dessert",
      ...
    ]
  },
```

**Rules for this file.** It's fussy, so one small slip breaks it:

- Every piece of text goes inside **straight double quotes**: `"like this"`.
- Put a **comma between** items, but **no comma after the last one** in a list.
- To add a whole new list, copy an existing one from `{` to `},` and change the words.
- Save the file, then **create a new game** to see your changes. A game that's already
  running keeps its old lists.

If something goes wrong after you edit it, **ask Claude to check `data/lists.json`**. It's almost
always a missing or extra comma.

### Other easy changes

Ask Claude for any of these. They only take a minute:

- Change the colours (currently blue)
- Add a longer timer option, like 5 minutes
- Change which letters can come up
- Rename the game

---

## 5. When something goes wrong

| What you see | What to do |
|---|---|
| The page says it **can't connect** | The game is switched off. Follow section 1. |
| Everyone was **suddenly kicked out** of the game | The game restarts itself whenever its code is changed, and that clears every game in progress. Refresh the page and create a new game. |
| A change **doesn't show up** | Refresh with **Cmd + Shift + R**. That forces the browser to load the newest version. |
| You click **Create a new game** and **nothing happens** | Usually a typo in `data/lists.json`. Ask Claude to check it. |
| The game is **stuck** waiting | Probably the host closed their tab. See the known problem below. |

**Known problem:** if the **host leaves partway through a game**, everyone gets stuck, because
only the host can move things on. Until that's fixed, make sure the host stays until the end.
This is worth fixing before the game goes online for other people.

---

## 6. Learning the code

This section uses real file and function names, but explains each one in plain words.
Open the files in VS Code as you read so you can see what's being described.

### 6.1 A few words you'll see everywhere

| Word | What it means |
|---|---|
| **Python** | The language of the "referee" and "rulebook" (`app.py`, `game.py`). It runs on your Mac. |
| **JavaScript** | The language of `game.js`. It runs **inside the browser**, in each player's tab. |
| **HTML** | Describes what's *on* the page: headings, buttons, boxes (`index.html`). |
| **CSS** | Describes how it *looks*: colours, sizes, spacing (`style.css`). |
| **JSON** | A simple way of writing data that both Python and JavaScript understand (`data/lists.json`). |
| **Server** | The Python program running in your Terminal. Here, "server" just means *the referee*. |
| **Function** | A named set of instructions, like a recipe. `def` in Python, `function` in JavaScript. |
| **Variable** | A labelled box that holds a value, e.g. `letter = "B"`. |
| **Event** | A named message sent between the browser and the server, e.g. `"vote_list"`. |
| **Snapshot** (`state`) | The fresh picture of the game the server sends each player after every change. |

### 6.2 Read the files in this order

1. **`data/lists.json`**: just data, the easiest to read.
2. **`game.py`**: the rules. It has no web code, just plain Python. The comment at the top
   lists the **phases** (stages) of the game:
   `lobby → list_vote → playing → review → round_results → (next round) → final`.
   Every screen in the game matches one of these phases.
3. **`app.py`**: the referee. Each `@socketio.on("...")` line means "when this event arrives,
   run the function underneath".
4. **`static/game.js`**: the browser side. `render()` looks at the phase and draws the
   right screen.

### 6.3 Follow one tap all the way through

This is the most useful thing to understand, because **every button works the same way**.

**You tap a list name in the list vote:**

1. **`game.js`:** the button was drawn by `renderListVote()`. Tapping it runs `voteList(3)`,
   which sends the event `"vote_list"` to the server, saying "I want list 3".
2. **`app.py`:** `on_vote_list()` receives it. It works out who you are, then asks the rulebook
   to record your vote with `game.vote_for_list(...)`.
3. **`game.py`:** if everyone has now voted (`everyone_voted_for_list()`), then
   `finish_list_vote()` counts the votes, picks the winning list and a random letter.
4. **`app.py`:** `send_state(game)` sends every player their own fresh snapshot.
5. **`game.js`:** `socket.on("state", ...)` receives it in **every tab** and calls `render()`.
   Everyone now sees "Your letter is…".
6. When the host taps **✓ Keep**, the same loop runs again with the `"keep_letter"` event,
   and that's when the clock starts (`keep_letter()` in `game.py`, `start_timer()` in `app.py`).

The pattern is always: **tap → event → referee → rulebook → snapshot → redraw.**

### 6.4 Clever bits worth noticing

- **Everyone gets a different snapshot.** `state_for(player_id)` in `game.py` builds the
  picture for *one* player. During a round it includes your answers but nobody else's.
  This matters because anything sent to a browser can be seen by that player
  (right-click → Inspect), so secrets have to stay on the server.
- **Anonymous answers.** When checking answers, the browser never gets names, only a
  "slot number" for each answer. When you vote "Yes to slot 2", `player_in_slot()` on the
  server works out whose answer that was.
- **Your typing doesn't get wiped.** `game.js` only builds the answer boxes once per round
  (look for `answersBuiltFor`). If it rebuilt them on every snapshot, whatever you were typing
  would vanish every time someone else pressed "I'm done!".
- **`esc()` keeps players safe.** It makes text safe before putting it on the page. Without it,
  a player could type a sneaky name that runs code on everyone's screen.
- **Undoable score edits.** Each player keeps two separate tallies: the points the game worked
  out (`round_points`) and the host's changes (`adjustments`). `points_for()` adds them
  together. Because the original is never overwritten, undoing an edit brings it back.

### 6.5 Seeing what's going on (debugging)

- **Python errors** appear in the Terminal window where the game is running.
- **JavaScript errors** appear in the browser's console. In Chrome press **Cmd + Option + J**.
- To peek inside, add `print(something)` in Python (it shows in the Terminal) or
  `console.log(something)` in JavaScript (it shows in the console).
  A good first try: add `console.log(state)` inside `socket.on("state", ...)` in `game.js`
  to see every snapshot as it arrives.
- Saving a `.py` file restarts the server by itself, and that **wipes all games**, because they're
  only kept in memory. Refresh your tabs afterwards.

### 6.6 Practice exercises (easiest first)

1. **Make a new list** in `data/lists.json` (see section 4).
2. **Change the colours.** In `style.css`, change the `--accent` line. There are two: one under
   `:root` for light mode and one under `:root[data-theme="dark"]` for dark mode.
3. **Add a 5-minute timer option.** In `game.js`, find `[60, 90, 120, 180, 240]` and add `300`.
4. **Hide lists you've already played** instead of labelling them "played".
   Hint: `start_list_vote()` in `game.py`, and `used_lists`.
5. **Make every ⭐ worth +1** instead of needing half the players. Hint: one line in `is_clever()`.
6. **Let the host type the letter they want** instead of switching to a random one.
   Hint: start from `shuffle_letter()` in `game.py`.
7. **Fix the "host leaves" problem:** when the host leaves, make the server pick a new host.
   Hint: look at how `remove_player()` in `game.py` already does this in the lobby.

Try each one, then ask Claude to check your work or give you a hint.
