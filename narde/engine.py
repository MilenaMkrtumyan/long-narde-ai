from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Iterator, Optional, Sequence

WHITE = 0
BLACK = 1
PLAYER_NAMES = ("White", "Black")

NUM_POINTS = 24
NUM_CHECKERS = 15
HOME_START = 18
HEAD = 0
BORNE_OFF = 24
PRIME_LENGTH = 6
FIRST_TURN_DOUBLE_HEAD = frozenset({3, 4, 6})


def other(player: int) -> int:
    return 1 - player


def to_abs(player: int, rel: int) -> int:
    return rel if player == WHITE else (rel + 12) % NUM_POINTS


def to_rel(player: int, abs_point: int) -> int:
    return abs_point if player == WHITE else (abs_point - 12) % NUM_POINTS


def head_point(player: int) -> int:
    return to_abs(player, HEAD)


@dataclass(frozen=True, slots=True)
class Step:

    src: int
    dst: Optional[int]
    die: int

    def label(self) -> str:
        dst = "off" if self.dst is None else str(self.dst + 1)
        return f"{self.src + 1}→{dst}"

    def to_dict(self) -> dict:
        return {"src": self.src, "dst": self.dst, "die": self.die}


@dataclass(frozen=True, slots=True)
class GameState:

    board: tuple[int, ...]
    off: tuple[int, int] = (0, 0)
    to_move: int = WHITE
    turns_taken: tuple[int, int] = (0, 0)

    def checkers_on(self, abs_point: int, player: int) -> int:
        value = self.board[abs_point]
        if player == WHITE:
            return value if value > 0 else 0
        return -value if value < 0 else 0

    def is_first_turn(self, player: Optional[int] = None) -> bool:
        p = self.to_move if player is None else player
        return self.turns_taken[p] == 0

    def is_terminal(self) -> bool:
        return self.off[WHITE] == NUM_CHECKERS or self.off[BLACK] == NUM_CHECKERS

    def winner(self) -> Optional[int]:
        if self.off[WHITE] == NUM_CHECKERS:
            return WHITE
        if self.off[BLACK] == NUM_CHECKERS:
            return BLACK
        return None

    def win_points(self) -> int:
        w = self.winner()
        if w is None:
            return 0
        return 2 if self.off[other(w)] == 0 else 1

    def key(self) -> tuple:
        return (self.board, self.off, self.to_move, self.turns_taken)

    def pip_count(self, player: int) -> int:
        total = 0
        for a in range(NUM_POINTS):
            n = self.checkers_on(a, player)
            if n:
                total += n * (BORNE_OFF - to_rel(player, a))
        return total

    def to_dict(self) -> dict:
        return {
            "board": list(self.board),
            "off": list(self.off),
            "to_move": self.to_move,
            "turns_taken": list(self.turns_taken),
        }

    @staticmethod
    def from_dict(data: dict) -> "GameState":
        state = GameState(
            board=tuple(int(x) for x in data["board"]),
            off=(int(data["off"][0]), int(data["off"][1])),
            to_move=int(data["to_move"]),
            turns_taken=(int(data["turns_taken"][0]), int(data["turns_taken"][1])),
        )
        validate_state(state)
        return state


def initial_state(first_player: int = WHITE) -> GameState:
    board = [0] * NUM_POINTS
    board[head_point(WHITE)] = NUM_CHECKERS
    board[head_point(BLACK)] = -NUM_CHECKERS
    return GameState(tuple(board), (0, 0), first_player, (0, 0))


def validate_state(state: GameState) -> None:
    if len(state.board) != NUM_POINTS:
        raise ValueError("board must have 24 points")
    for p in (WHITE, BLACK):
        on_board = sum(state.checkers_on(a, p) for a in range(NUM_POINTS))
        if on_board + state.off[p] != NUM_CHECKERS:
            raise ValueError(f"{PLAYER_NAMES[p]} must have exactly 15 checkers")
    if state.to_move not in (WHITE, BLACK):
        raise ValueError("to_move must be 0 or 1")


