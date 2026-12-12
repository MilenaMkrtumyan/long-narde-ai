from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Optional

from ..engine import ALL_ROLLS, GameState, Turn, legal_turns
from ..evaluation import DEFAULT_WEIGHTS, EvalWeights, evaluate, win_probability
from .base import Candidate, ProgressFn, SearchCancelled, SearchResult, StopFn

L_BOUND = -1.0
U_BOUND = 1.0
EPS = 1e-12
INF = math.inf

ROLLS_BY_PROB = tuple(sorted(ALL_ROLLS, key=lambda r: -r[2]))

TREE_REPLIES_KEPT = 6


@dataclass
class SearchCounters:
    max_nodes: int = 0
    min_nodes: int = 0
    chance_nodes: int = 0
    leaf_nodes: int = 0
    terminal_nodes: int = 0
    evaluations: int = 0
    ordering_evaluations: int = 0
    decision_cutoffs: int = 0
    chance_cutoffs: int = 0
    pruned_moves: int = 0
    pruned_rolls: int = 0
    branching_sum: int = 0

    @property
    def decision_nodes(self) -> int:
        return self.max_nodes + self.min_nodes

    @property
    def nodes(self) -> int:
        return (self.max_nodes + self.min_nodes + self.chance_nodes
                + self.leaf_nodes + self.terminal_nodes)

    def to_dict(self) -> dict:
        d = {k: getattr(self, k) for k in self.__dataclass_fields__}
        d["nodes"] = self.nodes
        d["decision_nodes"] = self.decision_nodes
        d["avg_branching"] = (self.branching_sum / self.decision_nodes) if self.decision_nodes else 0.0
        return d


@dataclass
class _Search:
    root_player: int
    weights: EvalWeights
    should_stop: Optional[StopFn]
    counters: SearchCounters = field(default_factory=SearchCounters)
    _tick: int = 0

    def check_stop(self) -> None:
        self._tick += 1
        if self.should_stop is not None and (self._tick & 255) == 0 and self.should_stop():
            raise SearchCancelled()

    def eval(self, state: GameState) -> float:
        self.counters.evaluations += 1
        return evaluate(state, self.root_player, self.weights)

    def leaf_value(self, state: GameState, depth_left: int) -> Optional[float]:
        if state.is_terminal():
            self.counters.terminal_nodes += 1
            return 1.0 if state.winner() == self.root_player else -1.0
        if depth_left == 0:
            self.counters.leaf_nodes += 1
            return self.eval(state)
        return None

    def count_decision(self, maximizing: bool, n_children: int) -> None:
        self.check_stop()
        if maximizing:
            self.counters.max_nodes += 1
        else:
            self.counters.min_nodes += 1
        self.counters.branching_sum += n_children


class _PlainSearch(_Search):
    def value(self, state: GameState, depth_left: int, rec: Optional[dict] = None) -> float:
        leaf = self.leaf_value(state, depth_left)
        if leaf is not None:
            return leaf
        self.counters.chance_nodes += 1
        total = 0.0
        for d1, d2, p in ROLLS_BY_PROB:
            child_rec = _roll_record(rec, d1, d2, p)
            v = self.decision(state, (d1, d2), depth_left, child_rec)
            total += p * v
            if child_rec is not None:
                child_rec["value"] = v
                child_rec["status"] = "exact"
        return total

    def decision(self, state: GameState, dice: tuple[int, int], depth_left: int,
                 rec: Optional[dict] = None) -> float:
        turns = legal_turns(state, *dice)
        maximizing = state.to_move == self.root_player
        self.count_decision(maximizing, len(turns))
        best = -INF if maximizing else INF
        replies = []
        for t in turns:
            v = self.value(t.result, depth_left - 1)
            if rec is not None:
                replies.append((t.label(), v, "exact"))
            if (maximizing and v > best) or (not maximizing and v < best):
                best = v
        if rec is not None:
            _store_replies(rec, replies, maximizing, len(turns), len(turns))
        return best


