from __future__ import annotations

import random
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Optional, Protocol

from ..engine import GameState, Turn, legal_turns

ProgressFn = Callable[[float, str], None]
StopFn = Callable[[], bool]


class SearchCancelled(Exception):
    pass


@dataclass
class Candidate:

    turn: Turn
    value: Optional[float]
    win_probability: Optional[float]
    bound: str = "exact"
    visits: Optional[int] = None
    nodes: Optional[int] = None
    chosen: bool = False

    def to_dict(self) -> dict:
        return {
            "label": self.turn.label(),
            "steps": [s.to_dict() for s in self.turn.steps],
            "value": self.value,
            "win_probability": self.win_probability,
            "bound": self.bound,
            "visits": self.visits,
            "nodes": self.nodes,
            "chosen": self.chosen,
        }


@dataclass
class SearchResult:

    algorithm: str
    config: dict
    turn: Turn
    value: Optional[float]
    win_probability: Optional[float]
    candidates: list[Candidate]
    stats: dict[str, Any]
    time_ms: float
    tree: Optional[dict] = None
    notes: list[str] = field(default_factory=list)

    @property
    def work(self) -> int:
        return int(self.stats.get("nodes", self.stats.get("simulations", 0)))

    def to_dict(self) -> dict:
        return {
            "algorithm": self.algorithm,
            "config": self.config,
            "move": self.turn.to_dict(),
            "value": self.value,
            "win_probability": self.win_probability,
            "candidates": [c.to_dict() for c in self.candidates],
            "stats": self.stats,
            "time_ms": self.time_ms,
            "tree": self.tree,
            "notes": self.notes,
            "work": self.work,
        }


class Agent(Protocol):
    name: str

    def config(self) -> dict: ...

    def choose(
        self,
        state: GameState,
        dice: tuple[int, int],
        progress: Optional[ProgressFn] = None,
        should_stop: Optional[StopFn] = None,
        seed: Optional[int] = None,
    ) -> SearchResult: ...


class RandomAgent:

    name = "Random"

    def config(self) -> dict:
        return {"algorithm": "random"}

    def choose(self, state, dice, progress=None, should_stop=None, seed=None) -> SearchResult:
        t0 = time.perf_counter()
        turns = legal_turns(state, *dice)
        rng = random.Random(seed)
        turn = rng.choice(turns)
        cands = [Candidate(t, None, None, chosen=(t is turn)) for t in turns]
        return SearchResult(
            algorithm=self.name, config=self.config(), turn=turn, value=None,
            win_probability=None, candidates=cands,
            stats={"legal_turns": len(turns), "nodes": 0},
            time_ms=(time.perf_counter() - t0) * 1000.0,
        )
