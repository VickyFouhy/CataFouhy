"""Room management rules. Run with:  python -m unittest -v"""
import random
import unittest

from rooms import Role, RoomError, RoomState
from store import EMPTY_ROOM_TTL, Store


class RoomTestCase(unittest.TestCase):
    def setUp(self):
        self.store = Store(rng=random.Random(1))

    def start(self, room, host_id):
        """Start a democracy round (needs 2 present players, so add one if needed)."""
        players = [m for m in room.present_members() if m.role == Role.PLAYER]
        if len(players) < 2:
            self.store.join_room(room.code, "Extra")
        room.start_round(host_id, "DEMOCRACY", None, 0, random.Random(1))

    def assertRoomError(self, code, fn, *args):
        with self.assertRaises(RoomError) as ctx:
            fn(*args)
        self.assertEqual(ctx.exception.code, code)


class CreateAndJoin(RoomTestCase):
    def test_create_room_starts_in_lobby_with_creator_as_host(self):
        room, alice, token = self.store.create_room("Alice")
        self.assertEqual(room.state, RoomState.LOBBY)
        self.assertEqual(room.host, alice.id)
        self.assertEqual(alice.role, Role.PLAYER)
        self.assertRegex(room.code, r"^[A-Z]{4}$")

    def test_room_codes_are_unique(self):
        codes = {self.store.create_room("X")[0].code for _ in range(200)}
        self.assertEqual(len(codes), 200)

    def test_join_in_lobby_as_player(self):
        room, _, _ = self.store.create_room("Alice")
        _, bob, _ = self.store.join_room(room.code, "Bob")
        self.assertEqual(bob.role, Role.PLAYER)
        self.assertEqual(len(room.members), 2)

    def test_join_code_is_case_and_space_insensitive(self):
        room, _, _ = self.store.create_room("Alice")
        _, bob, _ = self.store.join_room(f"  {room.code.lower()} ", "Bob")
        self.assertIn(bob.id, room.members)

    def test_join_unknown_room(self):
        self.assertRoomError("ROOM_NOT_FOUND", self.store.join_room, "ZZZZ", "Bob")

    def test_name_required(self):
        self.assertRoomError("NAME_REQUIRED", self.store.create_room, "   ")

    def test_duplicate_names_allowed_ids_unique(self):
        room, a, _ = self.store.create_room("Sam")
        _, b, _ = self.store.join_room(room.code, "Sam")
        self.assertEqual(a.name, b.name)
        self.assertNotEqual(a.id, b.id)


