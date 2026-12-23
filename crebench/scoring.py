"""Score answers against gold. Errors are weighted by what they'd cost an analyst."""

TOLERANCE = 0.01  # relative, for non-count answers
TOLERANCE_PCT = 0.5  # percentage points, for % answers. 0.54% vs 0.53% is rounding, not an error

# v0 cost units, see README
COST = {"correct": 0, "over_abstain": 1, "wrong": 3, "wrong_scale": 7, "answered_trap": 10}


def grade(task: dict, answer) -> tuple[str, float]:
    """answer: a number, or None for abstain."""
    gold = task["gold"]
    if gold is None:
        return ("correct", 0.0) if answer is None else ("answered_trap", COST["answered_trap"])
    if answer is None:
        return "over_abstain", COST["over_abstain"]
    if task["type"] == "count":
        ok = int(round(answer)) == gold
        rel = abs(answer - gold) / max(abs(gold), 1)
    else:
        rel = abs(answer - gold) / max(abs(gold), 1e-9)
        ok = rel <= TOLERANCE or (task.get("unit") == "%" and abs(answer - gold) <= TOLERANCE_PCT)
    if ok:
        return "correct", 0.0
    return "wrong", COST["wrong"] + COST["wrong_scale"] * min(rel, 1.0)


def score(tasks: list[dict], answers: dict) -> dict:
    rows = []
    for t in tasks:
        outcome, cost = grade(t, answers.get(t["id"]))
        rows.append({"id": t["id"], "type": t["type"], "outcome": outcome, "cost": round(cost, 3)})
    n = len(rows)
    traps = [r for r in rows if r["type"].startswith("trap")]
    valued = [r for r in rows if not r["type"].startswith("trap")]
    return {
        "n": n,
        "accuracy": round(sum(r["outcome"] == "correct" for r in rows) / n, 3) if n else None,
        "trap_catch_rate": round(sum(r["outcome"] == "correct" for r in traps) / len(traps), 3) if traps else None,
        "over_abstain_rate": round(sum(r["outcome"] == "over_abstain" for r in valued) / len(valued), 3)
        if valued else None,
        "total_cost": round(sum(r["cost"] for r in rows), 2),
        "by_type": _by_type(rows),
        "rows": rows,
    }


def _by_type(rows):
    out = {}
    for r in rows:
        d = out.setdefault(r["type"], {"n": 0, "correct": 0})
        d["n"] += 1
        d["correct"] += r["outcome"] == "correct"
    return out
