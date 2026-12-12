from __future__ import annotations

import random
import unittest

from narde.engine import (
    ALL_ROLLS, BLACK, NUM_CHECKERS, WHITE, GameState, Step, TurnBuilder, apply_turn,
    initial_state, legal_turns, to_abs, to_rel, validate_state,
)
from tests.helpers import make_state, random_position


def finals(turns):
    return {t.result.key() for t in turns}


def rel_board(state: GameState, player: int) -> dict[int, int]:
    out = {}
    for a in range(24):
        n = state.checkers_on(a, player)
        if n:
            out[to_rel(player, a)] = n
    return out


class SetupTests(unittest.TestCase):
    def test_initial_position(self):
        s = initial_state()
        self.assertEqual(s.board[0], 15)
        self.assertEqual(s.board[12], -15)
        self.assertEqual(sum(1 for v in s.board if v), 2)
        validate_state(s)
        self.assertEqual(s.pip_count(WHITE), 15 * 24)
        self.assertEqual(s.pip_count(BLACK), 15 * 24)

    def test_rolls_distribution(self):
        self.assertEqual(len(ALL_ROLLS), 21)
        self.assertAlmostEqual(sum(p for *_, p in ALL_ROLLS), 1.0)

    def test_frames_roundtrip(self):
        for p in (WHITE, BLACK):
            for r in range(24):
                self.assertEqual(to_rel(p, to_abs(p, r)), r)
        self.assertEqual(to_abs(BLACK, 0), 12)
        self.assertEqual(to_abs(BLACK, 12), 0)


class FirstTurnTests(unittest.TestCase):
    def test_six_six_moves_two_from_head(self):
        turns = legal_turns(initial_state(), 6, 6)
        self.assertEqual(len(turns), 1)
        self.assertEqual(rel_board(turns[0].result, WHITE), {0: 13, 6: 2})

    def test_four_four_moves_two_from_head(self):
        turns = legal_turns(initial_state(), 4, 4)
        self.assertEqual(len(turns), 1)
        self.assertEqual(rel_board(turns[0].result, WHITE), {0: 13, 8: 2})

    def test_three_three_moves_two_from_head(self):
        boards = sorted(sorted(rel_board(t.result, WHITE).items()) for t in legal_turns(initial_state(), 3, 3))
        self.assertEqual(boards, [[(0, 13), (3, 1), (9, 1)], [(0, 13), (6, 2)]])

    def test_five_five_single_checker(self):
        turns = legal_turns(initial_state(), 5, 5)
        self.assertEqual(len(turns), 1)
        self.assertEqual(rel_board(turns[0].result, WHITE), {0: 14, 20: 1})

    def test_exception_not_on_later_turns(self):
        s = make_state({0: 14, 10: 1}, {0: 15}, turns_taken=(1, 1))
        for t in legal_turns(s, 6, 6):
            self.assertGreaterEqual(t.result.checkers_on(0, WHITE), 13)
            heads_left = 14 - t.result.checkers_on(0, WHITE)
            self.assertLessEqual(heads_left, 1)

    def test_black_first_turn_exception(self):
        s = legal_turns(initial_state(), 2, 1)[0].result
        self.assertEqual(s.to_move, BLACK)
        turns = legal_turns(s, 6, 6)
        self.assertTrue(any(rel_board(t.result, BLACK).get(0) == 13 for t in turns))


class MovementTests(unittest.TestCase):
    def test_one_checker_from_head_per_turn(self):
        s = initial_state()
        for d1, d2, _ in ALL_ROLLS:
            if d1 == d2 and d1 in (3, 4, 6):
                continue
            for t in legal_turns(s, d1, d2):
                self.assertEqual(t.result.checkers_on(0, WHITE), 14, (d1, d2, t.label()))

    def test_single_opponent_checker_blocks_point(self):
        s = make_state({0: 14, 2: 1}, {0: 14, to_rel(BLACK, to_abs(WHITE, 5)): 1})
        for t in legal_turns(s, 3, 1):
            self.assertEqual(t.result.checkers_on(to_abs(WHITE, 5), WHITE), 0)

    def test_doubles_play_four_times(self):
        s = make_state({0: 11, 1: 1, 2: 1, 3: 1, 4: 1}, {0: 15})
        for t in legal_turns(s, 1, 1):
            self.assertEqual(len(t.steps), 4)

    def test_both_directions_anticlockwise(self):
        s = initial_state()
        t = legal_turns(s, 2, 1)[0]
        self.assertEqual(t.result.board[3], 1)
        s2 = legal_turns(t.result, 2, 1)[0].result
        self.assertEqual(s2.board[15], -1)

    def test_pass_when_no_move(self):
        black = {to_rel(BLACK, a): 1 for a in range(1, 7)}
        black[0] = 9
        s = make_state({0: 15}, black)
        turns = legal_turns(s, 3, 4)
        self.assertEqual(len(turns), 1)
        self.assertEqual(turns[0].steps, ())
        self.assertEqual(turns[0].result.to_move, BLACK)
        self.assertEqual(turns[0].result.turns_taken, (2, 1))


