from __future__ import annotations

import random
import unittest

from narde.ai import (
    ExpectiminimaxAgent, MCTSAgent, PrunedExpectiminimaxAgent, RandomAgent, SearchCancelled, make_agent,
)
from narde.ai.expectiminimax import ROLLS_BY_PROB
from narde.engine import ALL_ROLLS, WHITE, initial_state, legal_turns
from narde.evaluation import evaluate
from narde.experiments.arena import run_match
from tests.helpers import make_state, random_position


def brute_force_expectiminimax(state, dice, depth, root):
    def value(s, d):
        if s.is_terminal():
            return 1.0 if s.winner() == root else -1.0
        if d == 0:
            return evaluate(s, root)
        return sum(p * decision(s, (d1, d2), d) for d1, d2, p in ALL_ROLLS)

    def decision(s, roll, d):
        vals = [value(t.result, d - 1) for t in legal_turns(s, *roll)]
        return max(vals) if s.to_move == root else min(vals)

    return decision(state, dice, depth)


class ExpectiminimaxTests(unittest.TestCase):
    def test_roll_probabilities(self):
        self.assertEqual(len(ROLLS_BY_PROB), 21)
        self.assertAlmostEqual(sum(p for *_, p in ROLLS_BY_PROB), 1.0)

    def test_matches_brute_force(self):
        for seed in range(4):
            s = random_position(25 + 7 * seed, seed)
            dice = (random.Random(seed).randint(1, 6), random.Random(seed + 9).randint(1, 6))
            for depth in (1, 2):
                res = ExpectiminimaxAgent(depth).choose(s, dice)
                self.assertAlmostEqual(res.value, brute_force_expectiminimax(s, dice, depth, s.to_move), places=12)

    def test_pruning_preserves_value(self):
        rng = random.Random(42)
        for seed in range(12):
            s = random_position(rng.randint(5, 120), 100 + seed)
            if s.is_terminal():
                continue
            dice = (rng.randint(1, 6), rng.randint(1, 6))
            for depth in (1, 2):
                plain = ExpectiminimaxAgent(depth).choose(s, dice)
                for ordering in (True, False):
                    pruned = PrunedExpectiminimaxAgent(depth, move_ordering=ordering).choose(s, dice)
                    self.assertAlmostEqual(plain.value, pruned.value, places=12, msg=(seed, depth, ordering))
                    self.assertLessEqual(pruned.stats["nodes"], plain.stats["nodes"])
                    best = {c.turn.result.key(): c.value for c in plain.candidates}
                    self.assertAlmostEqual(best[pruned.turn.result.key()], plain.value, places=12)

    def test_pruning_preserves_value_depth3(self):
        s = random_position(30, 1)
        plain = ExpectiminimaxAgent(3).choose(s, (5, 2))
        pruned = PrunedExpectiminimaxAgent(3).choose(s, (5, 2))
        self.assertGreater(plain.stats["legal_turns"], 1)
        self.assertAlmostEqual(plain.value, pruned.value, places=12)
        self.assertLess(pruned.stats["nodes"], plain.stats["nodes"])

    def test_pruned_bounds_are_valid(self):
        s = random_position(30, 8)
        plain = {c.turn.result.key(): c.value for c in ExpectiminimaxAgent(2).choose(s, (5, 3)).candidates}
        for c in PrunedExpectiminimaxAgent(2).choose(s, (5, 3)).candidates:
            exact = plain[c.turn.result.key()]
            if c.bound == "exact":
                self.assertAlmostEqual(c.value, exact, places=12)
            else:
                self.assertGreaterEqual(c.value + 1e-12, exact)

    def test_finds_winning_move(self):
        s = make_state({18: 1, 19: 1}, {0: 15})
        for agent in (ExpectiminimaxAgent(2), PrunedExpectiminimaxAgent(2), MCTSAgent(60)):
            res = agent.choose(s, (6, 5), seed=1)
            self.assertTrue(res.turn.result.is_terminal(), agent.name)
            self.assertEqual(res.turn.result.winner(), WHITE)

    def test_counts_and_tree(self):
        s = random_position(20, 2)
        res = PrunedExpectiminimaxAgent(2).choose(s, (4, 2))
        st = res.stats
        self.assertEqual(st["nodes"], st["max_nodes"] + st["min_nodes"] + st["chance_nodes"]
                         + st["leaf_nodes"] + st["terminal_nodes"])
        self.assertEqual(len(res.tree["children"]), st["legal_turns"])
        for child in res.tree["children"]:
            self.assertEqual(len(child["rolls"]), 21)

    def test_search_does_not_mutate_state(self):
        s = random_position(40, 4)
        snapshot = (s.board, s.off, s.to_move, s.turns_taken)
        ExpectiminimaxAgent(2).choose(s, (3, 3))
        MCTSAgent(30).choose(s, (3, 3), seed=0)
        self.assertEqual((s.board, s.off, s.to_move, s.turns_taken), snapshot)

    def test_cancellation(self):
        s = random_position(40, 4)
        calls = {"n": 0}

        def stop():
            calls["n"] += 1
            return calls["n"] > 2

        with self.assertRaises(SearchCancelled):
            ExpectiminimaxAgent(3).choose(s, (6, 5), should_stop=stop)


