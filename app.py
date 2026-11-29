"""
app.py - the WEB SERVER.

Two jobs:
  1. Flask hands the web page (index.html + game.js + style.css) to each browser.
  2. Flask-SocketIO keeps a live two-way connection open to every browser.

Browsers send us EVENTS like "vote_list" or "save_answers". For each event we:
    work out who sent it  ->  ask game.py to apply the rules  ->  send_state()
send_state() pushes a fresh snapshot to every player, and their browser redraws.

The browser never decides anything important. The server is the boss.
That's what stops someone cheating by editing the JavaScript in their browser.
"""
import re

from flask import Flask, render_template, request
from flask_socketio import SocketIO, emit

from game import Game
from store import Store

app = Flask(__name__)
socketio = SocketIO(app)

store = Store()    # ALL the server's data: lists, games, connections (see store.py)


# ---------------------------------------------------------------------- #
# Helpers
# ---------------------------------------------------------------------- #
def clean_name(value):
    return str(value or "").strip()[:20]


def valid_id(value):
    """Player ids are made by the browser, so check them before trusting them."""
    return isinstance(value, str) and re.fullmatch(r"[a-z0-9]{6,40}", value) is not None


def to_int(value, default):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def error(message):
    """Send a pop-up message to just the person who sent this event."""
    emit("error_msg", message)


def who():
    """Which game and player sent the event we're handling right now?
    request.sid identifies the browser tab's connection."""
    code, player_id = store.lookup(request.sid)
    game = store.get_game(code)
    if game and player_id in game.players:
        return game, player_id
    return None, None


def send_state(game):
    """Send every connected player their own personalised snapshot."""
    for p in game.players.values():
        sid = store.sid_for(game.code, p.id)
        if sid:
            socketio.emit("state", game.state_for(p.id), to=sid)


def attach(game, player_id, name):
    """Link this browser tab to a player in a game."""
    player = game.add_player(player_id, name)
    player.connected = True
    store.connect(request.sid, game.code, player_id)
    send_state(game)


def start_timer(game):
    socketio.start_background_task(round_timer, game, game.round_token)


def round_timer(game, token):
    """Runs alongside everything else. Sleeps for the round length, then
    ends the round, unless that round already ended early."""
    socketio.sleep(game.timer_seconds)
    if game.phase == "playing" and game.round_token == token and game.letter_confirmed:
        game.end_round()
        send_state(game)


# ---------------------------------------------------------------------- #
# The web page
# ---------------------------------------------------------------------- #
@app.route("/")
def index():
    return render_template("index.html")


# ---------------------------------------------------------------------- #
# Joining & leaving
# ---------------------------------------------------------------------- #
@socketio.on("create_game")
def on_create_game(data):
    name, player_id = clean_name(data.get("name")), data.get("player_id")
    if not name:
        return error("Type your name first!")
    if not valid_id(player_id):
        return error("Something went wrong. Refresh the page.")
    lists = store.load_lists()
    if not lists:
        return error("data/lists.json has no lists in it yet!")
    game = Game(store.new_room_code(), player_id, lists)
    store.add_game(game)
    attach(game, player_id, name)


@socketio.on("join_game")
def on_join_game(data):
    name, player_id = clean_name(data.get("name")), data.get("player_id")
    game = store.get_game(str(data.get("code", "")).strip().upper())
    if not game:
        return error("No game with that code. Check for typos?")
    if not name:
        return error("Type your name first!")
    if not valid_id(player_id):
        return error("Something went wrong. Refresh the page.")
    attach(game, player_id, name)


@socketio.on("rejoin")
def on_rejoin(data):
    """The browser refreshed: put it back in the game it was in."""
    game = store.get_game(str(data.get("code", "")))
    player_id = data.get("player_id")
    if game and player_id in game.players:
        attach(game, player_id, game.players[player_id].name)
    else:
        emit("state", None)   # game's gone (maybe the server restarted)


@socketio.on("leave_game")
def on_leave_game():
    game, player_id = who()
    store.leave(request.sid)
    if game:
        game.remove_player(player_id)
        send_state(game)


@socketio.on("disconnect")
def on_disconnect(reason=None):
    code, player_id, was_current = store.disconnect(request.sid)
    game = store.get_game(code)
    # Only mark them away if this was their current tab (not an old one they'd moved on from).
    if game and player_id in game.players and was_current:
        game.players[player_id].connected = False
        send_state(game)


# ---------------------------------------------------------------------- #
# Lobby (host only)
# ---------------------------------------------------------------------- #
@socketio.on("update_settings")
def on_update_settings(data):
    game, player_id = who()
    if not game or not game.is_host(player_id) or game.phase != "lobby":
        return
    game.update_settings(data.get("mode"),
                         to_int(data.get("timer_seconds"), game.timer_seconds),
                         to_int(data.get("total_rounds"), game.total_rounds),
                         data.get("alliteration") is True,     # "is True" = only a real tick counts
                         data.get("clever_bonus") is True)
    send_state(game)


