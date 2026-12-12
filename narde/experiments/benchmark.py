from __future__ import annotations

import csv
import io
from typing import Callable, Optional

from ..ai import ExpectiminimaxAgent, describe, make_agent
from ..ai.base import StopFn
from .positions import PHASES, TestInstance, build_test_suite
from .stats import pruning_efficiency, summary

DEFAULT_SPECS = [
    {"algorithm": "expectiminimax", "depth": 2},
    {"algorithm": "expectiminimax_pruned", "depth": 2},
    {"algorithm": "mcts", "simulations": 300, "playout_limit": 0},
]


def run_benchmark(specs: list[dict], per_phase: int = 12, base_seed: int = 2024,
                  reference_depth: Optional[int] = 2, mcts_seed: int = 0,
                  progress: Optional[Callable[[float, str], None]] = None,
                  should_stop: Optional[StopFn] = None) -> dict:
    suite = build_test_suite(per_phase, base_seed)
    names = [describe(s) for s in specs]
    rows: list[dict] = []
    total = len(suite) * (len(specs) + (1 if reference_depth else 0))
    done = 0

    def tick(msg: str) -> None:
        nonlocal done
        done += 1
        if progress is not None:
            progress(done / total, msg)

    instance_info = []
    for inst in suite:
        ref_values = None
        if reference_depth:
            ref = ExpectiminimaxAgent(depth=reference_depth, record_tree=False).choose(
                inst.state, inst.dice, should_stop=should_stop)
            ref_values = {c.turn.label(): c.value for c in ref.candidates}
            ref_best = max(ref_values.values())
            tick(f"{inst.id}: reference")
        results = {}
        for spec, name in zip(specs, names):
            agent = make_agent(spec, record_tree=False)
            res = agent.choose(inst.state, inst.dice, should_stop=should_stop, seed=mcts_seed + inst.seed)
            label = res.turn.label()
            row = {
                "instance": inst.id, "phase": inst.phase, "algorithm": name,
                "dice": f"{inst.dice[0]}-{inst.dice[1]}", "legal_turns": res.stats.get("legal_turns"),
                "move": label, "own_estimate": res.win_probability,
                "time_ms": res.time_ms, "work": res.work,
                "nodes": res.stats.get("nodes"), "simulations": res.stats.get("simulations"),
            }
            if ref_values is not None:
                v = ref_values.get(label)
                row["decision_loss"] = None if v is None else max(0.0, ref_best - v)
                row["matches_reference"] = (v is not None and ref_best - v < 1e-9)
            rows.append(row)
            results[name] = res
            tick(f"{inst.id}: {name}")
        info = {"instance": inst.id, "phase": inst.phase, "dice": list(inst.dice),
                "legal_turns": len(next(iter(results.values())).candidates)}
        plain = [(s, r) for s, r in zip(specs, results.values()) if s["algorithm"] == "expectiminimax"]
        pruned = [(s, r) for s, r in zip(specs, results.values()) if s["algorithm"] == "expectiminimax_pruned"]
        for sp, rp in plain:
            for sq, rq in pruned:
                if sp.get("depth") == sq.get("depth"):
                    info["pruning_efficiency"] = pruning_efficiency(rp.stats["nodes"], rq.stats["nodes"])
                    info["same_value"] = abs(rp.value - rq.value) < 1e-9
        moves = [r.turn.label() for r in results.values()]
        info["all_agree"] = len(set(moves)) == 1
        instance_info.append(info)

    return {
        "instances": [i.to_dict() for i in suite],
        "rows": rows,
        "per_instance": instance_info,
        "summary": summarize(rows, names, instance_info),
        "algorithms": names,
        "specs": specs,
        "reference_depth": reference_depth,
        "per_phase": per_phase,
        "base_seed": base_seed,
    }


def summarize(rows: list[dict], names: list[str], instance_info: list[dict]) -> dict:
    out: dict = {"by_algorithm": {}, "by_phase": {}, "pruning": {}, "agreement": {}}
    for name in names:
        rs = [r for r in rows if r["algorithm"] == name]
        out["by_algorithm"][name] = _block(rs)
        for phase in PHASES:
            out["by_phase"].setdefault(phase, {})[name] = _block([r for r in rs if r["phase"] == phase])
    for phase in list(PHASES) + ["all"]:
        effs = [i["pruning_efficiency"] for i in instance_info
                if "pruning_efficiency" in i and (phase == "all" or i["phase"] == phase)]
        if effs:
            out["pruning"][phase] = summary(effs)
    if any("same_value" in i for i in instance_info):
        out["pruning"]["identical_values"] = sum(1 for i in instance_info if i.get("same_value"))
        out["pruning"]["instances"] = sum(1 for i in instance_info if "same_value" in i)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            ma = {r["instance"]: r["move"] for r in rows if r["algorithm"] == a}
            mb = {r["instance"]: r["move"] for r in rows if r["algorithm"] == b}
            common = [k for k in ma if k in mb]
            agree = sum(1 for k in common if ma[k] == mb[k])
            out["agreement"][f"{a} | {b}"] = {"agree": agree, "n": len(common),
                                              "rate": agree / len(common) if common else None}
    return out


def _block(rs: list[dict]) -> dict:
    d = {
        "n": len(rs),
        "time_ms": summary(r["time_ms"] for r in rs),
        "work": summary(r["work"] for r in rs),
    }
    losses = [r["decision_loss"] for r in rs if r.get("decision_loss") is not None]
    if losses:
        d["decision_loss"] = summary(losses)
        d["matches_reference"] = sum(1 for r in rs if r.get("matches_reference")) / len(rs)
    return d


def rows_to_csv(rows: list[dict]) -> str:
    if not rows:
        return ""
    buf = io.StringIO()
    keys = list(rows[0].keys())
    w = csv.DictWriter(buf, fieldnames=keys)
    w.writeheader()
    for r in rows:
        w.writerow(r)
    return buf.getvalue()


__all__ = ["run_benchmark", "summarize", "rows_to_csv", "DEFAULT_SPECS", "TestInstance"]
