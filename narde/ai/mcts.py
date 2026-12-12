from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass, field
from typing import Optional

from ..engine import GameState, Turn, legal_turns
from ..evaluation import DEFAULT_WEIGHTS, EvalWeights, evaluate, win_probability
from .base import Candidate, ProgressFn, SearchCancelled, SearchResult, StopFn


def sample_roll(rng: random.Random) -> tuple[int, int]:
    a, b = rng.randint(1, 6), rng.randint(1, 6)
    return (a, b) if a >= b else (b, a)


@dataclass(eq=False)
class _ChanceNode:
    state: GameState
    turn: Turn
    parent: "_DecisionNode"
    children: dict = field(default_factory=dict)
    visits: int = 0
    reward: float = 0.0


@dataclass(eq=False)
class _DecisionNode:
    state: GameState
    dice: tuple[int, int]
    parent: Optional[_ChanceNode]
    untried: list[Turn]
    children: list[_ChanceNode] = field(default_factory=list)
    visits: int = 0
    reward: float = 0.0
    depth: int = 0


class MCTSAgent:
    name = "Monte Carlo Tree Search"

    def __init__(self, simulations: int = 400, exploration: float = math.sqrt(2),
                 playout_limit: int = 0, weights: EvalWeights = DEFAULT_WEIGHTS,
                 record_tree: bool = True, time_limit_s: Optional[float] = None) -> None:
        if simulations < 1:
            raise ValueError("simulations must be >= 1")
        self.simulations = simulations
        self.exploration = exploration
        self.playout_limit = playout_limit
        self.weights = weights
        self.record_tree = record_tree
        self.time_limit_s = time_limit_s

    def config(self) -> dict:
        return {
            "algorithm": "mcts",
            "simulations": self.simulations,
            "exploration": round(self.exploration, 4),
            "playout_limit": self.playout_limit,
        }

    def _ucb_child(self, node: _DecisionNode, root_player: int) -> _ChanceNode:
        log_n = math.log(node.visits)
        mine = node.state.to_move == root_player
        best, best_score = node.children[0], -math.inf
        c = self.exploration
        for ch in node.children:
            q = ch.reward / ch.visits
            if not mine:
                q = 1.0 - q
            score = q + c * math.sqrt(log_n / ch.visits)
            if score > best_score:
                best, best_score = ch, score
        return best

    def _playout(self, state: GameState, root_player: int, rng: random.Random,
                 dice: Optional[tuple[int, int]], stats: dict) -> float:
        plies = 0
        s = state
        while not s.is_terminal():
            if self.playout_limit and plies >= self.playout_limit:
                stats["cutoff_playouts"] += 1
                stats["playout_plies"] += plies
                return win_probability(evaluate(s, root_player, self.weights))
            roll = dice if dice is not None else sample_roll(rng)
            dice = None
            s = rng.choice(legal_turns(s, *roll)).result
            plies += 1
        stats["terminal_playouts"] += 1
        stats["playout_plies"] += plies
        return 1.0 if s.winner() == root_player else 0.0

    def choose(self, state: GameState, dice: tuple[int, int],
               progress: Optional[ProgressFn] = None, should_stop: Optional[StopFn] = None,
               seed: Optional[int] = None) -> SearchResult:
        t0 = time.perf_counter()
        rng = random.Random(seed)
        root_player = state.to_move
        root_turns = legal_turns(state, *dice)
        root = _DecisionNode(state, dice, None, list(root_turns))
        rng.shuffle(root.untried)
        stats = {"simulations": 0, "tree_nodes": 1, "max_tree_depth": 0,
                 "terminal_playouts": 0, "cutoff_playouts": 0, "playout_plies": 0,
                 "terminal_in_tree": 0}
        report_every = max(1, self.simulations // 50)

        for it in range(self.simulations):
            if should_stop is not None and (it & 15) == 0 and should_stop():
                raise SearchCancelled()
            if self.time_limit_s is not None and time.perf_counter() - t0 > self.time_limit_s:
                break
            path: list = [root]
            node = root
            reward: Optional[float] = None
            while True:
                if node.untried:
                    t = node.untried.pop()
                    child = _ChanceNode(t.result, t, node)
                    node.children.append(child)
                    stats["tree_nodes"] += 1
                    path.append(child)
                    leaf_state, leaf_dice = child.state, None
                    break
                chance = self._ucb_child(node, root_player)
                path.append(chance)
                if chance.state.is_terminal():
                    stats["terminal_in_tree"] += 1
                    reward = 1.0 if chance.state.winner() == root_player else 0.0
                    leaf_state, leaf_dice = chance.state, None
                    break
                roll = sample_roll(rng)
                nxt = chance.children.get(roll)
                if nxt is None:
                    turns = legal_turns(chance.state, *roll)
                    nxt = _DecisionNode(chance.state, roll, chance, list(turns), depth=node.depth + 1)
                    rng.shuffle(nxt.untried)
                    chance.children[roll] = nxt
                    stats["tree_nodes"] += 1
                    path.append(nxt)
                    if nxt.depth > stats["max_tree_depth"]:
                        stats["max_tree_depth"] = nxt.depth
                    leaf_state, leaf_dice = nxt.state, roll
                    break
                node = nxt
                path.append(node)
            if reward is None:
                reward = self._playout(leaf_state, root_player, rng, leaf_dice, stats)
            for n in path:
                n.visits += 1
                n.reward += reward
            stats["simulations"] += 1
            if progress is not None and (it + 1) % report_every == 0:
                progress((it + 1) / self.simulations, f"simulation {it + 1}/{self.simulations}")

        elapsed = (time.perf_counter() - t0) * 1000.0
        best = max(root.children, key=lambda c: (c.visits, c.reward / max(1, c.visits)))
        candidates = []
        tried = {id(c.turn) for c in root.children}
        for ch in root.children:
            q = ch.reward / ch.visits if ch.visits else None
            candidates.append(Candidate(
                turn=ch.turn, value=None if q is None else 2 * q - 1, win_probability=q,
                visits=ch.visits, chosen=(ch is best),
            ))
        for t in root_turns:
            if id(t) not in tried:
                candidates.append(Candidate(turn=t, value=None, win_probability=None, visits=0))
        candidates.sort(key=lambda c: -(c.visits or 0))
        sims = stats["simulations"]
        stats.update({
            "legal_turns": len(root_turns),
            "time_ms": elapsed,
            "simulations_per_second": sims / (elapsed / 1000.0) if elapsed > 0 else 0.0,
            "avg_playout_plies": stats["playout_plies"] / max(1, stats["terminal_playouts"] + stats["cutoff_playouts"]),
            "exploration": self.exploration,
            "playout_limit": self.playout_limit,
            "root_children_expanded": len(root.children),
        })
        q_best = best.reward / best.visits
        tree = self._export_tree(root, root_player) if self.record_tree else None
        notes = [
            f"Ran {sims:,} simulations; chose the most-visited move "
            f"({best.visits} visits, estimated win rate {q_best:.1%}).",
        ]
        if len(root.children) < len(root_turns):
            notes.append(f"Only {len(root.children)} of {len(root_turns)} legal moves were tried: "
                         "increase the number of simulations so every move gets explored.")
        if self.playout_limit:
            notes.append(f"Playouts stop after {self.playout_limit} turns and are scored by the "
                         "evaluation function (win probability), not by a real game result.")
        return SearchResult(
            algorithm=self.name, config=self.config(), turn=best.turn,
            value=2 * q_best - 1, win_probability=q_best, candidates=candidates,
            stats=stats, time_ms=elapsed, tree=tree, notes=notes,
        )

    def _export_tree(self, root: _DecisionNode, root_player: int,
                     max_moves: int = 10, max_rolls: int = 6, max_replies: int = 4) -> dict:
        def q_of(node) -> Optional[float]:
            return node.reward / node.visits if node.visits else None

        def export_decision(node: _DecisionNode, level: int) -> dict:
            d = {
                "node_type": "MAX" if node.state.to_move == root_player else "MIN",
                "dice": list(node.dice), "visits": node.visits, "win_rate": q_of(node),
                "children_total": len(node.children) + len(node.untried),
                "children": [],
            }
            limit = max_moves if level == 0 else max_replies
            for ch in sorted(node.children, key=lambda c: -c.visits)[:limit]:
                d["children"].append(export_chance(ch, level))
            return d

        def export_chance(ch: _ChanceNode, level: int) -> dict:
            d = {
                "node_type": "CHANCE", "label": ch.turn.label(), "visits": ch.visits,
                "win_rate": q_of(ch), "rolls_sampled": len(ch.children), "rolls": [],
            }
            if level == 0:
                for roll, dn in sorted(ch.children.items(), key=lambda kv: -kv[1].visits)[:max_rolls]:
                    dd = export_decision(dn, level + 1)
                    dd["roll"] = list(roll)
                    d["rolls"].append(dd)
            return d

        tree = export_decision(root, 0)
        tree["label"] = "root"
        return tree