class MandatoryDiceTests(unittest.TestCase):
    def test_must_use_both_dice_when_possible(self):
        s = random_position(30, 5)
        for d1, d2, _ in ALL_ROLLS:
            turns = legal_turns(s, d1, d2)
            lengths = {len(t.steps) for t in turns}
            self.assertEqual(len(lengths), 1, "all legal turns use the same number of dice")

    def test_larger_die_rule(self):
        s = make_state({0: 15}, {0: 14, to_rel(BLACK, 11): 1})
        turns = legal_turns(s, 6, 5)
        self.assertEqual(len(turns), 1)
        self.assertEqual(rel_board(turns[0].result, WHITE), {0: 14, 6: 1})
        b = TurnBuilder.start(s, 6, 5)
        self.assertEqual([st.die for st in b.legal_steps()], [6])

    def test_smaller_die_when_larger_impossible(self):
        s = make_state({0: 15}, {0: 13, to_rel(BLACK, 6): 1, to_rel(BLACK, 11): 1})
        turns = legal_turns(s, 6, 5)
        self.assertEqual(len(turns), 1)
        self.assertEqual(rel_board(turns[0].result, WHITE), {0: 14, 5: 1})


class SixBlockTests(unittest.TestCase):
    WHITE_POS = {0: 10, 1: 1, 2: 1, 3: 2, 4: 1}

    def test_block_forbidden_without_opponent_ahead(self):
        s = make_state(self.WHITE_POS, {0: 15})
        for t in legal_turns(s, 2, 6):
            rb = rel_board(t.result, WHITE)
            self.assertFalse(all(rb.get(i) for i in range(6)), t.label())

    def test_block_allowed_with_opponent_checker_ahead(self):
        s = make_state(self.WHITE_POS, {0: 14, 20: 1})
        self.assertTrue(any(all(rel_board(t.result, WHITE).get(i) for i in range(6))
                            for t in legal_turns(s, 2, 6)))

    def test_block_across_the_board_edge(self):
        s = make_state({0: 9, 1: 1, 21: 2, 22: 1, 23: 1, 19: 1}, {0: 15})
        for t in legal_turns(s, 1, 1):
            rb = rel_board(t.result, WHITE)
            self.assertFalse(all(rb.get(i) for i in (21, 22, 23, 0, 1, 2)), t.label())


class BearOffTests(unittest.TestCase):
    def test_exact_bear_off(self):
        s = make_state({18: 5, 20: 5, 23: 5}, {0: 15}, off=(0, 0))
        turns = legal_turns(s, 6, 1)
        self.assertTrue(any(t.result.off[WHITE] == 2 for t in turns))

    def test_higher_die_only_from_rearmost(self):
        s = make_state({20: 2, 23: 3}, {0: 15})
        b = TurnBuilder.start(s, 6, 6)
        srcs = {to_rel(WHITE, st.src) for st in b.legal_steps()}
        self.assertEqual(srcs, {20})

    def test_no_bear_off_with_checker_outside_home(self):
        s = make_state({17: 1, 23: 4}, {0: 15})
        b = TurnBuilder.start(s, 6, 6)
        self.assertTrue(all(st.dst is not None for st in b.legal_steps()))
        best = max(t.result.off[WHITE] for t in legal_turns(s, 6, 6))
        self.assertEqual(best, 13 - 0 + 0)

    def test_win_and_mars(self):
        s = make_state({23: 1}, {0: 15})
        turns = legal_turns(s, 2, 1)
        end = turns[0].result
        self.assertTrue(end.is_terminal())
        self.assertEqual(end.winner(), WHITE)
        self.assertEqual(end.win_points(), 2)
        s2 = make_state({23: 1}, {20: 14})
        self.assertEqual(legal_turns(s2, 2, 1)[0].result.win_points(), 1)
        self.assertEqual(legal_turns(end, 3, 3), [])


class ConsistencyTests(unittest.TestCase):
    def test_builder_matches_generator(self):
        rng = random.Random(7)
        for seed in range(25):
            s = random_position(rng.randint(0, 90), seed)
            if s.is_terminal():
                continue
            d1, d2 = rng.randint(1, 6), rng.randint(1, 6)
            expected = finals(legal_turns(s, d1, d2))
            got = set()

            def walk(b: TurnBuilder):
                if b.is_complete():
                    got.add(b.finish().key())
                    return
                steps = b.legal_steps()
                self.assertTrue(steps, "builder dead end")
                for st in steps:
                    walk(b.apply(st))

            walk(TurnBuilder.start(s, d1, d2))
            self.assertEqual(got, expected, (seed, d1, d2))

    def test_apply_turn_validates(self):
        s = initial_state()
        self.assertEqual(apply_turn(s, [Step(0, 6, 6), Step(6, 11, 5)], 6, 5).board[11], 1)
        with self.assertRaises(ValueError):
            apply_turn(s, [Step(0, 6, 6), Step(0, 5, 5)], 6, 5)
        with self.assertRaises(ValueError):
            apply_turn(s, [Step(0, 6, 6)], 6, 5)

    def test_random_games_keep_invariants(self):
        rng = random.Random(11)
        for _ in range(10):
            s = initial_state()
            plies = 0
            while not s.is_terminal():
                before = s
                turns = legal_turns(s, rng.randint(1, 6), rng.randint(1, 6))
                s = rng.choice(turns).result
                validate_state(s)
                self.assertEqual(before.board, before.board)
                self.assertNotEqual(s.to_move, before.to_move)
                plies += 1
                self.assertLess(plies, 2000)
            self.assertIn(s.winner(), (WHITE, BLACK))
            self.assertIn(s.off[s.winner()], (NUM_CHECKERS,))

    def test_state_immutable(self):
        s = initial_state()
        with self.assertRaises(Exception):
            s.board = ()


if __name__ == "__main__":
    unittest.main()