class MCTSTests(unittest.TestCase):
    def test_returns_legal_move_and_counts(self):
        s = random_position(30, 6)
        res = MCTSAgent(120).choose(s, (6, 2), seed=3)
        legal = {t.result.key() for t in legal_turns(s, 6, 2)}
        self.assertIn(res.turn.result.key(), legal)
        self.assertEqual(res.stats["simulations"], 120)
        self.assertEqual(sum(c.visits for c in res.candidates), 120)
        self.assertEqual(max(c.visits for c in res.candidates), next(c.visits for c in res.candidates if c.chosen))

    def test_deterministic_with_seed(self):
        s = random_position(30, 6)
        a = MCTSAgent(80).choose(s, (4, 1), seed=11)
        b = MCTSAgent(80).choose(s, (4, 1), seed=11)
        self.assertEqual(a.turn.label(), b.turn.label())
        self.assertEqual([c.visits for c in a.candidates], [c.visits for c in b.candidates])

    def test_playout_cutoff(self):
        s = random_position(10, 1)
        res = MCTSAgent(40, playout_limit=5).choose(s, (3, 2), seed=0)
        self.assertEqual(res.stats["cutoff_playouts"] + res.stats["terminal_playouts"] + res.stats["terminal_in_tree"], 40)
        self.assertGreater(res.stats["cutoff_playouts"], 0)

    def test_win_rates_in_range(self):
        s = random_position(50, 9)
        res = MCTSAgent(100).choose(s, (5, 5), seed=2)
        for c in res.candidates:
            if c.visits:
                self.assertGreaterEqual(c.win_probability, 0.0)
                self.assertLessEqual(c.win_probability, 1.0)


class StrengthTests(unittest.TestCase):
    def test_search_beats_random(self):
        res = run_match({"algorithm": "expectiminimax_pruned", "depth": 1}, {"algorithm": "random"},
                        games=6, seed=5, measure_pruning=False)
        self.assertGreaterEqual(res["agents"][0]["wins"], 5)

    def test_factory(self):
        self.assertIsInstance(make_agent({"algorithm": "random"}), RandomAgent)
        self.assertEqual(make_agent({"algorithm": "expectiminimax", "depth": 99}).depth, 4)
        with self.assertRaises(ValueError):
            make_agent({"algorithm": "nope"})

    def test_initial_position_all_agents(self):
        s = initial_state()
        for spec in ({"algorithm": "expectiminimax", "depth": 2}, {"algorithm": "expectiminimax_pruned", "depth": 2},
                     {"algorithm": "mcts", "simulations": 20}, {"algorithm": "random"}):
            res = make_agent(spec).choose(s, (6, 6), seed=0)
            self.assertEqual(res.turn.result.checkers_on(6, WHITE), 2)


if __name__ == "__main__":
    unittest.main()