class _PrunedSearch(_Search):
    move_ordering: bool = True

    def value(self, state: GameState, depth_left: int, alpha: float, beta: float,
              rec: Optional[dict] = None) -> float:
        leaf = self.leaf_value(state, depth_left)
        if leaf is not None:
            return leaf
        self.counters.chance_nodes += 1
        seen_sum = 0.0
        p_rest = 1.0
        n = len(ROLLS_BY_PROB)
        for i, (d1, d2, p) in enumerate(ROLLS_BY_PROB):
            p_rest -= p
            if p_rest < EPS:
                p_rest = 0.0
            a_i = max(L_BOUND, (alpha - seen_sum - p_rest * U_BOUND) / p)
            b_i = min(U_BOUND, (beta - seen_sum - p_rest * L_BOUND) / p)
            child_rec = _roll_record(rec, d1, d2, p)
            v = self.decision(state, (d1, d2), depth_left, a_i, b_i, child_rec)
            seen_sum += p * v
            if child_rec is not None:
                child_rec["value"] = v
                child_rec["status"] = ("upper" if v <= a_i else "lower" if v >= b_i else "exact")
            upper = seen_sum + p_rest * U_BOUND
            lower = seen_sum + p_rest * L_BOUND
            if upper <= alpha + EPS:
                self._chance_cut(rec, i, n)
                return upper
            if lower >= beta - EPS:
                self._chance_cut(rec, i, n)
                return lower
        return seen_sum

    def _chance_cut(self, rec: Optional[dict], i: int, n: int) -> None:
        skipped = n - i - 1
        if skipped > 0:
            self.counters.chance_cutoffs += 1
            self.counters.pruned_rolls += skipped
            if rec is not None:
                for d1, d2, p in ROLLS_BY_PROB[i + 1:]:
                    r = _roll_record(rec, d1, d2, p)
                    r["status"] = "pruned"
                    r["value"] = None

    def ordered(self, turns: list[Turn], maximizing: bool, depth_left: int) -> list[Turn]:
        if not self.move_ordering or depth_left < 2 or len(turns) < 2:
            return turns
        scored = []
        for t in turns:
            self.counters.ordering_evaluations += 1
            scored.append((self.eval(t.result), t))
        scored.sort(key=lambda x: x[0], reverse=maximizing)
        return [t for _, t in scored]

    def decision(self, state: GameState, dice: tuple[int, int], depth_left: int,
                 alpha: float, beta: float, rec: Optional[dict] = None) -> float:
        turns = legal_turns(state, *dice)
        maximizing = state.to_move == self.root_player
        self.count_decision(maximizing, len(turns))
        turns = self.ordered(turns, maximizing, depth_left)
        best = -INF if maximizing else INF
        replies = []
        searched = 0
        for idx, t in enumerate(turns):
            v = self.value(t.result, depth_left - 1, alpha, beta)
            searched += 1
            if rec is not None:
                kind = "exact"
                if maximizing and v >= beta:
                    kind = "lower"
                elif not maximizing and v <= alpha:
                    kind = "upper"
                replies.append((t.label(), v, kind))
            if maximizing:
                if v > best:
                    best = v
                if best > alpha:
                    alpha = best
            else:
                if v < best:
                    best = v
                if best < beta:
                    beta = best
            if alpha >= beta - EPS and idx < len(turns) - 1:
                self.counters.decision_cutoffs += 1
                self.counters.pruned_moves += len(turns) - idx - 1
                break
        if rec is not None:
            _store_replies(rec, replies, maximizing, len(turns), searched)
        return best


def _roll_record(rec: Optional[dict], d1: int, d2: int, p: float) -> Optional[dict]:
    if rec is None:
        return None
    rolls = rec.setdefault("rolls", {})
    key = f"{d1}-{d2}"
    r = rolls.get(key)
    if r is None:
        r = {"roll": [d1, d2], "probability": p, "value": None, "status": "pruned"}
        rolls[key] = r
    return r


def _store_replies(rec: dict, replies: list, maximizing: bool, n_total: int, n_searched: int) -> None:
    replies_sorted = sorted(replies, key=lambda x: x[1], reverse=maximizing)
    rec["node_type"] = "MAX" if maximizing else "MIN"
    rec["replies_total"] = n_total
    rec["replies_searched"] = n_searched
    rec["replies"] = [
        {"label": lbl, "value": v, "bound": kind} for lbl, v, kind in replies_sorted[:TREE_REPLIES_KEPT]
    ]


def _finalize_tree(root_children: list[dict]) -> dict:
    for child in root_children:
        rolls = child.pop("rolls", None)
        if rolls is not None:
            ordered = sorted(rolls.values(), key=lambda r: (-r["probability"], -r["roll"][0], -r["roll"][1]))
            child["rolls"] = ordered
    return {"node_type": "MAX", "children": root_children}


