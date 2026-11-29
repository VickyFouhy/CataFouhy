"""
game.py - the RULES of the game.

This file knows nothing about websites or the internet. It is plain Python
that keeps track of ONE game: who's playing, which phase we're in, everyone's
answers, and the scores. app.py (the web part) calls the methods in here.

Keeping the rules separate from the web stuff is a very common pattern:
you can read and reason about the game without thinking about browsers.

A game moves through these PHASES, in order:

    lobby -> list_vote -> playing -> review -> round_results
                ^                                   |
                |______ (next round) _______________|
                                                    |
                                                  final  (after the last round)

This "list of phases + rules for moving between them" idea is called a
STATE MACHINE. Nearly every game is one.
"""
import random
import time

# Letters we pick from. Q, U, V, X, Y and Z are left out because they're brutal.
LETTERS = "ABCDEFGHIJKLMNOPRSTW"


def normalize(text):
    """Turn an answer into a 'comparable' form.

    "  The Beatles " and "beatles" should count as the same answer,
    so we lowercase, trim spaces, and drop a leading "the", "a" or "an".
    """
    t = " ".join(text.lower().split())
    for prefix in ("the ", "a ", "an "):
        if t.startswith(prefix):
            t = t[len(prefix):]
    return t


class Player:
    def __init__(self, player_id, name):
        self.id = player_id
        self.name = name
        self.round_points = {}   # round number -> points the game worked out
        self.adjustments = {}    # round number -> points the host added (+) or took away (-)
        self.connected = True

    def points_for(self, round_number):
        """Points for one round, including any changes the host made."""
        return self.round_points.get(round_number, 0) + self.adjustments.get(round_number, 0)

    # @property lets us write player.score (no brackets) even though it's worked out each time.
    @property
    def score(self):
        rounds = set(self.round_points) | set(self.adjustments)
        return sum(self.points_for(r) for r in rounds)