@dataclass(frozen=True, slots=True)
class Turn:

    steps: tuple[Step, ...]
    result: GameState

    def label(self) -> str:
        if not self.steps:
            return "pass (no legal move)"
        return ", ".join(s.label() for s in self.steps)

    def to_dict(self) -> dict:
        return {"steps": [s.to_dict() for s in self.steps], "label": self.label()}


@dataclass(slots=True)
class _Frame:

    player: int
    my: list[int]
    opp: list[int]
    my_off: int
    head_used: int
    head_limit: int
    opp_ahead_max: int
    outside_home: int = 0

    @staticmethod
    def from_state(state: GameState) -> "_Frame":
        p = state.to_move
        sign = 1 if p == WHITE else -1
        my = [0] * NUM_POINTS
        opp = [0] * NUM_POINTS
        opp_ahead_max = -1
        for rel in range(NUM_POINTS):
            v = state.board[to_abs(p, rel)] * sign
            if v > 0:
                my[rel] = v
            elif v < 0:
                opp[rel] = -v
                opp_progress = (rel + 12) % NUM_POINTS
                if opp_progress > opp_ahead_max:
                    opp_ahead_max = opp_progress
        return _Frame(
            player=p,
            my=my,
            opp=opp,
            my_off=state.off[p],
            head_used=0,
            head_limit=1,
            opp_ahead_max=opp_ahead_max,
            outside_home=sum(my[:HOME_START]),
        )

    def key(self, remaining: tuple[int, ...]) -> tuple:
        return (tuple(self.my), self.my_off, self.head_used, remaining)


def _forms_illegal_block(f: _Frame, dst: int) -> bool:
    my = f.my
    centre = (dst + 12) % NUM_POINTS
    lo = centre
    while lo - 1 >= 0 and my[(lo - 1 + 12) % NUM_POINTS] > 0:
        lo -= 1
    hi = centre
    while hi + 1 < NUM_POINTS and my[(hi + 1 + 12) % NUM_POINTS] > 0:
        hi += 1
    if hi - lo + 1 < PRIME_LENGTH:
        return False
    return f.opp_ahead_max <= hi


def _single_steps(f: _Frame, die: int) -> list[tuple[int, int]]:
    moves: list[tuple[int, int]] = []
    my = f.my
    opp = f.opp
    can_bear_off = f.outside_home == 0
    for src in range(NUM_POINTS):
        if my[src] == 0:
            continue
        if src == HEAD and f.head_used >= f.head_limit:
            continue
        dst = src + die
        if dst < NUM_POINTS:
            if opp[dst]:
                continue
            if my[dst] == 0:
                my[src] -= 1
                my[dst] += 1
                illegal = _forms_illegal_block(f, dst)
                my[dst] -= 1
                my[src] += 1
                if illegal:
                    continue
            moves.append((src, dst))
        elif can_bear_off:
            if dst == BORNE_OFF:
                moves.append((src, BORNE_OFF))
            else:
                if not any(my[i] for i in range(HOME_START, src)):
                    moves.append((src, BORNE_OFF))
    return moves


def _apply(f: _Frame, src: int, dst: int) -> None:
    f.my[src] -= 1
    if src == HEAD:
        f.head_used += 1
    if dst == BORNE_OFF:
        f.my_off += 1
    else:
        f.my[dst] += 1
    if src < HOME_START <= dst:
        f.outside_home -= 1


def _undo(f: _Frame, src: int, dst: int) -> None:
    if src < HOME_START <= dst:
        f.outside_home += 1
    if dst == BORNE_OFF:
        f.my_off -= 1
    else:
        f.my[dst] -= 1
    if src == HEAD:
        f.head_used -= 1
    f.my[src] += 1


def _remove_one(remaining: tuple[int, ...], die: int) -> tuple[int, ...]:
    lst = list(remaining)
    lst.remove(die)
    return tuple(lst)


def dice_list(d1: int, d2: int) -> tuple[int, ...]:
    if d1 == d2:
        return (d1, d1, d1, d1)
    return (max(d1, d2), min(d1, d2))


