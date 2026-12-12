from __future__ import annotations

from .base import Agent, Candidate, RandomAgent, SearchCancelled, SearchResult
from .expectiminimax import ExpectiminimaxAgent, PrunedExpectiminimaxAgent
from .mcts import MCTSAgent

ALGORITHMS = {
    "expectiminimax": "Expectiminimax",
    "expectiminimax_pruned": "Expectiminimax + alpha-beta/Star1 pruning",
    "mcts": "Monte Carlo Tree Search (UCT)",
    "random": "Random (baseline)",
}

MAX_DEPTH = 4
MAX_SIMULATIONS = 20000


def make_agent(spec: dict, record_tree: bool = True) -> Agent:
    algo = spec.get("algorithm", "expectiminimax_pruned")
    if algo == "expectiminimax":
        depth = _clamp_int(spec.get("depth", 2), 1, MAX_DEPTH)
        return ExpectiminimaxAgent(depth=depth, record_tree=record_tree)
    if algo == "expectiminimax_pruned":
        depth = _clamp_int(spec.get("depth", 2), 1, MAX_DEPTH)
        return PrunedExpectiminimaxAgent(depth=depth, record_tree=record_tree,
                                         move_ordering=bool(spec.get("move_ordering", True)))
    if algo == "mcts":
        return MCTSAgent(
            simulations=_clamp_int(spec.get("simulations", 400), 1, MAX_SIMULATIONS),
            exploration=float(spec.get("exploration", 1.4142)),
            playout_limit=_clamp_int(spec.get("playout_limit", 0), 0, 500),
            record_tree=record_tree,
        )
    if algo == "random":
        return RandomAgent()
    raise ValueError(f"unknown algorithm {algo!r}")


def describe(spec: dict) -> str:
    algo = spec.get("algorithm")
    if algo == "expectiminimax":
        return f"Expectiminimax (depth {spec.get('depth', 2)})"
    if algo == "expectiminimax_pruned":
        return f"Expectiminimax+pruning (depth {spec.get('depth', 2)})"
    if algo == "mcts":
        lim = spec.get("playout_limit", 0)
        extra = f", cutoff {lim}" if lim else ""
        return f"MCTS ({spec.get('simulations', 400)} sims{extra})"
    return ALGORITHMS.get(algo, str(algo))


def _clamp_int(v, lo: int, hi: int) -> int:
    return max(lo, min(hi, int(v)))


__all__ = [
    "Agent", "Candidate", "RandomAgent", "SearchCancelled", "SearchResult",
    "ExpectiminimaxAgent", "PrunedExpectiminimaxAgent", "MCTSAgent",
    "ALGORITHMS", "make_agent", "describe",
]