class Game:
    def __init__(self, code, host_id, all_lists):
        self.code = code                # the 4-letter room code
        self.host_id = host_id          # whoever created the game (in judge mode, the host is the judge)
        self.all_lists = all_lists      # this game's copy of the lists, taken when it was created
        self.players = {}               # player_id -> Player

        # --- Settings (the host can change these in the lobby) ---
        self.mode = "vote"              # "vote" = players vote, "judge" = host judges
        self.timer_seconds = 120
        self.total_rounds = 3
        self.alliteration = False       # bonus points for "Elly Elephant"-style answers
        self.clever_bonus = False       # players can award +1 for a brilliant answer

        # --- Where are we? ---
        self.phase = "lobby"
        self.round = 0
        self.round_token = 0            # goes up every round, never resets (used by the timer)

        # --- List voting ---
        self.used_lists = set()         # indexes of lists already played this game
        self.list_options = []          # indexes of the lists on the ballot right now
        self.list_votes = {}            # player_id -> list index they voted for

        # --- The current round ---
        self.list_name = ""
        self.list_quote = ""            # a line from the song, shown with the letter
        self.list_artist = ""
        self.categories = []
        self.letter = ""
        self.round_ends_at = 0          # time.time() when the timer hits zero
        self.letter_confirmed = False   # has the host pressed "Keep it" on this round's letter?
        self.answers = {}               # player_id -> [answer for category 0, 1, 2...]
        self.done_players = set()       # who pressed "I'm done"

        # --- Reviewing answers ---
        self.review_index = 0           # which category we're looking at
        self.review_order = {}          # category_number -> [player ids in a shuffled order]
        self.judge_rejects = set()      # {(player_id, category_number)} - judge mode
        self.votes = {}                 # (player_id, category_number) -> {voter_id: True/False} - vote mode
        self.clever_votes = {}          # (player_id, category_number) -> {ids of people who gave it a star}

    # ------------------------------------------------------------------ #
    # Small helpers
    # ------------------------------------------------------------------ #
    def is_host(self, player_id):
        return player_id == self.host_id

    def is_judge(self, player_id):
        """In judge mode, the host IS the judge."""
        return self.mode == "judge" and player_id == self.host_id

    def contestants(self):
        """Players who actually write answers.
        In judge mode the judge doesn't play."""
        return [p for p in self.players.values() if not self.is_judge(p.id)]

    def connected_players(self):
        return [p for p in self.players.values() if p.connected]

    # ------------------------------------------------------------------ #
    # Lobby
    # ------------------------------------------------------------------ #
    def add_player(self, player_id, name):
        if player_id not in self.players:
            self.players[player_id] = Player(player_id, name)
        return self.players[player_id]

    def remove_player(self, player_id):
        """Someone clicked Leave. In the lobby we forget them completely;
        mid-game we just mark them as away so their scores stay."""
        if player_id not in self.players:
            return
        if self.phase == "lobby":
            del self.players[player_id]
            # If the host left, hand the crown to whoever joined next.
            if player_id == self.host_id and self.players:
                self.host_id = next(iter(self.players))
        else:
            self.players[player_id].connected = False

    def update_settings(self, mode, timer_seconds, total_rounds, alliteration, clever_bonus):
        if mode in ("vote", "judge"):
            self.mode = mode
        self.alliteration = alliteration
        self.clever_bonus = clever_bonus
        # max/min "clamps" the number so nobody can set a 0-second timer.
        self.timer_seconds = max(30, min(600, timer_seconds))
        self.total_rounds = max(1, min(20, total_rounds))

    def set_judge(self, player_id):
        """The host picks someone else to judge. In judge mode the judge is always
        the host, so this hands over the host's crown too (settings, Start, etc.)."""
        if player_id in self.players and self.players[player_id].connected:
            self.host_id = player_id

    def start_game(self):
        for p in self.players.values():
            p.round_points = {}
            p.adjustments = {}
        self.round = 0
        self.used_lists = set()
        self.start_list_vote()

    # ------------------------------------------------------------------ #
    # Voting on which list to play
    # ------------------------------------------------------------------ #
    def start_list_vote(self):
        # Every list is on the ballot, every round. Lists already played this game
        # are still allowed, they just get a "played" label (see state_for).
        self.list_options = list(range(len(self.all_lists)))
        self.list_votes = {}
        self.phase = "list_vote"

    def vote_for_list(self, player_id, list_index):
        if self.phase == "list_vote" and list_index in self.list_options:
            self.list_votes[player_id] = list_index

    def everyone_voted_for_list(self):
        return all(p.id in self.list_votes for p in self.connected_players())

    def finish_list_vote(self):
        """Count the votes. Ties are broken randomly."""
        counts = {i: 0 for i in self.list_options}
        for i in self.list_votes.values():
            counts[i] += 1
        most = max(counts.values())
        winners = [i for i, c in counts.items() if c == most]
        chosen = random.choice(winners)
        self.used_lists.add(chosen)
        self.start_round(chosen)

    # ------------------------------------------------------------------ #
    # Playing a round
    # ------------------------------------------------------------------ #
    def start_round(self, list_index):
        chosen = self.all_lists[list_index]
        self.list_name = chosen["name"]
        # .get(..., "") = "use it if it's there, otherwise blank", so a list with no quote still works.
        self.list_quote = chosen.get("quote", "")
        self.list_artist = chosen.get("artist", "")
        self.categories = chosen["categories"]
        self.round += 1
        self.round_token += 1
        self.letter = random.choice(LETTERS)
        # Everyone who's playing starts with a blank answer for each category.
        self.answers = {p.id: [""] * len(self.categories) for p in self.contestants()}
        self.done_players = set()
        self.judge_rejects = set()
        self.votes = {}
        self.clever_votes = {}
        self.letter_confirmed = False            # the clock starts when the host keeps the letter
        self.phase = "playing"

    def shuffle_letter(self):
        """The host didn't like the letter: pick a DIFFERENT one.
        Only allowed before they press "Keep it", so nobody has typed anything yet.
        round_token goes up so every browser redraws the letter screen
        (see answersBuiltFor in game.js)."""
        if self.phase != "playing" or self.letter_confirmed:
            return
        self.letter = random.choice([l for l in LETTERS if l != self.letter])
        self.round_token += 1

    def keep_letter(self):
        """The host is happy with the letter: start the clock."""
        if self.phase != "playing" or self.letter_confirmed:
            return
        self.letter_confirmed = True
        self.round_ends_at = time.time() + self.timer_seconds

    def save_answers(self, player_id, answers):
        if self.phase != "playing" or not self.letter_confirmed or player_id not in self.answers:
            return
        if player_id in self.done_players:
            return                               # locked in, no sneaky edits
        n = len(self.categories)
        cleaned = [str(a)[:60] for a in answers][:n]
        cleaned += [""] * (n - len(cleaned))     # pad if too short
        self.answers[player_id] = cleaned

    def mark_done(self, player_id):
        if self.phase == "playing" and self.letter_confirmed and player_id in self.answers:
            self.done_players.add(player_id)

    def everyone_done(self):
        return all(pid in self.done_players for pid in self.answers
                   if self.players[pid].connected)

    def end_round(self):
        self.phase = "review"
        self.review_index = 0
        # ANONYMITY: shuffle the order of answers separately for each category.
        # If we always listed them in join order, you could work out that
        # "the 2nd answer is always Bob's".
        self.review_order = {}
        for cat in range(len(self.categories)):
            order = list(self.answers.keys())
            random.shuffle(order)
            self.review_order[cat] = order

    # ------------------------------------------------------------------ #
    # Reviewing answers
    #
    # Browsers never learn whose answer is whose. They only know answers by
    # their "slot" (position in the shuffled list). We turn slot -> player here.
    # ------------------------------------------------------------------ #
    def player_in_slot(self, cat, slot):
        order = self.review_order.get(cat, [])
        if 0 <= slot < len(order):
            return order[slot]
        return None

    def judge_decide(self, judge_id, cat, slot, accept):
        """Judge mode: the judge clicks Yes (accept) or No (reject)."""
        if not self.is_judge(judge_id) or self.phase != "review":
            return
        player_id = self.player_in_slot(cat, slot)
        if player_id is None:
            return
        if accept:
            self.judge_rejects.discard((player_id, cat))
        else:
            self.judge_rejects.add((player_id, cat))

    def cast_vote(self, voter_id, cat, slot, vote):
        """Vote mode: a player votes Yes (True) or No (False) on an answer.
        Clicking the same choice again takes your vote back."""
        if self.mode != "vote" or self.phase != "review":
            return
        player_id = self.player_in_slot(cat, slot)
        if player_id is None or voter_id not in self.answers or voter_id == player_id:
            return                               # must be playing, can't vote on yourself
        ballot = self.votes.setdefault((player_id, cat), {})
        if ballot.get(voter_id) == vote:
            del ballot[voter_id]                 # un-vote
        else:
            ballot[voter_id] = vote

    def vote_counts(self, player_id, cat):
        ballot = self.votes.get((player_id, cat), {})
        yes = sum(1 for v in ballot.values() if v)
        return yes, len(ballot) - yes

    def is_rejected(self, player_id, cat):
        if self.mode == "judge":
            return (player_id, cat) in self.judge_rejects
        # Vote mode: rejected if more people said No than Yes.
        # A tie (or no votes at all) gives the benefit of the doubt.
        yes, no = self.vote_counts(player_id, cat)
        return no > yes

    def answer_status(self, player_id, cat):
        """Decide what one answer is worth. Returns one of:
        "blank", "wrong_letter", "rejected", "duplicate", "ok" (= 1 point)."""
        text = normalize(self.answers[player_id][cat])
        if not text:
            return "blank"
        if text[0].upper() != self.letter:
            return "wrong_letter"
        if self.is_rejected(player_id, cat):
            return "rejected"
        # Classic Scattergories rule: if two people wrote the same thing, nobody scores.
        for other_id, other_answers in self.answers.items():
            if other_id != player_id and normalize(other_answers[cat]) == text:
                return "duplicate"
        return "ok"

    # ---------------- Bonus points ---------------- #
    def clever_toggle(self, voter_id, cat, slot):
        """Someone tapped ⭐ Clever on an answer (tap again to take it back)."""
        if not self.clever_bonus or self.phase != "review":
            return
        player_id = self.player_in_slot(cat, slot)
        if player_id is None:
            return
        if self.mode == "judge":
            if not self.is_judge(voter_id):
                return                           # only the judge can award it
        elif voter_id not in self.answers or voter_id == player_id:
            return                               # must be playing, can't star yourself
        stars = self.clever_votes.setdefault((player_id, cat), set())
        if voter_id in stars:
            stars.remove(voter_id)
        else:
            stars.add(voter_id)

    def is_clever(self, player_id, cat):
        """Does this answer earn the +1 clever bonus?"""
        if not self.clever_bonus:
            return False
        stars = len(self.clever_votes.get((player_id, cat), ()))
        if stars == 0:
            return False
        if self.mode == "judge":
            return True                          # the judge starred it - done
        # Vote mode: at least half of the OTHER players have to agree.
        other_players = len(self.answers) - 1
        return stars * 2 >= other_players

    def answer_points(self, player_id, cat):
        """How many points one answer is worth, bonuses included."""
        if self.answer_status(player_id, cat) != "ok":
            return 0
        points = 1
        if self.alliteration:
            # "Elly Elephant" for E -> 2 words start with E -> 2 points.
            words = normalize(self.answers[player_id][cat]).split()
            points = max(1, sum(1 for w in words if w[0].upper() == self.letter))
        if self.is_clever(player_id, cat):
            points += 1
        return points

    def next_category(self):
        self.review_index += 1
        if self.review_index >= len(self.categories):
            self.score_round()

    def score_round(self):
        for pid in self.answers:
            points = sum(self.answer_points(pid, c) for c in range(len(self.categories)))
            self.players[pid].round_points[self.round] = points
        self.phase = "round_results"

    def adjust_points(self, host_id, player_id, round_number, change):
        """The host clicked - or + on someone's score for a round.
        Only allowed on the results screens, and only one point at a time."""
        if host_id != self.host_id or self.phase not in ("round_results", "final"):
            return
        if player_id not in self.players or not 1 <= round_number <= self.round:
            return
        if change not in (1, -1):
            return
        player = self.players[player_id]
        new_total = player.adjustments.get(round_number, 0) + change
        if new_total == 0:
            player.adjustments.pop(round_number, None)   # back to what the game worked out
        else:
            player.adjustments[round_number] = new_total

    def next_round(self):
        if self.round >= self.total_rounds:
            self.phase = "final"
        else:
            self.start_list_vote()

    # ------------------------------------------------------------------ #
    # What each player is allowed to see
    # ------------------------------------------------------------------ #
    def state_for(self, player_id):
        """Build a snapshot of the game for ONE player.

        This is what gets sent to their browser. It's personalised: e.g. during
        the round you get YOUR answers but never anyone else's (no cheating!).
        """
        s = {
            "code": self.code,
            "phase": self.phase,
            "my_id": player_id,
            "host_id": self.host_id,
            "is_host": self.is_host(player_id),
            "is_judge": self.is_judge(player_id),
            "mode": self.mode,
            "timer_seconds": self.timer_seconds,
            "total_rounds": self.total_rounds,
            "alliteration": self.alliteration,
            "clever_bonus": self.clever_bonus,
            "round": self.round,
            "players": [
                {"id": p.id, "name": p.name, "score": p.score,
                 "connected": p.connected, "done": p.id in self.done_players,
                 # one number per round played so far, for the scoreboard
                 "rounds": [p.points_for(r) for r in range(1, self.round + 1)],
                 "edited": [r in p.adjustments for r in range(1, self.round + 1)]}
                for p in self.players.values()
            ],
        }

        if self.phase == "list_vote":
            s["list_options"] = [
                {"index": i, "name": self.all_lists[i]["name"],
                 "played": i in self.used_lists,
                 "votes": sum(1 for v in self.list_votes.values() if v == i)}
                for i in self.list_options
            ]
            s["my_list_vote"] = self.list_votes.get(player_id)
            s["votes_in"] = len(self.list_votes)
            s["voters"] = len(self.connected_players())

        if self.phase in ("playing", "review", "round_results"):
            s["letter"] = self.letter
            s["list_name"] = self.list_name
            s["list_quote"] = self.list_quote
            s["list_artist"] = self.list_artist
            s["categories"] = self.categories

        if self.phase == "playing":
            s["round_token"] = self.round_token
            # Seconds left, not a clock time: everyone's computer clock is slightly different.
            s["letter_confirmed"] = self.letter_confirmed
            s["seconds_left"] = (max(0, round(self.round_ends_at - time.time()))
                                 if self.letter_confirmed else self.timer_seconds)
            s["i_am_playing"] = player_id in self.answers
            s["i_am_done"] = player_id in self.done_players
            s["my_answers"] = self.answers.get(player_id)

        if self.phase == "review":
            cat = self.review_index
            s["review_index"] = cat
            s["can_vote"] = self.mode == "vote" and player_id in self.answers
            # Notice what's NOT in here: no names and no player ids. That keeps it
            # anonymous even for someone snooping in their browser's dev tools.
            entries = []
            for slot, pid in enumerate(self.review_order[cat]):
                yes, no = self.vote_counts(pid, cat)
                entries.append({
                    "slot": slot,
                    "answer": self.answers[pid][cat],
                    "status": self.answer_status(pid, cat),
                    "rejected": self.is_rejected(pid, cat),
                    "is_mine": pid == player_id,     # so you can't vote on your own
                    "yes": yes,
                    "no": no,
                    "my_vote": self.votes.get((pid, cat), {}).get(player_id),  # True / False / None
                    "points": self.answer_points(pid, cat),
                    "is_clever": self.is_clever(pid, cat),
                    "clever_votes": len(self.clever_votes.get((pid, cat), ())),
                    "my_clever": player_id in self.clever_votes.get((pid, cat), ()),
                })
            s["entries"] = entries

        if self.phase == "round_results":
            # Still anonymous: every answer from the round, grouped by category,
            # in the same shuffled order as the review, with no names attached.
            s["summary"] = [
                {"category": self.categories[cat],
                 "answers": [{"answer": self.answers[pid][cat],
                              "status": self.answer_status(pid, cat),
                              "points": self.answer_points(pid, cat),
                              "is_clever": self.is_clever(pid, cat),
                              "is_mine": pid == player_id}
                             for pid in self.review_order[cat]
                             if self.answers[pid][cat].strip()]}   # skip blanks
                for cat in range(len(self.categories))
            ]

        return s
