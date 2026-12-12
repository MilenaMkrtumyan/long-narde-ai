from __future__ import annotations

import random

from narde.engine import (
    BLACK, NUM_CHECKERS, NUM_POINTS, WHITE, GameState, initial_state, legal_turns, to_abs,
)


def make_state(white: dict[int, int], black: dict[int, int], to_move: int = WHITE,
               off: tuple[int, int] | None = None, turns_taken: tuple[int, int] = (1, 1)) -> GameState:
    board = [0] * NUM_POINTS
    for rel, n in white.items():
        board[to_abs(WHITE, rel)] += n
    for rel, n in black.items():
        a = to_abs(BLACK, rel)
        assert board[a] == 0, "point occupied by both colours"
        board[a] -= n
    if off is None:
        off = (NUM_CHECKERS - sum(white.values()), NUM_CHECKERS - sum(black.values()))
    return GameState(tuple(board), off, to_move, turns_taken)


def random_position(plies: int, seed: int) -> GameState:
    rng = random.Random(seed)
    s = initial_state()
    for _ in range(plies):
        if s.is_terminal():
            break
        s = rng.choice(legal_turns(s, rng.randint(1, 6), rng.randint(1, 6))).result
    return s
