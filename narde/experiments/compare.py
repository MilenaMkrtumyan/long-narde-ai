from __future__ import annotations

import math
from typing import Optional

from ..ai import describe, make_agent
from ..ai.base import ProgressFn, SearchResult, StopFn
from ..engine import GameState
from .stats import pruning_efficiency


def compare_algorithms(state: GameState, dice: tuple[int, int], specs: list[dict],
                       seed: int = 0, progress: Optional[ProgressFn] = None,
                       should_stop: Optional[StopFn] = None) -> dict:
    results: list[SearchResult] = []
    n = len(specs)
    for i, spec in enumerate(specs):
        agent = make_agent(spec)

        def sub_progress(frac: float, msg: str, i=i) -> None:
            if progress is not None:
                progress((i + frac) / n, f"{describe(spec)}: {msg}")

        results.append(agent.choose(state, dice, progress=sub_progress, should_stop=should_stop, seed=seed))
    out = {
        "state": state.to_dict(),
        "dice": list(dice),
        "results": [dict(r.to_dict(), name=describe(s)) for r, s in zip(results, specs)],
        "explanations": explain(results, specs),
    }
    eff = _pruning_pair(results, specs)
    if eff is not None:
        out["pruning_efficiency"] = eff
    return out


def _pruning_pair(results: list[SearchResult], specs: list[dict]) -> Optional[dict]:
    plain = [(r, s) for r, s in zip(results, specs) if s["algorithm"] == "expectiminimax"]
    pruned = [(r, s) for r, s in zip(results, specs) if s["algorithm"] == "expectiminimax_pruned"]
    for rp, sp in plain:
        for rq, sq in pruned:
            if sp.get("depth") == sq.get("depth"):
                return {
                    "depth": sp.get("depth"),
                    "nodes_plain": rp.stats["nodes"],
                    "nodes_pruned": rq.stats["nodes"],
                    "efficiency_percent": pruning_efficiency(rp.stats["nodes"], rq.stats["nodes"]),
                    "same_value": abs(rp.value - rq.value) < 1e-9,
                    "time_plain_ms": rp.time_ms,
                    "time_pruned_ms": rq.time_ms,
                }
    return None


def _cand(result: SearchResult, label: str):
    for c in result.candidates:
        if c.turn.label() == label:
            return c
    return None


def _fmt_value(result: SearchResult, label: str) -> str:
    c = _cand(result, label)
    if c is None:
        return "n/a"
    if c.visits is not None:
        if not c.visits:
            return "never simulated"
        return f"{c.win_probability:.1%} win rate over {c.visits} playouts"
    prefix = "≤ " if c.bound == "upper" else ""
    return f"value {prefix}{c.value:+.3f} (≈{prefix}{c.win_probability:.1%} win)"


def explain(results: list[SearchResult], specs: list[dict]) -> list[str]:
    notes: list[str] = []
    if len(results) < 2:
        return notes
    for i in range(len(results)):
        for j in range(i + 1, len(results)):
            notes.append(_explain_pair(results[i], specs[i], results[j], specs[j]))
    algos = {s["algorithm"] for s in specs}
    moves = {r.turn.label() for r in results}
    if len(moves) > 1 and "mcts" in algos and algos & {"expectiminimax", "expectiminimax_pruned"}:
        notes.append("In general: expectiminimax considers every roll exactly but only a few turns ahead and "
                     "trusts the evaluation function at the horizon; MCTS follows games to the end but only "
                     "through randomly sampled playouts, so the two can legitimately prefer different moves.")
    return notes


def _explain_pair(a: SearchResult, sa: dict, b: SearchResult, sb: dict) -> str:
    na, nb = describe(sa), describe(sb)
    ma, mb = a.turn.label(), b.turn.label()
    speed = (f"{na} took {a.time_ms:,.0f} ms for {a.work:,} {_unit(sa)}; "
             f"{nb} took {b.time_ms:,.0f} ms for {b.work:,} {_unit(sb)}.")
    if ma == mb:
        return f"{na} and {nb} agree on {ma}. {speed}"
    parts = [f"{na} chose {ma}, {nb} chose {mb}."]
    parts.append(f"{na} rates its own move at {_fmt_value(a, ma)} and {nb}'s move at {_fmt_value(a, mb)}.")
    parts.append(f"{nb} rates its own move at {_fmt_value(b, mb)} and {na}'s move at {_fmt_value(b, ma)}.")
    for res, spec, mine, theirs, name in ((a, sa, ma, mb, na), (b, sb, mb, ma, nb)):
        c1, c2 = _cand(res, mine), _cand(res, theirs)
        if c1 is None or c2 is None:
            continue
        if c1.visits is not None and c1.visits and c2.visits:
            se = math.sqrt(_var(c1.win_probability, c1.visits) + _var(c2.win_probability, c2.visits))
            diff = c1.win_probability - c2.win_probability
            if abs(diff) < 2 * se:
                parts.append(f"For {name} the gap ({diff:+.1%}) is within two standard errors "
                             f"(±{2 * se:.1%}): with this many simulations the two moves are statistically "
                             "indistinguishable, so sampling noise can explain the disagreement.")
            else:
                parts.append(f"For {name} the gap ({diff:+.1%}) exceeds two standard errors "
                             f"(±{2 * se:.1%}), so it is a real preference under random playouts.")
        elif c1.value is not None and c2.value is not None:
            if c2.bound == "upper":
                parts.append(f"{name} pruned {theirs}: it proved that move cannot beat {mine} "
                             f"at depth {spec.get('depth')}, without computing its exact value.")
            else:
                gap = c1.value - c2.value
                parts.append(f"For {name} the difference is {gap:.3f} in value "
                             f"(≈{gap / 2:.1%} win probability) at depth {spec.get('depth')}"
                             + ("; such a small gap can easily flip with deeper search." if gap < 0.02 else "."))
    parts.append(speed)
    return " ".join(parts)


def _var(p: float, n: int) -> float:
    return p * (1 - p) / n


def _unit(spec: dict) -> str:
    return "simulations" if spec["algorithm"] == "mcts" else ("nodes" if spec["algorithm"] != "random" else "moves")
