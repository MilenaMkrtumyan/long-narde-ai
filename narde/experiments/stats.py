from __future__ import annotations

import math
from typing import Iterable, Optional


def summary(values: Iterable[float]) -> dict:
    xs = [float(v) for v in values]
    if not xs:
        return {"n": 0, "mean": None, "min": None, "max": None, "median": None, "std": None}
    xs_sorted = sorted(xs)
    n = len(xs)
    mean = sum(xs) / n
    mid = n // 2
    median = xs_sorted[mid] if n % 2 else (xs_sorted[mid - 1] + xs_sorted[mid]) / 2
    std = math.sqrt(sum((x - mean) ** 2 for x in xs) / (n - 1)) if n > 1 else 0.0
    return {"n": n, "mean": mean, "min": xs_sorted[0], "max": xs_sorted[-1], "median": median, "std": std}


def wilson_interval(successes: float, n: int, z: float = 1.96) -> tuple[Optional[float], Optional[float]]:
    if n == 0:
        return (None, None)
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def pruning_efficiency(nodes_plain: float, nodes_pruned: float) -> Optional[float]:
    if nodes_plain <= 0:
        return None
    return (nodes_plain - nodes_pruned) / nodes_plain * 100.0
