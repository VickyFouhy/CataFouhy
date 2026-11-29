"""
game.py - the rules for ONE round. No web code, no rooms, no clock of its own.

A round goes:  PLAYING (answer until the timer runs out)  ->  REVIEW  ->  DONE

REVIEW goes one category at a time. Each answer is either settled automatically
(blank, wrong letter, duplicate = 0) or needs a decision:
  - democracy: the present players vote, never on their own answer.
    more yes = 1 point, more no = 0, tie = half a point.
    An answer is decided once the votes still to come can't change its result.
  - judge: the judge says yes (1) or no (0).
Next only works once every answer in the category is decided.

Bonuses (the host turns them on for the round):
  - alliteration: an accepted answer's points are multiplied by how many of its words
    start with the letter ("Big Blue Bus" for B = 3).
  - clever: +1 for an accepted answer the judge starred, or that at least half of the
    present players who can vote on it starred.

Who is present is passed in by the room, so this file never needs to know about rooms.
"""
from enum import Enum

# Hard letters (Q U V X Y Z) are left out. Uniform choice for now.
LETTERS = "ABCDEFGHIJKLMNOPRSTW"


class Phase(str, Enum):
    PLAYING = "PLAYING"
    REVIEW = "REVIEW"
    DONE = "DONE"


class Mode(str, Enum):
    DEMOCRACY = "DEMOCRACY"
    JUDGE = "JUDGE"


