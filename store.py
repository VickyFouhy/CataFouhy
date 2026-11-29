"""
store.py - the ONE place the server keeps its data. In memory for now.

  lists        the category lists, read from data/lists.json (each new room gets a copy)
  rooms        room code -> Room
  tokens       secret token -> (room code, member id)
  connections  live connection id (one per open tab) -> secret token

A token is handed to a person when they create or join a room. Their browser
keeps it and sends it back to prove who they are when they return. Tokens are
never stored on the Room itself, so room data can be shown to anyone safely.
"""
import json
import random
import secrets
import string
from pathlib import Path

from rooms import Room, RoomError

EMPTY_ROOM_TTL = 30   # seconds a room may sit with nobody present before it's deleted
LISTS_PATH = Path(__file__).parent / "data" / "lists.json"


class Store:
    def __init__(self, rng=None, lists_path=LISTS_PATH):
        self.rng = rng or random.Random()
        self.lists_path = lists_path
        self.rooms = {}
        self.tokens = {}
        self.connections = {}

    def load_lists(self):
        """Re-read for every new room, so edits to data/lists.json apply to new rooms."""
        with open(self.lists_path, encoding="utf-8") as f:
            return json.load(f)

    def create_room(self, name, viewer=False):
        """Make a new room; the creator becomes its host. Returns (room, member, token)."""
        room = Room(code=self._new_code(), lists=self.load_lists())
        member = room.add_member(name, viewer)
        self.rooms[room.code] = room
        return room, member, self._issue_token(room, member)

    def join_room(self, code, name, viewer=False):
        """Join an existing room by code. Returns (room, member, token)."""
        room = self.get_room(code)
        member = room.add_member(name, viewer)
        return room, member, self._issue_token(room, member)

    def rejoin(self, token):
        """Someone comes back with their token. Returns (room, member)."""
        room, member_id = self._resolve(token)
        return room, room.rejoin(member_id)

    def lookup(self, token):
        """Who does this token belong to? Returns (room, member), changes nothing."""
        room, member_id = self._resolve(token)
        return room, room.members[member_id]

    def drop(self, token, now):
        """Accidental: their connection dropped. They stay in the room as away,
        and the token still works so they can come back. Returns (room, member)."""
        room, member_id = self._resolve(token)
        return room, room.drop(member_id, now, self.rng)

    def exit(self, token, now):
        """Permanent: they pressed Exit. Removed from the room, and the token
        stops working. Returns (room, member, conn_ids): conn_ids are ALL the
        open tabs that were using this token, so the server can tell each one."""
        room, member_id = self._resolve(token)
        member = room.exit(member_id, now, self.rng)
        del self.tokens[token]
        conn_ids = [c for c, t in self.connections.items() if t == token]
        for c in conn_ids:
            del self.connections[c]
        return room, member, conn_ids

    def get_room(self, code):
        room = self.rooms.get((code or "").strip().upper())
        if room is None:
            raise RoomError("ROOM_NOT_FOUND")
        return room

    def cleanup(self, now):
        """Delete rooms that have had nobody present for EMPTY_ROOM_TTL seconds,
        along with their tokens. Returns the deleted room codes."""
        expired = [code for code, room in self.rooms.items()
                   if room.empty_since is not None and now - room.empty_since >= EMPTY_ROOM_TTL]
        for code in expired:
            del self.rooms[code]
        self.tokens = {t: v for t, v in self.tokens.items() if v[0] not in expired}
        return expired

    # ------------------------------------------------------------------ #
    # Connections (open browser tabs)
    # ------------------------------------------------------------------ #
    def connect(self, conn_id, token):
        """This open tab belongs to the person with this token."""
        self.connections[conn_id] = token

    def token_for(self, conn_id):
        return self.connections.get(conn_id)

    def connections_in(self, room):
        """[(connection id, member id)] for every open tab in this room."""
        result = []
        for conn_id, token in self.connections.items():
            code, member_id = self.tokens.get(token, (None, None))
            if code == room.code:
                result.append((conn_id, member_id))
        return result

    def disconnect(self, conn_id):
        """A tab closed. Returns its token if that person has no other tab open
        (so they've really gone), otherwise None."""
        token = self.connections.pop(conn_id, None)
        if token is None or token in self.connections.values():
            return None
        return token

    # ------------------------------------------------------------------ #
    def _resolve(self, token):
        entry = self.tokens.get(token)
        if entry is None:
            raise RoomError("UNKNOWN_TOKEN")
        code, member_id = entry
        return self.get_room(code), member_id

    def _issue_token(self, room, member):
        token = secrets.token_urlsafe(16)
        self.tokens[token] = (room.code, member.id)
        return token

    def _new_code(self):
        while True:
            code = "".join(self.rng.choice(string.ascii_uppercase) for _ in range(4))
            if code not in self.rooms:
                return code
