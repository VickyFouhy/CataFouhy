"""
rooms.py - the rules for ONE room. No web code, no clock, no global state.

A room is in the LOBBY, or IN_GAME while a round is being played. Between rounds
it's back in the LOBBY. People in it are Members:
  - the creator starts as host, and the host can hand the role to anyone
  - joining defaults to PLAYER (VIEWER if chosen); joining during a round is always VIEWER
  - roles stay as they are; people switch player/viewer themselves in the lobby
  - DROP (accidental: closed tab, lost connection, refresh) keeps you as away;
    the same person can come back
  - EXIT (the Exit button) removes you for good; joining again is a new member
  - if the host drops or exits, a random present member becomes host
  - when nobody is present, the room records when it went empty (see store.py cleanup)
  - scores carry over from round to round until the host resets them

The round itself (answers, votes, scoring) lives in game.py.
Time and randomness are passed in, so tests can control them.
"""
from dataclasses import dataclass, field
from enum import Enum

from game import LETTERS, Mode, Phase, Round

ROUND_LENGTHS = (60, 90, 120, 180, 240)   # seconds the host can choose from
MIN_PLAYERS = 2


class RoomState(str, Enum):
    LOBBY = "LOBBY"
    IN_GAME = "IN_GAME"


class Role(str, Enum):
    PLAYER = "PLAYER"
    VIEWER = "VIEWER"


class RoomError(Exception):
    """A request that the rules don't allow. `code` is a short machine-readable reason."""
    def __init__(self, code):
        super().__init__(code)
        self.code = code


@dataclass
class Member:
    id: str
    name: str
    role: Role
    present: bool = True
    score: float = 0.0