@socketio.on("set_judge")
def on_set_judge(data):
    """Host picked someone else to judge. data looks like {"player_id": "..."}.
    The judge is always the host, so this hands the host role over too."""
    game, player_id = who()
    if not game or not game.is_host(player_id) or game.phase != "lobby" or game.mode != "judge":
        return
    game.set_judge(data.get("player_id"))
    send_state(game)


@socketio.on("start_game")
def on_start_game():
    game, player_id = who()
    if not game or not game.is_host(player_id) or game.phase != "lobby":
        return
    if len(game.connected_players()) < 2:
        return error("You need at least 2 players. (Tip: open a second browser tab to test!)")
    game.start_game()
    send_state(game)


# ---------------------------------------------------------------------- #
# Voting on a list
# ---------------------------------------------------------------------- #
@socketio.on("vote_list")
def on_vote_list(data):
    game, player_id = who()
    if not game:
        return
    game.vote_for_list(player_id, to_int(data.get("index"), -1))
    if game.phase == "list_vote" and game.everyone_voted_for_list():
        game.finish_list_vote()          # the timer starts later, when the host keeps the letter
    send_state(game)


@socketio.on("lock_in_list")
def on_lock_in_list():
    """Host can stop waiting for slow voters."""
    game, player_id = who()
    if game and game.is_host(player_id) and game.phase == "list_vote":
        game.finish_list_vote()          # the timer starts later, when the host keeps the letter
        send_state(game)


# ---------------------------------------------------------------------- #
# Playing
# ---------------------------------------------------------------------- #
@socketio.on("new_letter")
def on_new_letter():
    """Host pressed 🔀 Switch letter on the "Your letter is" screen."""
    game, player_id = who()
    if game and game.is_host(player_id) and game.phase == "playing":
        game.shuffle_letter()
        send_state(game)


@socketio.on("keep_letter")
def on_keep_letter():
    """Host pressed ✓ Keep it: the round (and its timer) starts now."""
    game, player_id = who()
    if game and game.is_host(player_id) and game.phase == "playing" and not game.letter_confirmed:
        game.keep_letter()
        start_timer(game)
        send_state(game)


@socketio.on("save_answers")
def on_save_answers(data):
    game, player_id = who()
    if game and isinstance(data.get("answers"), list):
        game.save_answers(player_id, data["answers"])
        # No send_state here: nobody else needs to know what you're typing.


@socketio.on("done")
def on_done():
    game, player_id = who()
    if not game:
        return
    game.mark_done(player_id)
    if game.phase == "playing" and game.everyone_done():
        game.end_round()
    send_state(game)


# ---------------------------------------------------------------------- #
# Reviewing
# ---------------------------------------------------------------------- #
@socketio.on("vote_answer")
def on_vote_answer(data):
    """Someone clicked Yes or No on an answer.
    data looks like {"cat": 2, "slot": 0, "vote": true}."""
    game, player_id = who()
    vote = data.get("vote")
    if not game or not isinstance(vote, bool):
        return
    cat, slot = to_int(data.get("cat"), -1), to_int(data.get("slot"), -1)
    if game.mode == "judge":
        game.judge_decide(player_id, cat, slot, vote)
    else:
        game.cast_vote(player_id, cat, slot, vote)
    send_state(game)


@socketio.on("clever_vote")
def on_clever_vote(data):
    """Someone tapped ⭐ Clever. data looks like {"cat": 2, "slot": 0}."""
    game, player_id = who()
    if game:
        game.clever_toggle(player_id, to_int(data.get("cat"), -1), to_int(data.get("slot"), -1))
        send_state(game)


@socketio.on("adjust_points")
def on_adjust_points(data):
    """Host fixing a score. data looks like {"player_id": "...", "round": 2, "change": -1}."""
    game, player_id = who()
    if game:
        game.adjust_points(player_id, data.get("player_id"),
                           to_int(data.get("round"), 0), to_int(data.get("change"), 0))
        send_state(game)


@socketio.on("next_category")
def on_next_category():
    game, player_id = who()
    if game and game.is_host(player_id) and game.phase == "review":
        game.next_category()
        send_state(game)


@socketio.on("next_round")
def on_next_round():
    game, player_id = who()
    if game and game.is_host(player_id) and game.phase == "round_results":
        game.next_round()
        send_state(game)


@socketio.on("play_again")
def on_play_again():
    game, player_id = who()
    if game and game.is_host(player_id) and game.phase == "final":
        game.phase = "lobby"
        send_state(game)


if __name__ == "__main__":
    print("\n  Fattegories is running!  Open  http://localhost:5050  in your browser.\n")
    # debug=True: the server restarts by itself whenever you save a .py file.
    socketio.run(app, host="127.0.0.1", port=5050, debug=True, allow_unsafe_werkzeug=True)
