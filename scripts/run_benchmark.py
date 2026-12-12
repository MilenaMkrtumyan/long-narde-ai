#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from narde.experiments.benchmark import rows_to_csv, run_benchmark


def main() -> None:
    ap = argparse.ArgumentParser(description=(
        "Run the shared-instance benchmark and write results/benchmark_<seed>_<n>inst.json and .csv.\n\n"
        "Example: python3 scripts/run_benchmark.py --per-phase 12 --depth 3 --sims 500 --reference 2"), formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--per-phase", type=int, default=12, help="instances per game phase (3 phases)")
    ap.add_argument("--seed", type=int, default=2024)
    ap.add_argument("--depth", type=int, default=2, help="expectiminimax depth (both variants)")
    ap.add_argument("--sims", type=int, default=300, help="MCTS simulations")
    ap.add_argument("--cutoff", type=int, default=0, help="MCTS playout cutoff (0 = full games)")
    ap.add_argument("--reference", type=int, default=2, help="reference depth for decision loss (0 = none)")
    args = ap.parse_args()

    specs = [
        {"algorithm": "expectiminimax", "depth": args.depth},
        {"algorithm": "expectiminimax_pruned", "depth": args.depth},
        {"algorithm": "mcts", "simulations": args.sims, "playout_limit": args.cutoff},
    ]
    t0 = time.time()
    last = [0.0]

    def progress(frac: float, msg: str) -> None:
        if time.time() - last[0] > 2 or frac >= 1:
            last[0] = time.time()
            print(f"  {frac:6.1%}  {msg}", flush=True)

    res = run_benchmark(specs, args.per_phase, args.seed, args.reference or None, 0, progress)
    out = ROOT / "results"
    out.mkdir(exist_ok=True)
    n = args.per_phase * 3
    stem = f"benchmark_seed{args.seed}_{n}inst_d{args.depth}_s{args.sims}"
    (out / f"{stem}.json").write_text(json.dumps(res, indent=1, default=str))
    (out / f"{stem}.csv").write_text(rows_to_csv(res["rows"]))

    print(f"\nFinished {n} instances in {time.time() - t0:.0f} s  →  results/{stem}.json/.csv\n")
    S = res["summary"]
    print(f"{'algorithm':42s} {'mean ms':>10s} {'max ms':>10s} {'mean work':>12s} {'match ref':>10s} {'mean loss':>10s}")
    for name in res["algorithms"]:
        b = S["by_algorithm"][name]
        loss = b.get("decision_loss", {}).get("mean")
        print(f"{name:42s} {b['time_ms']['mean']:10.1f} {b['time_ms']['max']:10.1f} {b['work']['mean']:12.0f} "
              f"{b.get('matches_reference', float('nan')):10.2%} {loss if loss is not None else float('nan'):10.4f}")
    print("\nBy phase (mean ms / mean work):")
    for phase, d in S["by_phase"].items():
        cells = "  ".join(f"{k.split(' (')[0][:22]}: {v['time_ms']['mean']:.0f} ms / {v['work']['mean']:.0f}" for k, v in d.items())
        print(f"  {phase:11s} {cells}")
    if S.get("pruning"):
        p = S["pruning"]
        print("\nPruning efficiency (%):", {k: round(v["mean"], 1) for k, v in p.items() if isinstance(v, dict)},
              f"identical values {p.get('identical_values')}/{p.get('instances')}")
    print("Agreement:", {k: f"{v['agree']}/{v['n']}" for k, v in S["agreement"].items()})


if __name__ == "__main__":
    main()