class InGame(RoomTestCase):
    def test_join_during_round_as_viewer(self):
        room, alice, _ = self.store.create_room("Alice")
        self.start(room, alice.id)
        _, carl, _ = self.store.join_room(room.code, "Carl")
        self.assertEqual(carl.role, Role.VIEWER)

    def test_can_choose_viewer_in_lobby(self):
        room, _, _ = self.store.create_room("Alice")
        _, vic, _ = self.store.join_room(room.code, "Vic", viewer=True)
        self.assertEqual(vic.role, Role.VIEWER)

    def test_roles_stay_after_round_ends(self):
        room, alice, _ = self.store.create_room("Alice")
        self.start(room, alice.id)
        _, carl, _ = self.store.join_room(room.code, "Carl")
        room.end_round(alice.id)
        self.assertEqual(room.state, RoomState.LOBBY)
        self.assertEqual(carl.role, Role.VIEWER)

    def test_only_host_can_end_round(self):
        room, alice, _ = self.store.create_room("Alice")
        _, bob, _ = self.store.join_room(room.code, "Bob")
        self.start(room, alice.id)
        self.assertRoomError("NOT_HOST", room.end_round, bob.id)

    def test_only_host_can_start_round(self):
        room, _, _ = self.store.create_room("Alice")
        _, bob, _ = self.store.join_room(room.code, "Bob")
        self.assertRoomError("NOT_HOST", room.start_round, bob.id, "DEMOCRACY", None, 0, random.Random())

    def test_cannot_start_twice(self):
        room, alice, _ = self.store.create_room("Alice")
        self.start(room, alice.id)
        self.assertRoomError("NOT_IN_LOBBY", room.start_round, alice.id, "DEMOCRACY", None, 0, random.Random())

    def test_lobby_shows_points_gained_last_round(self):
        room, alice, _ = self.store.create_room("Alice")
        _, bob, _ = self.store.join_room(room.code, "Bob")
        _, vic, _ = self.store.join_room(room.code, "Vic", viewer=True)
        self.start(room, alice.id)
        letter = room.round.letter
        room.save_answers(alice.id, [letter + "pple"], 0)
        room.tick(room.round.ends_at)
        room.vote_answer(bob.id, room.round.order[0].index(alice.id), True)
        room.next(alice.id)
        room.end_round(alice.id)
        v = room.view(alice.id, 0)
        gained = {m["id"]: m["gained"] for m in v["members"]}
        self.assertEqual(gained, {alice.id: 1.0, bob.id: 0.0, vic.id: None})
        self.assertEqual(v["round_winners"], [alice.id])
        self.start(room, alice.id)
        self.assertEqual(room.view(alice.id, 0)["round_winners"], [])

    def play_one_answer(self, room, alice, bob, answer):
        """Alice answers category 1, time runs out, Bob votes yes."""
        self.start(room, alice.id)
        room.save_answers(alice.id, [answer.replace("_", room.round.letter)], 0)
        room.tick(room.round.ends_at)
        slot = room.round.order[0].index(alice.id)
        room.vote_answer(bob.id, slot, True)
        return slot

    def test_alliteration_multiplies_points(self):
        room, alice, _ = self.store.create_room("Alice")
        _, bob, _ = self.store.join_room(room.code, "Bob")
        room.set_bonuses(alice.id, True, False)
        self.play_one_answer(room, alice, bob, "The _ig _lue bus")
        room.next(alice.id)
        room.end_round(alice.id)
        self.assertEqual(alice.score, 2.0)   # "the" is ignored, "bus" doesn't start with the letter

    def test_clever_star_adds_a_point(self):
        room, alice, _ = self.store.create_room("Alice")
        _, bob, _ = self.store.join_room(room.code, "Bob")
        room.set_bonuses(alice.id, False, True)
        slot = self.play_one_answer(room, alice, bob, "_pple")
        room.star_answer(bob.id, slot)
        self.assertEqual(room.view(bob.id, 0)["round"]["entries"][slot]["points"], 2.0)
        self.assertRaises(Exception, room.star_answer, alice.id, slot)   # not on your own
        room.next(alice.id)
        room.end_round(alice.id)
        self.assertEqual(alice.score, 2.0)

    def test_no_bonus_on_rejected_answer(self):
        room, alice, _ = self.store.create_room("Alice")
        _, bob, _ = self.store.join_room(room.code, "Bob")
        room.set_bonuses(alice.id, True, True)
        slot = self.play_one_answer(room, alice, bob, "_pple")
        room.vote_answer(bob.id, slot, False)
        room.star_answer(bob.id, slot)
        room.next(alice.id)
        room.end_round(alice.id)
        self.assertEqual(alice.score, 0.0)

    def test_host_adjusts_scores_in_lobby_only(self):
        room, alice, _ = self.store.create_room("Alice")
        _, bob, _ = self.store.join_room(room.code, "Bob")
        room.adjust_score(alice.id, bob.id, 1)
        room.adjust_score(alice.id, bob.id, 1)
        room.adjust_score(alice.id, bob.id, -1)
        self.assertEqual(bob.score, 1.0)
        self.assertRoomError("NOT_HOST", room.adjust_score, bob.id, bob.id, 1)
        self.assertRoomError("BAD_CHANGE", room.adjust_score, alice.id, bob.id, 5)
        self.start(room, alice.id)
        self.assertRoomError("NOT_IN_LOBBY", room.adjust_score, alice.id, bob.id, 1)

    def test_quote_shown_with_round(self):
        room, alice, _ = self.store.create_room("Alice")
        self.start(room, alice.id)
        r = room.view(alice.id, 0)["round"]
        self.assertTrue(r["quote"])
        self.assertTrue(r["artist"])


