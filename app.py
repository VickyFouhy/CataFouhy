"""
app.py - routing only. Receives events from browsers, calls the store/room,
and sends each person in the room their own view of it.

Run:  python app.py   then open http://localhost:5050
      (LAN testing: HOST=0.0.0.0 python app.py, then http://<this Mac's IP>:5050)
"""
import os
import threading
import time

from flask import Flask, render_template, request
from flask_socketio import SocketIO

from game import GameError
from rooms import RoomError
from store import Store

app = Flask(__name__)
socketio = SocketIO(app, async_mode="threading")
store = Store()
lock = threading.Lock()   # one event at a time touches the store


@app.route("/")
@app.route("/room/<code>")
def index(code=None):
    return render_template("index.html")


def broadcast(room, watchers_only=False):
    """Everyone in the room gets their own view (their answers stay private).
    watchers_only: just the people not playing this round (for live answers)."""
    now = time.time()
    playing = room.round.answers if room.round else {}
    for sid, member_id in store.connections_in(room):
        if watchers_only and member_id in playing:
            continue
        socketio.emit("room", room.view(member_id, now), to=sid)


def guarded(fn):
    """Run fn under the lock; turn rule violations into {"error": CODE} for the browser."""
    def wrapper(data=None):
        with lock:
            try:
                return fn(data if isinstance(data, dict) else {})
            except (RoomError, GameError) as e:
                return {"error": e.code}
    wrapper.__name__ = fn.__name__
    return wrapper


def room_action(fn):
    """For events from someone already in a room: fn(room, my_member_id, data),
    then everyone gets the updated view."""
    @guarded
    def wrapper(data):
        token = store.token_for(request.sid)
        if token is None:
            raise RoomError("NOT_IN_A_ROOM")
        room, member = store.lookup(token)
        fn(room, member.id, data)
        broadcast(room)
        return {"ok": True}
    wrapper.__name__ = fn.__name__
    return wrapper


def welcome(room, member, token):
    store.connect(request.sid, token)
    broadcast(room)
    return {"code": room.code, "member_id": member.id, "token": token}


def as_int(value):
    return value if isinstance(value, int) and not isinstance(value, bool) else None


# ---------------------------------------------------------------------- #
# Joining and leaving
# ---------------------------------------------------------------------- #
@socketio.on("create")
@guarded
def on_create(data):
    room, member, token = store.create_room(data.get("name"), data.get("viewer") is True)
    return welcome(room, member, token)


@socketio.on("join")
@guarded
def on_join(data):
    room, member, token = store.join_room(data.get("code"), data.get("name"), data.get("viewer") is True)
    return welcome(room, member, token)


@socketio.on("hello")
@guarded
def on_hello(data):
    """A browser that already has a token (refresh, reconnect, came back later)."""
    token = data.get("token")
    room, member = store.rejoin(token)
    return welcome(room, member, token)


@socketio.on("exit")
@guarded
def on_exit(data):
    """PERMANENT: the Exit button. Removed from the room; the token stops working."""
    token = store.token_for(request.sid)
    if token is None:
        raise RoomError("NOT_IN_A_ROOM")
    room, _, conn_ids = store.exit(token, time.time())
    for sid in conn_ids:                  # every tab this person had open goes back to the start
        socketio.emit("exited", to=sid)
    broadcast(room)
    return {"ok": True}


@socketio.on("disconnect")
def on_disconnect(reason=None):
    """ACCIDENTAL: a dropped connection (closed tab, lost Wi-Fi, refresh).
    They're shown as away and can come back, unless they still have another tab open."""
    with lock:
        token = store.disconnect(request.sid)
        if token:
            try:
                room, _ = store.drop(token, time.time())
                broadcast(room)
            except RoomError:
                pass   # token or room already gone


# ---------------------------------------------------------------------- #
# Lobby
# ---------------------------------------------------------------------- #
@socketio.on("transfer_host")
@room_action
def on_transfer_host(room, me, data):
    room.transfer_host(me, str(data.get("to")))


@socketio.on("set_role")
@room_action
def on_set_role(room, me, data):
    if data.get("role") not in ("PLAYER", "VIEWER"):
        raise RoomError("BAD_ROLE")
    room.set_role(me, data["role"])


@socketio.on("set_round_seconds")
@room_action
def on_set_round_seconds(room, me, data):
    room.set_round_seconds(me, as_int(data.get("seconds")))


@socketio.on("vote_list")
@room_action
def on_vote_list(room, me, data):
    room.vote_list(me, as_int(data.get("index")))


@socketio.on("reset_scores")
@room_action
def on_reset_scores(room, me, data):
    room.reset_scores(me)


@socketio.on("set_bonuses")
@room_action
def on_set_bonuses(room, me, data):
    room.set_bonuses(me, data.get("alliteration") is True, data.get("clever") is True)


@socketio.on("adjust_score")
@room_action
def on_adjust_score(room, me, data):
    room.adjust_score(me, str(data.get("member")), as_int(data.get("change")))


@socketio.on("start_round")
@room_action
def on_start_round(room, me, data):
    if data.get("mode") not in ("DEMOCRACY", "JUDGE"):
        raise RoomError("BAD_MODE")
    room.start_round(me, data["mode"], data.get("judge"), time.time(), store.rng)


# ---------------------------------------------------------------------- #
# Playing and reviewing
# ---------------------------------------------------------------------- #
@socketio.on("save_answers")
@guarded
def on_save_answers(data):
    """Typing: saved, and only the watchers (viewers, judge) get the live update."""
    token = store.token_for(request.sid)
    if token is None:
        raise RoomError("NOT_IN_A_ROOM")
    room, member = store.lookup(token)
    answers = data.get("answers")
    if not isinstance(answers, list):
        raise RoomError("BAD_ANSWERS")
    room.save_answers(member.id, answers, time.time())
    broadcast(room, watchers_only=True)
    return {"ok": True}


@socketio.on("vote_answer")
@room_action
def on_vote_answer(room, me, data):
    if not isinstance(data.get("yes"), bool):
        raise RoomError("BAD_VOTE")
    room.vote_answer(me, as_int(data.get("slot")), data["yes"])


@socketio.on("judge_answer")
@room_action
def on_judge_answer(room, me, data):
    if not isinstance(data.get("yes"), bool):
        raise RoomError("BAD_VOTE")
    room.judge_answer(me, as_int(data.get("slot")), data["yes"])


@socketio.on("star_answer")
@room_action
def on_star_answer(room, me, data):
    room.star_answer(me, as_int(data.get("slot")))


@socketio.on("next")
@room_action
def on_next(room, me, data):
    room.next(me)


@socketio.on("end_round")
@room_action
def on_end_round(room, me, data):
    room.end_round(me)


# ---------------------------------------------------------------------- #
# Clock: end rounds when time runs out, delete empty rooms
# ---------------------------------------------------------------------- #
def clock_loop():
    while True:
        socketio.sleep(1)
        with lock:
            now = time.time()
            for room in list(store.rooms.values()):
                if room.tick(now):
                    broadcast(room)
            store.cleanup(now)


if __name__ == "__main__":
    socketio.start_background_task(clock_loop)
    # Use HOST=0.0.0.0 for LAN testing; production sits behind Caddy on localhost.
    # Debug is off because Flask's debugger shouldn't be reachable from the network.
    socketio.run(app, host=os.environ.get("HOST", "127.0.0.1"),
                 port=int(os.environ.get("PORT", "5050")),
                 debug=False, allow_unsafe_werkzeug=True)