@dataclass
class Room:
    code: str
    lists: list = field(default_factory=list)     # this room's copy of data/lists.json
    host: str = ""                                # member id
    state: RoomState = RoomState.LOBBY
    members: dict = field(default_factory=dict)   # member id -> Member, in join order
    empty_since: float = None                     # set when the last person leaves
    round_seconds: int = 120                      # chosen by the host
    alliteration: bool = False                    # bonuses, turned on by the host
    clever: bool = False
    list_votes: dict = field(default_factory=dict)   # member id -> list index (lobby only)
    round: Round = None                           # the round being played, if any
    round_no: int = 0                             # goes up every round
    last_round: dict = field(default_factory=dict)   # member id -> points gained last round
    _next_id: int = 1

    # ------------------------------------------------------------------ #
    # Joining and leaving
    # ------------------------------------------------------------------ #
    def add_member(self, name, viewer=False):
        """Someone new joins: a player unless they chose viewer, and always a viewer
        during a round. The first person in (the creator) becomes host."""
        name = (name or "").strip()
        if not name:
            raise RoomError("NAME_REQUIRED")
        role = Role.VIEWER if viewer or self.state == RoomState.IN_GAME else Role.PLAYER
        member = Member(id=str(self._next_id), name=name, role=role)
        self._next_id += 1
        self.members[member.id] = member
        self._arrived(member)
        return member

    def rejoin(self, member_id):
        """A known member comes back. Same id, name and role as before."""
        member = self._get(member_id)
        member.present = True
        self._arrived(member)
        return member

    def drop(self, member_id, now, rng):
        """ACCIDENTAL: their connection dropped (closed tab, lost Wi-Fi, refresh).
        They're kept as away so the same person can come back with rejoin()."""
        member = self._get(member_id)
        if member.present:
            member.present = False
            self._gone(member_id, now, rng)
        return member

    def exit(self, member_id, now, rng):
        """PERMANENT: they pressed Exit. They're removed from the room entirely;
        joining again makes a brand-new member."""
        member = self._get(member_id)
        del self.members[member_id]
        self.list_votes.pop(member_id, None)
        self.last_round.pop(member_id, None)
        if self.round:
            self.round.remove_player(member_id)
        if member.present:
            self._gone(member_id, now, rng)
        return member

    # ------------------------------------------------------------------ #
    # Lobby
    # ------------------------------------------------------------------ #
    def transfer_host(self, by_id, to_id):
        """The host hands the role to another present member (player or viewer)."""
        self._require_host(by_id)
        target = self._get(to_id)
        if not target.present:
            raise RoomError("MEMBER_NOT_PRESENT")
        self.host = to_id

    def set_role(self, member_id, role):
        """A member switches themselves between player and viewer (lobby only)."""
        self._require_lobby()
        member = self._get(member_id)
        member.role = Role(role)
        if member.role == Role.VIEWER:
            self.list_votes.pop(member_id, None)

    def set_round_seconds(self, by_id, seconds):
        self._require_host(by_id)
        self._require_lobby()
        if seconds not in ROUND_LENGTHS:
            raise RoomError("BAD_ROUND_LENGTH")
        self.round_seconds = seconds

    def set_bonuses(self, by_id, alliteration, clever):
        self._require_host(by_id)
        self._require_lobby()
        self.alliteration = bool(alliteration)
        self.clever = bool(clever)

    def adjust_score(self, by_id, member_id, change):
        """The host corrects someone's total score by one point (lobby only)."""
        self._require_host(by_id)
        self._require_lobby()
        if change not in (1, -1):
            raise RoomError("BAD_CHANGE")
        self._get(member_id).score += change

    def vote_list(self, member_id, index):
        """A player votes for which list to play next (lobby only)."""
        self._require_lobby()
        if self._get(member_id).role != Role.PLAYER:
            raise RoomError("PLAYERS_ONLY")
        if not isinstance(index, int) or not 0 <= index < len(self.lists):
            raise RoomError("BAD_LIST")
        self.list_votes[member_id] = index

    def reset_scores(self, by_id):
        self._require_host(by_id)
        self._require_lobby()
        for m in self.members.values():
            m.score = 0.0
        self.last_round = {}

    # ------------------------------------------------------------------ #
    # Rounds
    # ------------------------------------------------------------------ #
    def start_round(self, by_id, mode, judge_id, now, rng):
        """The host starts a round: the list with the most votes (random tie-break,
        random if nobody voted), a random letter, and the clock starts now."""
        self._require_host(by_id)
        self._require_lobby()
        players = [m.id for m in self.present_members() if m.role == Role.PLAYER]
        if len(players) < MIN_PLAYERS:
            raise RoomError("NOT_ENOUGH_PLAYERS")
        mode = Mode(mode)
        judge = None
        if mode == Mode.JUDGE:
            judge_member = self.members.get(judge_id)
            if judge_member is None or judge_member.role != Role.VIEWER or not judge_member.present:
                raise RoomError("JUDGE_MUST_BE_A_PRESENT_VIEWER")
            judge = judge_id
        chosen = self.lists[self._winning_list(rng)]
        self.round = Round(chosen["name"], chosen["categories"], rng.choice(LETTERS),
                           mode, judge, players, now + self.round_seconds, rng,
                           alliteration=self.alliteration, clever=self.clever,
                           quote=chosen.get("quote", ""), artist=chosen.get("artist", ""))
        self.list_votes = {}
        self.last_round = {}
        self.round_no += 1
        self.state = RoomState.IN_GAME

    def save_answers(self, member_id, answers, now):
        self._require_round().save_answers(member_id, answers, now)

    def vote_answer(self, member_id, slot, yes):
        self._require_round().vote(member_id, slot, yes, self._present_ids())

    def judge_answer(self, member_id, slot, yes):
        rnd = self._require_round()
        if member_id != self._acting_judge():
            raise RoomError("NOT_THE_JUDGE")
        rnd.decide(rnd.judge, slot, yes)

    def star_answer(self, member_id, slot):
        """Clever bonus star. In judge mode the acting judge stars on the judge's behalf."""
        rnd = self._require_round()
        if rnd.mode == Mode.JUDGE:
            if member_id != self._acting_judge():
                raise RoomError("NOT_THE_JUDGE")
            member_id = rnd.judge
        rnd.star(member_id, slot, self._present_ids())

    def next(self, by_id):
        """Host (or the judge, in judge mode) moves to the next category.
        After the last one, points are added to scores and the room returns to the lobby."""
        rnd = self._require_round()
        if by_id != self.host and by_id != self._acting_judge():
            raise RoomError("NOT_ALLOWED")
        if rnd.next(self._present_ids()):
            self._finish_round()

    def end_round(self, by_id):
        """The host stops the round at any point and everyone goes back to the lobby.
        Points from categories already finished in review are kept; the rest don't count."""
        self._require_host(by_id)
        self._require_round()
        self._finish_round()

    def _finish_round(self):
        """Add the round's points to scores, and remember them so the lobby can show
        what each player gained (until the next round starts or scores are reset)."""
        self.last_round = {}
        for pid, pts in self.round.points.items():
            if pid in self.members:
                self.members[pid].score += pts
                self.last_round[pid] = pts
        self.round = None
        self.state = RoomState.LOBBY

    def tick(self, now):
        """Called regularly by the server. Returns True if something changed (time ran out)."""
        return bool(self.round) and self.round.expire(now)

    # ------------------------------------------------------------------ #
    # What one member may see (never includes tokens or other people's
    # answers during play; review answers are anonymous)
    # ------------------------------------------------------------------ #
    def view(self, viewer_id, now):
        tally = {}
        for idx in self.list_votes.values():
            tally[idx] = tally.get(idx, 0) + 1
        best = max(self.last_round.values(), default=0)
        winners = [pid for pid, pts in self.last_round.items() if pts == best and best > 0]
        v = {
            "code": self.code,
            "state": self.state.value,
            "host": self.host,
            "me": viewer_id,
            "round_seconds": self.round_seconds,
            "round_lengths": list(ROUND_LENGTHS),
            "alliteration": self.alliteration,
            "clever": self.clever,
            "members": [{"id": m.id, "name": m.name, "role": m.role.value,
                         "present": m.present, "score": m.score,
                         "gained": self.last_round.get(m.id)}   # None = didn't play last round
                        for m in self.members.values()],
            "round_winners": winners,
            "lists": [{"index": i, "name": l["name"], "votes": tally.get(i, 0)}
                      for i, l in enumerate(self.lists)],
            "my_list_vote": self.list_votes.get(viewer_id),
            "round": None,
        }
        if self.round:
            v["round"] = self._round_view(viewer_id, now)
        return v

    def _round_view(self, viewer_id, now):
        rnd = self.round
        present = self._present_ids()
        r = {
            "no": self.round_no,
            "phase": rnd.phase.value,
            "list_name": rnd.list_name,
            "quote": rnd.quote,
            "artist": rnd.artist,
            "alliteration": rnd.alliteration,
            "clever": rnd.clever,
            "categories": rnd.categories,
            "letter": rnd.letter,
            "mode": rnd.mode.value,
            "judge": rnd.judge,
            "acting_judge": self._acting_judge(),
            "i_play": viewer_id in rnd.answers,
        }
        if rnd.phase == Phase.PLAYING:
            r["seconds_left"] = max(0, round(rnd.ends_at - now))
            r["my_answers"] = rnd.answers.get(viewer_id)
            if viewer_id not in rnd.answers:
                # Watchers (viewers and the judge) see everyone's answers live, with names.
                # Players never get this, so they can't see each other's answers.
                r["table"] = [{"id": pid, "name": self.members[pid].name if pid in self.members else "?",
                               "answers": answers}
                              for pid, answers in rnd.answers.items()]
        elif rnd.phase == Phase.REVIEW:
            cat = rnd.index
            entries = []
            for slot, pid in enumerate(rnd.order[cat]):
                yes, no, voters = rnd.tally(pid, cat, present)
                entries.append({
                    "slot": slot,
                    "answer": rnd.answers[pid][cat],
                    "status": rnd.status(pid, cat),
                    "mine": pid == viewer_id,
                    "yes": yes, "no": no, "voters": voters,
                    "my_vote": rnd.votes.get((pid, cat), {}).get(viewer_id),
                    "decision": rnd.decisions.get((pid, cat)),
                    "base": rnd.outcome(pid, cat, present),     # 1 / 0.5 / 0, None = not decided yet
                    "points": rnd.points_for(pid, cat, present),   # with bonuses
                    "stars": rnd.star_count(pid, cat, present),
                    "my_star": viewer_id in rnd.stars.get((pid, cat), ()),
                    "is_clever": rnd.is_clever(pid, cat, present),
                })
            r.update({
                "index": cat,
                "category": rnd.categories[cat],
                "entries": entries,
                "all_decided": rnd.category_decided(present),
            })
        return r

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def present_members(self):
        return [m for m in self.members.values() if m.present]

    def _present_ids(self):
        return {m.id for m in self.present_members()}

    def _acting_judge(self):
        """The judge, or the host if the judge isn't present (so the round can't get stuck)."""
        rnd = self.round
        if not rnd or rnd.mode != Mode.JUDGE:
            return None
        judge = self.members.get(rnd.judge)
        return rnd.judge if judge and judge.present else self.host

    def _winning_list(self, rng):
        if not self.list_votes:
            return rng.randrange(len(self.lists))
        tally = {}
        for idx in self.list_votes.values():
            tally[idx] = tally.get(idx, 0) + 1
        best = max(tally.values())
        return rng.choice(sorted(i for i, c in tally.items() if c == best))

    def _require_host(self, member_id):
        if member_id != self.host:
            raise RoomError("NOT_HOST")

    def _require_lobby(self):
        if self.state != RoomState.LOBBY:
            raise RoomError("NOT_IN_LOBBY")

    def _require_round(self):
        if not self.round:
            raise RoomError("NO_ROUND")
        return self.round

    def _gone(self, member_id, now, rng):
        """Someone is no longer present (dropped or exited). If they were host,
        a random present member takes over. If nobody is left, note when the
        room went empty (the store deletes it after EMPTY_ROOM_TTL)."""
        others = [m.id for m in self.present_members()]
        if member_id == self.host and others:
            self.host = rng.choice(others)
        if not others:
            self.empty_since = now

    def _arrived(self, member):
        """Someone is present again: the room isn't empty, and if nobody present
        holds the host role (e.g. they're the only one here), they become host."""
        self.empty_since = None
        host = self.members.get(self.host)
        if host is None or not host.present:
            self.host = member.id

    def _get(self, member_id):
        member = self.members.get(member_id)
        if member is None:
            raise RoomError("NOT_A_MEMBER")
        return member