class Host(RoomTestCase):
    def test_host_can_hand_role_to_anyone_present_including_viewer(self):
        room, alice, _ = self.store.create_room("Alice")
        self.start(room, alice.id)
        _, viewer, _ = self.store.join_room(room.code, "Vic")
        room.transfer_host(alice.id, viewer.id)
        self.assertEqual(room.host, viewer.id)

    def test_only_host_can_hand_over(self):
        room, alice, _ = self.store.create_room("Alice")
        _, bob, _ = self.store.join_room(room.code, "Bob")
        self.assertRoomError("NOT_HOST", room.transfer_host, bob.id, bob.id)

    def test_cannot_hand_to_someone_who_left(self):
        room, alice, _ = self.store.create_room("Alice")
        _, bob, bob_token = self.store.join_room(room.code, "Bob")
        self.store.drop(bob_token, now=0)
        self.assertRoomError("MEMBER_NOT_PRESENT", room.transfer_host, alice.id, bob.id)

    def test_host_dropping_passes_role_to_a_random_present_member(self):
        room, alice, alice_token = self.store.create_room("Alice")
        others = {self.store.join_room(room.code, n)[1].id for n in ("Bob", "Cat", "Dan")}
        self.store.drop(alice_token, now=0)
        self.assertIn(room.host, others)

    def test_new_host_is_random_not_fixed(self):
        picked = set()
        for seed in range(30):
            store = Store(rng=random.Random(seed))
            room, _, host_token = store.create_room("Alice")
            for n in ("Bob", "Cat", "Dan"):
                store.join_room(room.code, n)
            store.drop(host_token, now=0)
            picked.add(room.host)
        self.assertGreater(len(picked), 1)

    def test_last_person_left_is_host(self):
        room, alice, alice_token = self.store.create_room("Alice")
        _, bob, _ = self.store.join_room(room.code, "Bob")
        self.store.drop(alice_token, now=0)
        self.assertEqual(room.host, bob.id)

    def test_non_host_dropping_keeps_host(self):
        room, alice, _ = self.store.create_room("Alice")
        _, _, bob_token = self.store.join_room(room.code, "Bob")
        self.store.drop(bob_token, now=0)
        self.assertEqual(room.host, alice.id)


class DropAndReturn(RoomTestCase):
    def test_drop_marks_away_but_remembers_member(self):
        room, alice, _ = self.store.create_room("Alice")
        _, bob, bob_token = self.store.join_room(room.code, "Bob")
        self.store.drop(bob_token, now=0)
        self.assertFalse(bob.present)
        self.assertIn(bob.id, room.members)

    def test_rejoin_with_token_is_the_same_person(self):
        room, _, _ = self.store.create_room("Alice")
        _, bob, bob_token = self.store.join_room(room.code, "Bob")
        self.store.drop(bob_token, now=0)
        _, back = self.store.rejoin(bob_token)
        self.assertIs(back, bob)
        self.assertTrue(back.present)
        self.assertEqual(len(room.members), 2)

    def test_player_returning_mid_game_is_still_a_player(self):
        room, alice, _ = self.store.create_room("Alice")
        _, bob, bob_token = self.store.join_room(room.code, "Bob")
        self.start(room, alice.id)
        self.store.drop(bob_token, now=0)
        _, back = self.store.rejoin(bob_token)
        self.assertEqual(back.role, Role.PLAYER)

    def test_unknown_token(self):
        self.assertRoomError("UNKNOWN_TOKEN", self.store.rejoin, "not-a-token")

    def test_dropping_twice_is_harmless(self):
        room, alice, _ = self.store.create_room("Alice")
        _, _, bob_token = self.store.join_room(room.code, "Bob")
        self.store.drop(bob_token, now=0)
        self.store.drop(bob_token, now=1)
        self.assertEqual(room.host, alice.id)

    def test_tokens_are_not_stored_on_the_room(self):
        room, _, token = self.store.create_room("Alice")
        self.assertNotIn(token, repr(room))


