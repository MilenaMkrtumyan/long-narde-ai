from __future__ import annotations

import json
import time
import unittest
import urllib.request

from narde.engine import legal_turns
from narde.experiments.arena import run_match
from narde.experiments.benchmark import run_benchmark
from narde.experiments.compare import compare_algorithms
from narde.experiments.positions import PHASES, build_test_suite, generate_position
from narde.experiments.stats import pruning_efficiency, summary, wilson_interval
from narde.server.app import start_background


class ExperimentTests(unittest.TestCase):
    def test_suite_is_reproducible_and_large_enough(self):
        a = build_test_suite()
        b = build_test_suite()
        self.assertGreaterEqual(len(a), 30)
        self.assertEqual([i.state.key() for i in a], [i.state.key() for i in b])
        self.assertEqual({i.phase for i in a}, set(PHASES))
        for inst in a:
            self.assertFalse(inst.state.is_terminal())
            self.assertTrue(legal_turns(inst.state, *inst.dice))

    def test_stats(self):
        self.assertEqual(pruning_efficiency(200, 50), 75.0)
        self.assertIsNone(pruning_efficiency(0, 0))
        lo, hi = wilson_interval(5, 10)
        self.assertLess(lo, 0.5)
        self.assertGreater(hi, 0.5)
        self.assertEqual(summary([1, 2, 3])["mean"], 2)

    def test_compare_same_inputs(self):
        state, dice = generate_position("middlegame", 3)
        out = compare_algorithms(state, dice, [
            {"algorithm": "expectiminimax", "depth": 2},
            {"algorithm": "expectiminimax_pruned", "depth": 2},
            {"algorithm": "mcts", "simulations": 40},
        ], seed=1)
        self.assertEqual(len(out["results"]), 3)
        self.assertTrue(out["pruning_efficiency"]["same_value"])
        self.assertGreaterEqual(out["pruning_efficiency"]["efficiency_percent"], 0)
        self.assertGreaterEqual(len(out["explanations"]), 3)

    def test_arena_pairs_and_pruning(self):
        res = run_match({"algorithm": "expectiminimax", "depth": 2}, {"algorithm": "expectiminimax_pruned", "depth": 1},
                        games=2, seed=3, measure_pruning=True)
        recs = res["records"]
        self.assertEqual(recs[0]["dice_seed"], recs[1]["dice_seed"])
        self.assertNotEqual(recs[0]["white"], recs[1]["white"])
        self.assertEqual(sum(a["wins"] for a in res["agents"]) + res["draws_or_unfinished"], 2)
        pr = res["agents"][0]["pruning"]
        self.assertEqual(pr["value_mismatches"], 0)
        self.assertGreater(pr["nodes_plain"], pr["nodes_pruned"])

    def test_benchmark_small(self):
        res = run_benchmark([{"algorithm": "expectiminimax", "depth": 1},
                             {"algorithm": "expectiminimax_pruned", "depth": 1},
                             {"algorithm": "mcts", "simulations": 10, "playout_limit": 4}],
                            per_phase=1, reference_depth=1)
        self.assertEqual(len(res["rows"]), 9)
        ref_name = res["algorithms"][0]
        self.assertEqual(res["summary"]["by_algorithm"][ref_name]["matches_reference"], 1.0)


