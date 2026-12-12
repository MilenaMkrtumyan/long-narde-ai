from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Callable, Optional

from ..ai import describe, make_agent
from ..ai.base import StopFn
from ..engine import BLACK, WHITE, GameState, initial_state
from .stats import pruning_efficiency, summary, wilson_interval

MAX_PLIES = 1500


@dataclass
class AgentTally:
    name: str
    spec: dict
    wins: int = 0
    points: int = 0
    mars_wins: int = 0
    times_ms: list = field(default_factory=list)
    work: list = field(default_factory=list)
    shadow_plain: int = 0
    shadow_pruned: int = 0
    shadow_positions: int = 0
    shadow_value_mismatch: int = 0
    shadow_time_plain: float = 0.0
    shadow_time_pruned: float = 0.0

    def to_dict(self, games: int) -> dict:
        lo, hi = wilson_interval(self.wins, games)
        d = {
            "name": self.name, "spec": self.spec, "wins": self.wins,
            "win_rate": self.wins / games if games else None,
            "win_rate_ci95": [lo, hi], "points": self.points, "mars_wins": self.mars_wins,
            "time_ms": summary(self.times_ms), "work": summary(self.work),
            "moves": len(self.times_ms),
        }
        if self.shadow_positions:
            d["pruning"] = {
                "positions": self.shadow_positions,
                "nodes_plain": self.shadow_plain,
                "nodes_pruned": self.shadow_pruned,
                "efficiency_percent": pruning_efficiency(self.shadow_plain, self.shadow_pruned),
                "value_mismatches": self.shadow_value_mismatch,
                "time_plain_ms": self.shadow_time_plain,
                "time_pruned_ms": self.shadow_time_pruned,
            }
        return d


def _dice_stream(seed: int):
    rng = random.Random(seed)
    while True:
        yield (rng.randint(1, 6), rng.randint(1, 6))


def play_game(spec_white: dict, spec_black: dict, dice_seed: int, ai_seed: int,
              tallies: tuple[AgentTally, AgentTally], measure_pruning: bool = False,
              should_stop: Optional[StopFn] = None,
              on_ply: Optional[Callable[[int], None]] = None) -> dict:
    agents = (make_agent(spec_white, record_tree=False), make_agent(spec_black, record_tree=False))
    specs = (spec_white, spec_black)
    dice = _dice_stream(dice_seed)
    s: GameState = initial_state(WHITE)
    plies = 0
    while not s.is_terminal() and plies < MAX_PLIES:
        roll = next(dice)
        p = s.to_move
        res = agents[p].choose(s, roll, should_stop=should_stop, seed=ai_seed * 100_003 + plies)
        tallies[p].times_ms.append(res.time_ms)
        tallies[p].work.append(res.work)
        if measure_pruning and specs[p]["algorithm"] in ("expectiminimax", "expectiminimax_pruned") \
                and specs[p].get("depth", 2) >= 2:
            _shadow(tallies[p], specs[p], s, roll, res, should_stop)
        s = res.turn.result
        plies += 1
        if on_ply is not None:
            on_ply(plies)
    winner = s.winner()
    pts = s.win_points()
    if winner is not None:
        tallies[winner].wins += 1
        tallies[winner].points += pts
        if pts == 2:
            tallies[winner].mars_wins += 1
    return {"winner": winner, "plies": plies, "points": pts, "off": list(s.off)}


def _shadow(t: AgentTally, spec: dict, state, roll, res, should_stop) -> None:
    other_algo = "expectiminimax" if spec["algorithm"] == "expectiminimax_pruned" else "expectiminimax_pruned"
    other_spec = dict(spec, algorithm=other_algo)
    other = make_agent(other_spec, record_tree=False).choose(state, roll, should_stop=should_stop)
    plain, pruned = (other, res) if other_algo == "expectiminimax" else (res, other)
    t.shadow_positions += 1
    t.shadow_plain += plain.stats["nodes"]
    t.shadow_pruned += pruned.stats["nodes"]
    t.shadow_time_plain += plain.time_ms
    t.shadow_time_pruned += pruned.time_ms
    if abs(plain.value - pruned.value) > 1e-9:
        t.shadow_value_mismatch += 1


def run_match(spec_a: dict, spec_b: dict, games: int, seed: int = 1,
              measure_pruning: bool = True,
              progress: Optional[Callable[[float, str], None]] = None,
              should_stop: Optional[StopFn] = None,
              on_game: Optional[Callable[[dict], None]] = None) -> dict:
    if games < 1:
        raise ValueError("games must be >= 1")
    a = AgentTally(describe(spec_a) + " [A]", spec_a)
    b = AgentTally(describe(spec_b) + " [B]", spec_b)
    records = []
    for g in range(games):
        pair = g // 2
        dice_seed = seed * 1_000_003 + pair
        a_white = g % 2 == 0
        white, black = (a, b) if a_white else (b, a)
        gi = g

        def on_ply(plies: int, gi=gi) -> None:
            if progress is not None:
                progress(gi / games, f"game {gi + 1}/{games}, turn {plies}")

        rec = play_game(white.spec, black.spec, dice_seed, seed * 7 + g, (white, black),
                        measure_pruning=measure_pruning, should_stop=should_stop, on_ply=on_ply)
        winner_tally = None if rec["winner"] is None else (white if rec["winner"] == WHITE else black)
        rec.update({
            "game": g + 1, "pair": pair + 1, "dice_seed": dice_seed,
            "white": white.name, "black": black.name,
            "winner_name": winner_tally.name if winner_tally else "none (move limit)",
            "winner_is": "A" if winner_tally is a else ("B" if winner_tally is b else None),
        })
        records.append(rec)
        if on_game is not None:
            on_game(rec)
        if progress is not None:
            progress((g + 1) / games, f"finished game {g + 1}/{games}")
    plies = [r["plies"] for r in records]
    return {
        "games": games,
        "seed": seed,
        "agents": [a.to_dict(games), b.to_dict(games)],
        "records": records,
        "game_length": summary(plies),
        "draws_or_unfinished": sum(1 for r in records if r["winner"] is None),
        "controls": [
            "Games are played in pairs with the same dice sequence; colours (and the first move) swap within each pair.",
            "Every move is timed from receiving the board and roll until a move is returned.",
            "Work is counted in hardware-independent units: search nodes (expectiminimax) or simulations (MCTS).",
        ],
    }