class ExpectiminimaxAgent:

    name = "Expectiminimax"
    pruning = False

    def __init__(self, depth: int = 2, weights: EvalWeights = DEFAULT_WEIGHTS,
                 record_tree: bool = True, move_ordering: bool = True) -> None:
        if depth < 1:
            raise ValueError("depth must be >= 1")
        self.depth = depth
        self.weights = weights
        self.record_tree = record_tree
        self.move_ordering = move_ordering

    def config(self) -> dict:
        cfg = {"algorithm": "expectiminimax_pruned" if self.pruning else "expectiminimax",
               "depth": self.depth, "pruning": self.pruning}
        if self.pruning:
            cfg["move_ordering"] = self.move_ordering
        return cfg

    def _make_search(self, root_player: int, should_stop: Optional[StopFn]) -> _Search:
        return _PlainSearch(root_player, self.weights, should_stop)

    def _child_value(self, search: _Search, turn: Turn, alpha: float, rec: Optional[dict]) -> float:
        return search.value(turn.result, self.depth - 1, rec)

    def choose(self, state: GameState, dice: tuple[int, int],
               progress: Optional[ProgressFn] = None, should_stop: Optional[StopFn] = None,
               seed: Optional[int] = None) -> SearchResult:
        t0 = time.perf_counter()
        root_player = state.to_move
        search = self._make_search(root_player, should_stop)
        turns = legal_turns(state, *dice)
        search.count_decision(True, len(turns))
        order = list(range(len(turns)))
        if self.pruning and self.move_ordering and self.depth >= 2 and len(turns) > 1:
            scores = []
            for i, t in enumerate(turns):
                search.counters.ordering_evaluations += 1
                scores.append(search.eval(t.result))
            order.sort(key=lambda i: -scores[i])

        alpha = -INF
        best_value = -INF
        best_index = order[0]
        values: dict[int, tuple[float, str, int]] = {}
        tree_children: list[dict] = []
        for k, i in enumerate(order):
            t = turns[i]
            before = search.counters.nodes
            rec = {"label": t.label(), "node_type": "CHANCE" if self.depth > 1 else "LEAF"} if self.record_tree else None
            v = self._child_value(search, t, alpha, rec)
            sub_nodes = search.counters.nodes - before
            bound = "exact"
            if self.pruning and v <= alpha + EPS and k > 0:
                bound = "upper"
            values[i] = (v, bound, sub_nodes)
            if rec is not None:
                rec.update({"value": v, "bound": bound, "nodes": sub_nodes, "index": i})
                tree_children.append(rec)
            if v > best_value:
                best_value = v
                best_index = i
            if v > alpha:
                alpha = v
            if progress is not None:
                progress((k + 1) / len(turns), f"evaluated move {k + 1}/{len(turns)}")

        elapsed = (time.perf_counter() - t0) * 1000.0
        candidates = []
        for i, t in enumerate(turns):
            v, bound, sub = values[i]
            candidates.append(Candidate(
                turn=t, value=v, win_probability=win_probability(v), bound=bound,
                nodes=sub, chosen=(i == best_index),
            ))
        candidates.sort(key=lambda c: (c.bound != "exact", -(c.value or 0.0)))
        stats = search.counters.to_dict()
        stats.update({
            "depth": self.depth,
            "legal_turns": len(turns),
            "time_ms": elapsed,
            "nodes_per_second": stats["nodes"] / (elapsed / 1000.0) if elapsed > 0 else 0.0,
        })
        tree = None
        if self.record_tree:
            for c in tree_children:
                c["chosen"] = c["index"] == best_index
            tree = _finalize_tree(tree_children)
            tree.update({"label": "root", "dice": list(dice), "value": best_value, "depth": self.depth,
                         "pruning": self.pruning})
        return SearchResult(
            algorithm=self.name, config=self.config(), turn=turns[best_index],
            value=best_value, win_probability=win_probability(best_value),
            candidates=candidates, stats=stats, time_ms=elapsed, tree=tree,
            notes=self._notes(stats),
        )

    def _notes(self, stats: dict) -> list[str]:
        return [
            f"Searched {self.depth} decision ply(ies); {stats['nodes']:,} nodes "
            f"({stats['chance_nodes']:,} chance, {stats['decision_nodes']:,} decision, "
            f"{stats['leaf_nodes'] + stats['terminal_nodes']:,} leaves).",
        ]


class PrunedExpectiminimaxAgent(ExpectiminimaxAgent):

    name = "Expectiminimax + pruning"
    pruning = True

    def _make_search(self, root_player: int, should_stop: Optional[StopFn]) -> _Search:
        s = _PrunedSearch(root_player, self.weights, should_stop)
        s.move_ordering = self.move_ordering
        return s

    def _child_value(self, search: _Search, turn: Turn, alpha: float, rec: Optional[dict]) -> float:
        return search.value(turn.result, self.depth - 1, alpha, INF, rec)

    def _notes(self, stats: dict) -> list[str]:
        notes = super()._notes(stats)
        notes.append(
            f"Alpha-beta cut-offs at decision nodes: {stats['decision_cutoffs']:,} "
            f"({stats['pruned_moves']:,} moves never searched). Star1 cut-offs at chance "
            f"nodes: {stats['chance_cutoffs']:,} ({stats['pruned_rolls']:,} rolls skipped)."
        )
        notes.append("Values marked ≤ are upper bounds: the move was proven no better than "
                     "the best one found so far, so its exact value was never computed.")
        return notes