def head_limit_for(state: GameState, d1: int, d2: int) -> int:
    if state.is_first_turn() and d1 == d2 and d1 in FIRST_TURN_DOUBLE_HEAD:
        return 2
    return 1


def _make_frame(state: GameState, d1: int, d2: int) -> _Frame:
    f = _Frame.from_state(state)
    f.head_limit = head_limit_for(state, d1, d2)
    return f


def _frame_to_state(f: _Frame, base: GameState) -> GameState:
    p = f.player
    sign = 1 if p == WHITE else -1
    board = [0] * NUM_POINTS
    for rel in range(NUM_POINTS):
        a = to_abs(p, rel)
        if f.my[rel]:
            board[a] = sign * f.my[rel]
        elif f.opp[rel]:
            board[a] = -sign * f.opp[rel]
    off = list(base.off)
    off[p] = f.my_off
    turns = list(base.turns_taken)
    turns[p] += 1
    return GameState(tuple(board), (off[0], off[1]), other(p), (turns[0], turns[1]))


def _frame_board(f: _Frame) -> tuple[int, ...]:
    p = f.player
    sign = 1 if p == WHITE else -1
    board = [0] * NUM_POINTS
    for rel in range(NUM_POINTS):
        a = to_abs(p, rel)
        if f.my[rel]:
            board[a] = sign * f.my[rel]
        elif f.opp[rel]:
            board[a] = -sign * f.opp[rel]
    return tuple(board)


def _max_usable(f: _Frame, remaining: tuple[int, ...], memo: dict) -> int:
    if not remaining:
        return 0
    k = f.key(remaining)
    cached = memo.get(k)
    if cached is not None:
        return cached
    best = 0
    for die in set(remaining):
        rest = _remove_one(remaining, die)
        for src, dst in _single_steps(f, die):
            _apply(f, src, dst)
            val = 1 + _max_usable(f, rest, memo)
            _undo(f, src, dst)
            if val > best:
                best = val
                if best == len(remaining):
                    memo[k] = best
                    return best
    memo[k] = best
    return best


def _step_from_rel(player: int, src: int, dst: int, die: int) -> Step:
    return Step(
        to_abs(player, src),
        None if dst == BORNE_OFF else to_abs(player, dst),
        die,
    )


def legal_turns(state: GameState, d1: int, d2: int) -> list[Turn]:
    if state.is_terminal():
        return []
    f = _make_frame(state, d1, d2)
    dice = dice_list(d1, d2)
    leaves: dict[tuple, tuple[tuple[Step, ...], int, int]] = {}
    seen: set = set()
    max_used = 0
    path: list[Step] = []
    first_die: list[int] = []

    def dfs(remaining: tuple[int, ...]) -> None:
        nonlocal max_used
        k = f.key(remaining)
        if k in seen:
            return
        seen.add(k)
        any_move = False
        for die in sorted(set(remaining), reverse=True):
            rest = _remove_one(remaining, die)
            for src, dst in _single_steps(f, die):
                any_move = True
                _apply(f, src, dst)
                path.append(_step_from_rel(f.player, src, dst, die))
                dfs(rest)
                path.pop()
                _undo(f, src, dst)
        if not any_move:
            used = len(path)
            if used > max_used:
                max_used = used
            fk = (tuple(f.my), f.my_off)
            prev = leaves.get(fk)
            if prev is None or used > prev[1]:
                leaves[fk] = (tuple(path), used, path[0].die if path else 0)

    dfs(dice)

    candidates = [(steps, used, fd) for steps, used, fd in leaves.values() if used == max_used]
    if max_used == 1 and d1 != d2:
        big = max(d1, d2)
        with_big = [c for c in candidates if c[2] == big]
        if with_big:
            candidates = with_big

    turns: list[Turn] = []
    for steps, _used, _fd in candidates:
        turns.append(Turn(steps, _replay(state, steps)))
    if not turns:
        turns.append(Turn((), _frame_to_state(_make_frame(state, d1, d2), state)))
    return turns


