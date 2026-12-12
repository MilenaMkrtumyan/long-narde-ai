#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from narde.experiments.arena import run_match


def parse(spec: str) -> dict:
    parts = spec.split(":")
    algo = parts[0]
    if algo in ("expectiminimax", "expectiminimax_pruned"):
        return {"algorithm": algo, "depth": int(parts[1]) if len(parts) > 1 else 2}
    if algo == "mcts":
        return {"algorithm": "mcts", "simulations": int(parts[1]) if len(parts) > 1 else 300,
                "playout_limit": int(parts[2]) if len(parts) > 2 else 0}
    if algo == "random":
        return {"algorithm": "random"}
    raise SystemExit(f"unknown agent {spec!r}")


def main() -> None:
    ap = argparse.ArgumentParser(description=(
        "Play repeated AI-vs-AI games.\n\n"
        "Agent syntax: expectiminimax:<depth> | expectiminimax_pruned:<depth> | "
        "mcts:<simulations>[:<playout cutoff>] | random\n\n"
        "Example: python3 scripts/run_arena.py --a expectiminimax_pruned:2 --b mcts:300 --games 20"), formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--a", required=True)
    ap.add_argument("--b", required=True)
    ap.add_argument("--games", type=int, default=10)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--no-pruning-measure", action="store_true")
    args = ap.parse_args()
    t0 = time.time()

    def on_game(rec: dict) -> None:
        print(f"  game {rec['game']:3d}  White={rec['white']:<40s} winner={rec['winner_is']}  "
              f"turns={rec['plies']}  points={rec['points']}", flush=True)

    res = run_match(parse(args.a), parse(args.b), args.games, args.seed,
                    not args.no_pruning_measure, on_game=on_game)
    out = ROOT / "results"
    out.mkdir(exist_ok=True)
    name = f"arena_{args.a.replace(':', '-')}_vs_{args.b.replace(':', '-')}_{args.games}g_seed{args.seed}.json"
    (out / name).write_text(json.dumps(res, indent=1, default=str))
    print(f"\n{args.games} games in {time.time() - t0:.0f} s → results/{name}")
    for a in res["agents"]:
        lo, hi = a["win_rate_ci95"]
        print(f"  {a['name']:45s} wins {a['wins']:3d}  win rate {a['win_rate']:.1%} (95% CI {lo:.0%}–{hi:.0%})  "
              f"mean {a['time_ms']['mean']:.0f} ms/move  mean work {a['work']['mean']:.0f}")
        if "pruning" in a:
            p = a["pruning"]
            print(f"      pruning efficiency {p['efficiency_percent']:.1f}% on {p['positions']} positions, "
                  f"value mismatches {p['value_mismatches']}")


if __name__ == "__main__":
    main()
