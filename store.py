"""
store.py - the ONE place the server keeps its data.

Everything the server knows lives in a Store:
  lists        the category lists, read from data/lists.json
  games        every game in progress, by room code
  connections  which browser tab (socket id) belongs to which player

For now games and connections are kept in memory, so a restart clears them.
Files on disk live in the data/ folder. Nothing else in the server holds
data of its own, so changing how or where data is stored only touches this file.
"""
import json
import random
import string
from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"


class Store:
    def __init__(self, data_dir=DATA_DIR):
        self.lists_path = Path(data_dir) / "lists.json"
        self._games = {}         # room code -> Game
        self._connections = {}   # socket id -> (room code, player id)
        self._current_sid = {}   # (room code, player id) -> the socket id that receives their updates

    # ------------------------------------------------------------------ #
    # Lists
    # ------------------------------------------------------------------ #
    def load_lists(self):
        """Read the category lists. Re-read for every new game, so edits to
        data/lists.json apply to the next game without a restart."""
        with open(self.lists_path, encoding="utf-8") as f:
            return json.load(f)

    # ------------------------------------------------------------------ #
    # Games
    # ------------------------------------------------------------------ #
    def new_room_code(self):
        while True:
            code = "".join(random.choices(string.ascii_uppercase, k=4))
            if code not in self._games:
                return code

    def add_game(self, game):
        self._games[game.code] = game

    def get_game(self, code):
        return self._games.get(code)

    # ------------------------------------------------------------------ #
    # Connections
    # ------------------------------------------------------------------ #
    def connect(self, sid, code, player_id):
        """This tab now belongs to this player, and is the one that gets their updates."""
        self._connections[sid] = (code, player_id)
        self._current_sid[(code, player_id)] = sid

    def lookup(self, sid):
        """Which (room code, player id) does this tab belong to? (None, None) if none."""
        return self._connections.get(sid, (None, None))

    def sid_for(self, code, player_id):
        """The tab that should receive this player's updates, or None."""
        return self._current_sid.get((code, player_id))

    def disconnect(self, sid):
        """A tab closed. Returns (room code, player id, was_current): was_current is
        False if the player had already moved to a newer tab, so they're still here."""
        code, player_id = self._connections.pop(sid, (None, None))
        was_current = self._current_sid.get((code, player_id)) == sid
        if was_current:
            del self._current_sid[(code, player_id)]
        return code, player_id, was_current

    def leave(self, sid):
        """The player clicked Leave: forget this tab, and stop sending them updates."""
        code, player_id = self._connections.pop(sid, (None, None))
        self._current_sid.pop((code, player_id), None)
        return code, player_id
