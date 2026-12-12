from __future__ import annotations

import random
import threading
from dataclasses import dataclass, field
from typing import Optional

from ..ai import describe, make_agent
from ..ai.base import SearchResult
from ..engine import (
    BLACK, PLAYER_NAMES, WHITE, GameState, Step, TurnBuilder, initial_state, legal_turns,
)
from ..evaluation import feature_breakdown


@dataclass
class PlayerSpec:
    kind: str
    spec: Optional[dict] = None

    def label(self) -> str:
        return "Human" if self.kind == "human" else describe(self.spec or {})

    def to_dict(self) -> dict:
        return {"kind": self.kind, "spec": self.spec, "label": self.label()}


@dataclass
class GameSession:
    id: str
    players: tuple[PlayerSpec, PlayerSpec]
    seed: Optional[int] = None
    state: GameState = field(default_factory=initial_state)
    dice: Optional[tuple[int, int]] = None
    builder: Optional[TurnBuilder] = None
    history: list = field(default_factory=list)
    analyses: dict = field(default_factory=dict)
    opening_roll: Optional[tuple[int, int]] = None
    opening_ties: list = field(default_factory=list)
    ai_busy: bool = False
    lock: threading.RLock = field(default_factory=threading.RLock)

    def __post_init__(self) -> None:
        self._rng = random.Random(self.seed)
        ties: list[tuple[int, int]] = []
        while True:
            w, b = self._rng.randint(1, 6), self._rng.randint(1, 6)
            if w != b:
                break
            ties.append((w, b))
        self.opening_roll = (w, b)
        self.opening_ties = ties
        first = WHITE if w > b else BLACK
        self.state = initial_state(first)
        tie_text = "".join(f"tie {x}-{x}, re-roll; " for x, _ in ties)
        self.history.append({
            "kind": "info",
            "text": f"Opening roll: {tie_text}White {w}, Black {b} → {PLAYER_NAMES[first]} moves first "
                    f"and now rolls both dice.",
        })

    def current_player(self) -> PlayerSpec:
        return self.players[self.state.to_move]

    def roll(self) -> tuple[int, int]:
        with self.lock:
            if self.state.is_terminal():
                raise ValueError("the game is over")
            if self.dice is not None:
                raise ValueError("dice already rolled")
            self.dice = (self._rng.randint(1, 6), self._rng.randint(1, 6))
            if self.current_player().kind == "human":
                self.builder = TurnBuilder.start(self.state, *self.dice)
            return self.dice

    def step(self, step: Step) -> None:
        with self.lock:
            self._require_human_turn()
            self.builder = self.builder.apply(step)

    def undo(self) -> None:
        with self.lock:
            self._require_human_turn()
            self.builder = self.builder.undo()

    def reset_turn(self) -> None:
        with self.lock:
            self._require_human_turn()
            self.builder = TurnBuilder.start(self.state, *self.dice)

    def confirm(self) -> None:
        with self.lock:
            self._require_human_turn()
            b = self.builder
            assert b is not None
            if not b.is_complete():
                raise ValueError("you must play every die that can legally be played")
            new_state = b.finish()
            label = ", ".join(s.label() for s in b.steps) or "pass (no legal move)"
            self._commit(new_state, label, "Human", None)

    def _require_human_turn(self) -> None:
        if self.state.is_terminal():
            raise ValueError("the game is over")
        if self.current_player().kind != "human":
            raise ValueError("it is not a human player's turn")
        if self.dice is None or self.builder is None:
            raise ValueError("roll the dice first")

    def ai_choose(self, progress, should_stop) -> dict:
        with self.lock:
            if self.state.is_terminal():
                raise ValueError("the game is over")
            player = self.current_player()
            if player.kind != "ai":
                raise ValueError("it is not an AI player's turn")
            if self.dice is None:
                self.roll()
            state, dice, spec = self.state, self.dice, player.spec or {}
            self.ai_busy = True
        try:
            agent = make_agent(spec)
            seed = self._rng.randint(0, 2**31 - 1)
            result: SearchResult = agent.choose(state, dice, progress=progress,
                                                should_stop=should_stop, seed=seed)
        finally:
            self.ai_busy = False
        with self.lock:
            if self.state is not state:
                raise ValueError("game state changed during the search")
            data = result.to_dict()
            data["name"] = describe(spec)
            data["player"] = state.to_move
            data["position"] = state.to_dict()
            self.analyses[state.to_move] = data
            self._commit(result.turn.result, result.turn.label(), describe(spec), result)
            return data

    def _commit(self, new_state: GameState, label: str, by: str, result: Optional[SearchResult]) -> None:
        p = self.state.to_move
        entry = {
            "kind": "move", "player": p, "player_name": PLAYER_NAMES[p], "by": by,
            "dice": list(self.dice) if self.dice else None, "move": label,
            "turn_number": len([h for h in self.history if h["kind"] == "move"]) + 1,
        }
        if result is not None:
            entry.update({"time_ms": result.time_ms, "work": result.work,
                          "win_probability": result.win_probability})
        self.history.append(entry)
        self.state = new_state
        self.dice = None
        self.builder = None
        if new_state.is_terminal():
            w = new_state.winner()
            pts = new_state.win_points()
            kind = "mars (2 points)" if pts == 2 else "oyn (1 point)"
            self.history.append({"kind": "info", "text": f"{PLAYER_NAMES[w]} wins by {kind}."})

    def view(self) -> dict:
        with self.lock:
            s = self.state
            board = list(s.board)
            off = list(s.off)
            legal_steps = []
            remaining = []
            can_confirm = False
            steps_played = []
            turn_total = None
            if self.builder is not None:
                board = list(self.builder.board())
                off = list(self.builder.off())
                legal_steps = [st.to_dict() for st in self.builder.legal_steps()]
                remaining = list(self.builder.remaining_dice)
                can_confirm = self.builder.is_complete()
                steps_played = [st.to_dict() for st in self.builder.steps]
                turn_total = self.builder.max_used
            elif self.dice is not None:
                from ..engine import dice_list
                remaining = list(dice_list(*self.dice))
            n_turns = len(legal_turns(s, *self.dice)) if (self.dice and not s.is_terminal()) else None
            return {
                "id": self.id,
                "players": [p.to_dict() for p in self.players],
                "state": s.to_dict(),
                "display_board": board,
                "display_off": off,
                "dice": list(self.dice) if self.dice else None,
                "remaining_dice": remaining,
                "legal_steps": legal_steps,
                "steps_played": steps_played,
                "dice_to_use": turn_total,
                "legal_turn_count": n_turns,
                "can_confirm": can_confirm,
                "current_kind": self.current_player().kind,
                "first_turn": s.is_first_turn(),
                "terminal": s.is_terminal(),
                "winner": s.winner(),
                "win_points": s.win_points(),
                "pips": [s.pip_count(WHITE), s.pip_count(BLACK)],
                "features": feature_breakdown(s, s.to_move),
                "history": self.history[-200:],
                "opening_roll": list(self.opening_roll) if self.opening_roll else None,
                "opening_ties": [list(t) for t in self.opening_ties],
                "moves_played": sum(1 for h in self.history if h["kind"] == "move"),
                "analyses": {str(k): v for k, v in self.analyses.items()},
                "ai_busy": self.ai_busy,
            }