def _replay(state: GameState, steps: Sequence[Step]) -> GameState:
    p = state.to_move
    f = _Frame.from_state(state)
    f.head_limit = NUM_CHECKERS
    for s in steps:
        src = to_rel(p, s.src)
        dst = BORNE_OFF if s.dst is None else to_rel(p, s.dst)
        _apply(f, src, dst)
    return _frame_to_state(f, state)


def apply_turn(state: GameState, steps: Sequence[Step], d1: int, d2: int) -> GameState:
    builder = TurnBuilder.start(state, d1, d2)
    for s in steps:
        builder = builder.apply(s)
    if not builder.is_complete():
        raise ValueError("turn is not complete: more dice must be played")
    return builder.finish()


@dataclass(frozen=True)
class TurnBuilder:

    state: GameState
    dice: tuple[int, int]
    steps: tuple[Step, ...] = ()
    max_used: int = 0
    required_single_die: Optional[int] = None
    _memo: dict = field(default_factory=dict, compare=False, repr=False)

    @staticmethod
    def start(state: GameState, d1: int, d2: int) -> "TurnBuilder":
        f = _make_frame(state, d1, d2)
        memo: dict = {}
        dice = dice_list(d1, d2)
        max_used = _max_usable(f, dice, memo)
        required = None
        if max_used == 1 and d1 != d2:
            big, small = max(d1, d2), min(d1, d2)
            required = big if _single_steps(f, big) else small
        return TurnBuilder(state, (d1, d2), (), max_used, required, memo)

    def _frame(self) -> tuple[_Frame, tuple[int, ...]]:
        d1, d2 = self.dice
        f = _make_frame(self.state, d1, d2)
        remaining = dice_list(d1, d2)
        p = self.state.to_move
        for s in self.steps:
            src = to_rel(p, s.src)
            dst = BORNE_OFF if s.dst is None else to_rel(p, s.dst)
            _apply(f, src, dst)
            remaining = _remove_one(remaining, s.die)
        return f, remaining

    @property
    def remaining_dice(self) -> tuple[int, ...]:
        return self._frame()[1]

    def board(self) -> tuple[int, ...]:
        return _frame_board(self._frame()[0])

    def off(self) -> tuple[int, int]:
        f, _ = self._frame()
        off = list(self.state.off)
        off[self.state.to_move] = f.my_off
        return (off[0], off[1])

    def legal_steps(self) -> list[Step]:
        f, remaining = self._frame()
        used = len(self.steps)
        need = self.max_used - used
        if need <= 0:
            return []
        out: list[Step] = []
        p = self.state.to_move
        for die in sorted(set(remaining), reverse=True):
            if self.required_single_die is not None and die != self.required_single_die:
                continue
            rest = _remove_one(remaining, die)
            for src, dst in _single_steps(f, die):
                _apply(f, src, dst)
                ok = 1 + _max_usable(f, rest, self._memo) == need
                _undo(f, src, dst)
                if ok:
                    out.append(_step_from_rel(p, src, dst, die))
        return out

    def is_complete(self) -> bool:
        return len(self.steps) == self.max_used

    def apply(self, step: Step) -> "TurnBuilder":
        if step not in self.legal_steps():
            raise ValueError(f"illegal step {step.label()} (die {step.die})")
        return TurnBuilder(
            self.state, self.dice, self.steps + (step,), self.max_used,
            self.required_single_die, self._memo,
        )

    def undo(self) -> "TurnBuilder":
        if not self.steps:
            return self
        return TurnBuilder(
            self.state, self.dice, self.steps[:-1], self.max_used,
            self.required_single_die, self._memo,
        )

    def finish(self) -> GameState:
        if not self.is_complete():
            raise ValueError("turn is not complete")
        return _replay(self.state, self.steps)


def steps_from_dicts(items: Iterable[dict]) -> list[Step]:
    return [Step(int(d["src"]), None if d["dst"] is None else int(d["dst"]), int(d["die"])) for d in items]


def iter_rolls() -> Iterator[tuple[int, int, float]]:
    for a in range(1, 7):
        for b in range(a, 7):
            yield (b, a, (1 if a == b else 2) / 36.0)


ALL_ROLLS: tuple[tuple[int, int, float], ...] = tuple(iter_rolls())
