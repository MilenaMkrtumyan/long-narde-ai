from __future__ import annotations

import math
from dataclasses import dataclass

from .engine import (
    BORNE_OFF, HOME_START, NUM_CHECKERS, NUM_POINTS, GameState, other, to_abs,
)


@dataclass(frozen=True)
class EvalWeights:
    race: float = 1.0
    borne_off: float = 0.08
    home: float = 0.02
    head: float = 0.035
    blocks: float = 0.045
    spread: float = 0.015
    tempo_pips: float = 4.0


DEFAULT_WEIGHTS = EvalWeights()


def _rel_counts(state: GameState, player: int) -> list[int]:
    sign = 1 if player == 0 else -1
    out = [0] * NUM_POINTS
    for rel in range(NUM_POINTS):
        v = state.board[to_abs(player, rel)] * sign
        if v > 0:
            out[rel] = v
    return out


def _pips(rel: list[int]) -> int:
    return sum(n * (BORNE_OFF - i) for i, n in enumerate(rel) if n)


def _block_score(mine: list[int], theirs: list[int]) -> float:
    occ = [False] * NUM_POINTS
    for x in range(NUM_POINTS):
        if mine[x]:
            occ[(x + 12) % NUM_POINTS] = True
    rearmost = next((j for j in range(NUM_POINTS) if theirs[j]), NUM_POINTS)
    score = 0.0
    j = 0
    while j < NUM_POINTS:
        if occ[j]:
            start = j
            while j < NUM_POINTS and occ[j]:
                j += 1
            length = j - start
            if length >= 2 and start > rearmost:
                score += length * length
        else:
            j += 1
    return score


def evaluate(state: GameState, player: int, weights: EvalWeights = DEFAULT_WEIGHTS) -> float:
    w = state.winner()
    if w is not None:
        return 1.0 if w == player else -1.0
    return math.tanh(raw_score(state, player, weights))


def raw_score(state: GameState, player: int, weights: EvalWeights = DEFAULT_WEIGHTS) -> float:
    opp = other(player)
    mine = _rel_counts(state, player)
    theirs = _rel_counts(state, opp)
    my_pips = _pips(mine)
    opp_pips = _pips(theirs)
    tempo = weights.tempo_pips if state.to_move == player else -weights.tempo_pips
    total = my_pips + opp_pips
    race = (opp_pips - my_pips + tempo) / (0.08 * total + 8.0)

    borne = state.off[player] - state.off[opp]
    home = (sum(mine[HOME_START:]) - sum(theirs[HOME_START:]))
    head = theirs[0] - mine[0]
    blocks = _block_score(mine, theirs) - _block_score(theirs, mine)
    spread = (sum(1 for i in range(HOME_START) if mine[i])
              - sum(1 for i in range(HOME_START) if theirs[i]))

    contact = 1.0 if _in_contact(mine, theirs) else 0.0
    return (
        weights.race * race
        + weights.borne_off * borne
        + weights.home * home
        + contact * (weights.head * head + weights.blocks * blocks + weights.spread * spread)
    )


def _in_contact(mine: list[int], theirs: list[int]) -> bool:
    return any(mine[:12]) or any(theirs[:12])


def win_probability(value: float) -> float:
    return max(0.0, min(1.0, (value + 1.0) / 2.0))


def feature_breakdown(state: GameState, player: int) -> dict:
    opp = other(player)
    mine = _rel_counts(state, player)
    theirs = _rel_counts(state, opp)
    return {
        "my_pips": _pips(mine),
        "opp_pips": _pips(theirs),
        "my_off": state.off[player],
        "opp_off": state.off[opp],
        "my_home": sum(mine[HOME_START:]),
        "opp_home": sum(theirs[HOME_START:]),
        "my_head": mine[0],
        "opp_head": theirs[0],
        "my_blocks": _block_score(mine, theirs),
        "opp_blocks": _block_score(theirs, mine),
        "value": evaluate(state, player),
        "win_probability": win_probability(evaluate(state, player)),
        "checkers": NUM_CHECKERS,
    }
