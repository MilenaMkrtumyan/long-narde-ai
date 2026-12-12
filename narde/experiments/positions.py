from __future__ import annotations

import random
from dataclasses import dataclass

from ..engine import HOME_START, NUM_POINTS, GameState, initial_state, legal_turns, to_rel
from ..evaluation import evaluate

PHASES = ("opening", "middlegame", "endgame")
PHASE_DESCRIPTIONS = {
    "opening": "2-8 turns played: few checkers off the head, little contact",
    "middlegame": "18-40 turns played: heavy contact, blocks, highest branching",
    "endgame": "at least one side bearing off or in a near-pure race",
}


@dataclass(frozen=True)
class TestInstance:
    id: str
    phase: str
    seed: int
    state: GameState
    dice: tuple[int, int]

    def to_dict(self) -> dict:
        return {"id": self.id, "phase": self.phase, "seed": self.seed,
                "state": self.state.to_dict(), "dice": list(self.dice)}


def _greedy_turn(state: GameState, dice: tuple[int, int], rng: random.Random, epsilon: float):
    turns = legal_turns(state, *dice)
    if rng.random() < epsilon:
        return rng.choice(turns)
    me = state.to_move
    return max(turns, key=lambda t: evaluate(t.result, me))


def _is_endgame(state: GameState) -> bool:
    for p in (0, 1):
        if state.off[p] > 0:
            return True
        outside = sum(state.checkers_on(a, p) for a in range(NUM_POINTS) if to_rel(p, a) < HOME_START)
        if outside <= 2:
            return True
    return False


def generate_position(phase: str, seed: int) -> tuple[GameState, tuple[int, int]]:
    if phase not in PHASES:
        raise ValueError(f"unknown phase {phase!r}")
    rng = random.Random(seed * 7919 + PHASES.index(phase))
    for _attempt in range(50):
        s = initial_state()
        if phase == "opening":
            target = rng.randint(2, 8)
        elif phase == "middlegame":
            target = rng.randint(18, 40)
        else:
            target = 10_000
        plies = 0
        while not s.is_terminal() and plies < target:
            if phase == "endgame" and _is_endgame(s) and rng.random() < 0.35:
                break
            roll = (rng.randint(1, 6), rng.randint(1, 6))
            s = _greedy_turn(s, roll, rng, epsilon=0.25).result
            plies += 1
        if s.is_terminal():
            continue
        if phase == "endgame" and not _is_endgame(s):
            continue
        dice = (rng.randint(1, 6), rng.randint(1, 6))
        if len(legal_turns(s, *dice)) < 2 and phase != "endgame":
            continue
        return s, dice
    raise RuntimeError("could not generate a position")


def build_test_suite(per_phase: int = 12, base_seed: int = 2024) -> list[TestInstance]:
    suite: list[TestInstance] = []
    for phase in PHASES:
        for k in range(per_phase):
            seed = base_seed + k
            state, dice = generate_position(phase, seed)
            suite.append(TestInstance(f"{phase[:3].upper()}-{k + 1:02d}", phase, seed, state, dice))
    return suite