class ExitPermanently(RoomTestCase):
    def test_exit_removes_member_from_room(self):
        room, _, _ = self.store.create_room("Alice")
        _, bob, bob_token = self.store.join_room(room.code, "Bob")
        self.store.exit(bob_token, now=0)
        self.assertNotIn(bob.id, room.members)

    def test_exit_token_stops_working(self):
        room, _, _ = self.store.create_room("Alice")
        _, _, bob_token = self.store.join_room(room.code, "Bob")
        self.store.exit(bob_token, now=0)
        self.assertRoomError("UNKNOWN_TOKEN", self.store.rejoin, bob_token)

    def test_exit_then_join_again_is_a_new_member_and_no_ghost(self):
        room, _, _ = self.store.create_room("Alice")
        _, bob, bob_token = self.store.join_room(room.code, "Bob")
        self.store.exit(bob_token, now=0)
        _, bob_again, _ = self.store.join_room(room.code, "Bob")
        self.assertNotEqual(bob_again.id, bob.id)
        self.assertEqual([m.name for m in room.members.values()], ["Alice", "Bob"])

    def test_repeated_exit_and_join_never_piles_up(self):
        room, _, _ = self.store.create_room("Alice")
        for _ in range(5):
            _, _, token = self.store.join_room(room.code, "Bob")
            self.store.exit(token, now=0)
        self.assertEqual(len(room.members), 1)

    def test_host_exiting_passes_role_to_present_member(self):
        room, _, alice_token = self.store.create_room("Alice")
        _, bob, _ = self.store.join_room(room.code, "Bob")
        self.store.exit(alice_token, now=0)
        self.assertEqual(room.host, bob.id)

    def test_last_person_exiting_starts_the_30s_countdown(self):
        room, _, token = self.store.create_room("Alice")
        self.store.exit(token, now=50)
        self.assertEqual(room.empty_since, 50)
        self.assertEqual(self.store.cleanup(now=50 + EMPTY_ROOM_TTL), [room.code])

    def test_away_member_can_still_exit(self):
        room, _, _ = self.store.create_room("Alice")
        _, bob, bob_token = self.store.join_room(room.code, "Bob")
        self.store.drop(bob_token, now=0)
        self.store.exit(bob_token, now=1)
        self.assertNotIn(bob.id, room.members)

    def test_drop_keeps_member_but_exit_does_not(self):
        room, _, _ = self.store.create_room("Alice")
        _, bob, bob_token = self.store.join_room(room.code, "Bob")
        _, cat, cat_token = self.store.join_room(room.code, "Cat")
        self.store.drop(bob_token, now=0)
        self.store.exit(cat_token, now=0)
        self.assertIn(bob.id, room.members)
        self.assertNotIn(cat.id, room.members)


class EmptyRooms(RoomTestCase):
    def test_room_deleted_30s_after_everyone_drops(self):
        room, _, token = self.store.create_room("Alice")
        self.store.drop(token, now=100)
        self.assertEqual(self.store.cleanup(now=100 + EMPTY_ROOM_TTL - 1), [])
        self.assertEqual(self.store.cleanup(now=100 + EMPTY_ROOM_TTL), [room.code])
        self.assertRoomError("ROOM_NOT_FOUND", self.store.get_room, room.code)
        self.assertRoomError("UNKNOWN_TOKEN", self.store.rejoin, token)

    def test_coming_back_within_30s_saves_the_room_and_makes_you_host(self):
        room, alice, alice_token = self.store.create_room("Alice")
        _, bob, bob_token = self.store.join_room(room.code, "Bob")
        self.store.drop(alice_token, now=100)
        self.store.drop(bob_token, now=101)
        self.store.rejoin(alice_token)
        self.assertEqual(self.store.cleanup(now=200), [])
        self.assertEqual(room.host, alice.id)
        self.assertIsNone(room.empty_since)

    def test_other_rooms_untouched_by_cleanup(self):
        busy, _, _ = self.store.create_room("Alice")
        empty, _, token = self.store.create_room("Bob")
        self.store.drop(token, now=0)
        self.store.cleanup(now=EMPTY_ROOM_TTL)
        self.assertIs(self.store.get_room(busy.code), busy)


if __name__ == "__main__":
    unittest.main()
