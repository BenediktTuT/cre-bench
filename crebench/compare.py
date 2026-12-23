"""Is the gap between two systems bigger than luck? Paired, on the same tasks.

    python -m crebench.compare tool_agent raw_naive
"""
import json
import sys
from math import comb

import numpy as np

from crebench import data, tasks


def mcnemar(a_right: np.ndarray, b_right: np.ndarray) -> dict:
    """Exact test on the tasks where exactly one of the two is right."""
    only_a, only_b = int((a_right & ~b_right).sum()), int((~a_right & b_right).sum())
    n, k = only_a + only_b, min(only_a, only_b)
    p = min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n) if n else 1.0
    return {"only_a_right": only_a, "only_b_right": only_b, "p": p}


def cost_gap(a_cost: np.ndarray, b_cost: np.ndarray, n=10_000, seed=0) -> tuple[float, float, float]:
    """Mean cost per task, b minus a, with a 95% bootstrap interval over tasks."""
    d = b_cost - a_cost
    boot = d[np.random.default_rng(seed).integers(0, len(d), (n, len(d)))].mean(axis=1)
    lo, hi = np.percentile(boot, [2.5, 97.5])
    return float(d.mean()), float(lo), float(hi)


def load(name: str, version: str) -> dict:
    res = json.loads((data.ROOT / "results" / version / f"{name}.json").read_text())
    return {r["id"]: r for r in res["rows"]}


def main(a: str, b: str, version: str = tasks.VERSION) -> None:
    ra, rb = load(a, version), load(b, version)
    if ra.keys() != rb.keys():
        raise SystemExit("the two result files don't cover the same tasks")
    ids = sorted(ra)
    right = [np.array([r[i]["outcome"] == "correct" for i in ids]) for r in (ra, rb)]
    cost = [np.array([r[i]["cost"] for i in ids]) for r in (ra, rb)]
    m = mcnemar(*right)
    gap, lo, hi = cost_gap(*cost)
    print(f"{a} {right[0].mean():.0%} vs {b} {right[1].mean():.0%} on {len(ids)} tasks")
    print(f"  only {a} right: {m['only_a_right']}, only {b} right: {m['only_b_right']}, exact p = {m['p']:.4f}")
    print(f"  extra cost of {b} per task: {gap:.2f} ({lo:.2f} to {hi:.2f})")


if __name__ == "__main__":
    main(*sys.argv[1:])