class GameError(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def normalize(text):
    """Comparable form of an answer: lowercase, single spaces, no leading The/A/An.
    So "The  Beatles" and "beatles" are the same answer, and it counts for B."""
    t = " ".join((text or "").lower().split())
    for prefix in ("the ", "a ", "an "):
        if t.startswith(prefix):
            return t[len(prefix):]
    return t


def result(yes, no):
    """Points for a finished vote: majority yes = 1, majority no = 0, tie = 0.5."""
    if yes > no:
        return 1.0
    if no > yes:
        return 0.0
    return 0.5


class Round:
    def __init__(self, list_name, categories, letter, mode, judge, players, ends_at, rng,
                 alliteration=False, clever=False, quote="", artist=""):
        self.list_name = list_name
        self.quote = quote                                   # a line from the song, shown while playing
        self.artist = artist
        self.alliteration = alliteration
        self.clever = clever
        self.categories = list(categories)
        self.letter = letter
        self.mode = mode
        self.judge = judge                                   # member id, or None in democracy
        self.ends_at = ends_at
        self.rng = rng
        self.phase = Phase.PLAYING
        self.answers = {pid: [""] * len(self.categories) for pid in players}
        # Review state
        self.index = 0                                       # which category is being reviewed
        self.order = {}                                      # category -> shuffled player ids (anonymous slots)
        self.votes = {}                                      # (player id, category) -> {voter id: True/False}
        self.decisions = {}                                  # (player id, category) -> True/False (judge mode)
        self.stars = {}                                      # (player id, category) -> {ids who starred it}
        self.points = {pid: 0.0 for pid in players}          # added up as each category is finished

    # ------------------------------------------------------------------ #
    # PLAYING
    # ------------------------------------------------------------------ #
    def save_answers(self, pid, answers, now):
        if self.phase != Phase.PLAYING or now >= self.ends_at:
            raise GameError("NOT_ANSWERING")
        if pid not in self.answers:
            raise GameError("NOT_PLAYING_THIS_ROUND")
        n = len(self.categories)
        cleaned = [str(a)[:60] for a in list(answers)[:n]]
        self.answers[pid] = cleaned + [""] * (n - len(cleaned))

    def expire(self, now):
        """Called regularly by the server. When time is up, start the review. Returns True if it did."""
        if self.phase != Phase.PLAYING or now < self.ends_at:
            return False
        self.phase = Phase.REVIEW
        for cat in range(len(self.categories)):
            order = list(self.answers)
            self.rng.shuffle(order)
            self.order[cat] = order
        return True

    def remove_player(self, pid):
        """A player exited the room for good: forget their answers and votes."""
        self.answers.pop(pid, None)
        self.points.pop(pid, None)
        for cat, order in self.order.items():
            if pid in order:
                order.remove(pid)
        for ballot in self.votes.values():
            ballot.pop(pid, None)
        for starred in self.stars.values():
            starred.discard(pid)

    # ------------------------------------------------------------------ #
    # REVIEW: automatic results
    # ------------------------------------------------------------------ #
    def status(self, pid, cat):
        """'blank', 'wrong_letter', 'duplicate' (all 0, no vote) or 'vote' (needs a decision)."""
        text = normalize(self.answers[pid][cat])
        if not text:
            return "blank"
        if text[0].upper() != self.letter:
            return "wrong_letter"
        for other, answers in self.answers.items():
            if other != pid and normalize(answers[cat]) == text:
                return "duplicate"
        return "vote"

    # ------------------------------------------------------------------ #
    # REVIEW: votes and judge decisions
    # ------------------------------------------------------------------ #
    def voters_for(self, pid, present):
        """Who may vote on this player's answer: present players in this round, except the author."""
        return [v for v in self.answers if v in present and v != pid]

    def vote(self, voter, slot, yes, present):
        """Democracy: a present player votes yes/no on an answer. Voting the same way again takes it back."""
        pid = self._slot_owner(slot)
        if self.mode != Mode.DEMOCRACY:
            raise GameError("NOT_DEMOCRACY")
        if voter not in self.voters_for(pid, present):
            raise GameError("CANNOT_VOTE_ON_THIS")
        if self.status(pid, self.index) != "vote":
            raise GameError("NO_VOTE_NEEDED")
        ballot = self.votes.setdefault((pid, self.index), {})
        if ballot.get(voter) is yes:
            del ballot[voter]
        else:
            ballot[voter] = yes

    def decide(self, judge, slot, yes):
        """Judge mode: the judge says yes or no on an answer (can change their mind until Next)."""
        pid = self._slot_owner(slot)
        if self.mode != Mode.JUDGE:
            raise GameError("NOT_JUDGE_MODE")
        if judge != self.judge:
            raise GameError("NOT_THE_JUDGE")
        if self.status(pid, self.index) != "vote":
            raise GameError("NO_VOTE_NEEDED")
        self.decisions[(pid, self.index)] = yes

    def outcome(self, pid, cat, present):
        """Points this answer gets, or None if it isn't decided yet."""
        if self.status(pid, cat) != "vote":
            return 0.0
        if self.mode == Mode.JUDGE:
            decision = self.decisions.get((pid, cat))
            return None if decision is None else (1.0 if decision else 0.0)
        voters = self.voters_for(pid, present)
        ballot = self.votes.get((pid, cat), {})
        yes = sum(1 for v in voters if ballot.get(v) is True)
        no = sum(1 for v in voters if ballot.get(v) is False)
        remaining = len(voters) - yes - no
        best, worst = result(yes + remaining, no), result(yes, no + remaining)
        return best if best == worst else None

    # ------------------------------------------------------------------ #
    # REVIEW: bonuses
    # ------------------------------------------------------------------ #
    def star(self, voter, slot, present):
        """Clever bonus: star an answer (tap again to take it back). In judge mode only the
        judge can; in democracy, anyone who can vote on it."""
        pid = self._slot_owner(slot)
        if not self.clever:
            raise GameError("CLEVER_BONUS_OFF")
        if self.status(pid, self.index) != "vote":
            raise GameError("NO_VOTE_NEEDED")
        if self.mode == Mode.JUDGE:
            if voter != self.judge:
                raise GameError("NOT_THE_JUDGE")
        elif voter not in self.voters_for(pid, present):
            raise GameError("CANNOT_VOTE_ON_THIS")
        starred = self.stars.setdefault((pid, self.index), set())
        if voter in starred:
            starred.remove(voter)
        else:
            starred.add(voter)

    def star_count(self, pid, cat, present):
        """Stars that count: the judge's, or present players who can vote on it."""
        starred = self.stars.get((pid, cat), set())
        if self.mode == Mode.JUDGE:
            return 1 if self.judge in starred else 0
        return sum(1 for v in self.voters_for(pid, present) if v in starred)

    def is_clever(self, pid, cat, present):
        if not self.clever:
            return False
        stars = self.star_count(pid, cat, present)
        if self.mode == Mode.JUDGE:
            return stars == 1
        return stars > 0 and stars * 2 >= len(self.voters_for(pid, present))

    def points_for(self, pid, cat, present):
        """Points for an answer with bonuses, or None if it isn't decided yet.
        Bonuses only apply to answers that got points."""
        base = self.outcome(pid, cat, present)
        if not base:
            return base
        points = base
        if self.alliteration:
            words = normalize(self.answers[pid][cat]).split()
            points *= max(1, sum(1 for w in words if w[0].upper() == self.letter))
        if self.is_clever(pid, cat, present):
            points += 1
        return points

    def tally(self, pid, cat, present):
        """(yes, no, voters) counting only present voters."""
        voters = self.voters_for(pid, present)
        ballot = self.votes.get((pid, cat), {})
        return (sum(1 for v in voters if ballot.get(v) is True),
                sum(1 for v in voters if ballot.get(v) is False),
                len(voters))

    def category_decided(self, present):
        return all(self.outcome(pid, self.index, present) is not None for pid in self.order[self.index])

    def next(self, present):
        """Finish the current category (only once every answer is decided) and move on.
        Returns True when the whole round is DONE."""
        if self.phase != Phase.REVIEW:
            raise GameError("NOT_REVIEWING")
        if not self.category_decided(present):
            raise GameError("NOT_ALL_DECIDED")
        for pid in self.order[self.index]:
            self.points[pid] += self.points_for(pid, self.index, present)
        self.index += 1
        if self.index >= len(self.categories):
            self.phase = Phase.DONE
            return True
        return False

    # ------------------------------------------------------------------ #
    def _slot_owner(self, slot):
        if self.phase != Phase.REVIEW:
            raise GameError("NOT_REVIEWING")
        order = self.order[self.index]
        if not isinstance(slot, int) or not 0 <= slot < len(order):
            raise GameError("BAD_SLOT")
        return order[slot]