class OpeningRollTests(unittest.TestCase):
    def test_higher_die_starts_and_dice_are_random(self):
        from narde.server.session import GameSession, PlayerSpec
        humans = (PlayerSpec("human"), PlayerSpec("human"))
        starters, rolls = set(), set()
        for i in range(60):
            g = GameSession(str(i), humans)
            w, b = g.opening_roll
            self.assertNotEqual(w, b)
            self.assertTrue(all(x == y for x, y in g.opening_ties))
            self.assertEqual(g.state.to_move, 0 if w > b else 1)
            starters.add(g.state.to_move)
            rolls.add(g.roll())
        self.assertEqual(starters, {0, 1})
        self.assertGreater(len(rolls), 10)
        a, b = GameSession("a", humans, seed=7), GameSession("b", humans, seed=7)
        self.assertEqual((a.opening_roll, a.roll()), (b.opening_roll, b.roll()))


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd, cls.app, cls.url = start_background()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.app.jobs.shutdown()

    def call(self, path, body=None):
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(self.url + path, data=data, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def wait(self, job_id):
        for _ in range(400):
            _, j = self.call(f"/api/job/{job_id}")
            if j["status"] in ("done", "error", "cancelled"):
                return j
            time.sleep(0.05)
        self.fail("job did not finish")

    def test_static_index(self):
        with urllib.request.urlopen(self.url + "/", timeout=10) as r:
            self.assertIn(b"Long Narde AI", r.read())

    def test_human_vs_ai_flow(self):
        code, g = self.call("/api/game/new", {"white": {"kind": "human"}, "black": {"kind": "human"}, "seed": 4})
        self.assertEqual(code, 200)
        gid = g["id"]
        _, g = self.call(f"/api/game/{gid}/roll", {})
        self.assertIsNotNone(g["dice"])
        board_before = g["display_board"]
        _, g = self.call(f"/api/game/{gid}/step", g["legal_steps"][0])
        self.assertEqual(len(g["steps_played"]), 1)
        _, g = self.call(f"/api/game/{gid}/undo", {})
        self.assertEqual(g["steps_played"], [])
        self.assertEqual(g["display_board"], board_before)
        _, g = self.call(f"/api/game/{gid}/step", g["legal_steps"][0])
        _, g = self.call(f"/api/game/{gid}/reset_turn", {})
        self.assertEqual(g["steps_played"], [])
        while not g["can_confirm"]:
            _, g = self.call(f"/api/game/{gid}/step", g["legal_steps"][0])
        mover = g["state"]["to_move"]
        _, g = self.call(f"/api/game/{gid}/confirm", {})
        self.assertNotEqual(g["state"]["to_move"], mover)
        code, err = self.call(f"/api/game/{gid}/step", {"src": 0, "dst": 23, "die": 6})
        self.assertEqual(code, 400)
        self.assertIn("error", err)

    def test_ai_move_job(self):
        _, g = self.call("/api/game/new", {"white": {"kind": "ai", "spec": {"algorithm": "expectiminimax_pruned", "depth": 1}},
                                           "black": {"kind": "human"}, "seed": 1})
        gid = g["id"]
        if g["state"]["to_move"] != 0:
            _, g = self.call(f"/api/game/{gid}/roll", {})
            while not g["can_confirm"]:
                _, g = self.call(f"/api/game/{gid}/step", g["legal_steps"][0])
            self.call(f"/api/game/{gid}/confirm", {})
        _, j = self.call(f"/api/game/{gid}/ai", {})
        job = self.wait(j["job"])
        self.assertEqual(job["status"], "done")
        self.assertIn("candidates", job["result"])
        _, g = self.call(f"/api/game/{gid}")
        self.assertEqual(g["state"]["to_move"], 1)

    def test_compare_endpoint(self):
        _, pos = self.call("/api/position/random", {"phase": "endgame", "seed": 2})
        _, j = self.call("/api/compare", {"state": pos["state"], "dice": pos["dice"],
                                          "specs": [{"algorithm": "expectiminimax", "depth": 1},
                                                    {"algorithm": "mcts", "simulations": 15}]})
        job = self.wait(j["job"])
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual(len(job["result"]["results"]), 2)

    def test_bad_input(self):
        code, _ = self.call("/api/compare", {"state": {"board": [0] * 24, "off": [0, 0], "to_move": 0, "turns_taken": [0, 0]},
                                             "dice": [1, 2], "specs": []})
        self.assertEqual(code, 400)
        code, _ = self.call("/api/game/zzz")
        self.assertEqual(code, 404)


if __name__ == "__main__":
    unittest.main()
