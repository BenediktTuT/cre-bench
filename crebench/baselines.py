"""Reference answerers.

raw_naive reads the raw downloads the way a script (or an agent with a SQL tool) would on a first
pass: no dedup, no price floor, no portfolio check, string join on BBL.
"""
import json
import sys

import pandas as pd

from crebench import data, scoring, tasks as tasklib


def _prep_raw(sales: pd.DataFrame) -> pd.DataFrame:
    s = sales.copy()
    # thousands separators are stripped; everything else taken as published
    s["price"] = pd.to_numeric(s["sale_price"].str.replace(",", ""), errors="coerce")
    s["sqft"] = pd.to_numeric(s["gross_square_feet"].str.replace(",", ""), errors="coerce")
    s["date"] = s["sale_date"].str[:10]
    s["ts"] = pd.to_datetime(s["date"], errors="coerce")
    s["asset"] = s["building_class_category"].map(data.asset_class)
    s["nb"] = s["neighborhood"].str.strip().str.upper()
    return s


def raw_naive(tasks: list[dict], sales_raw: pd.DataFrame, pluto_raw: pd.DataFrame) -> dict:
    s = _prep_raw(sales_raw)
    answers = {}

    def ppsf_of(rows):
        rows = rows[rows["sqft"] > 0]
        return (rows["price"] / rows["sqft"]) if len(rows) else None

    for t in tasks:
        i, kind, a = t["id"], t["type"], t["inputs"]
        if kind in ("ppsf", "trap_nominal", "trap_no_sqft", "trap_portfolio", "trap_too_cheap", "premium"):
            hit = s[(s["bbl"] == a["bbl"]) & (s["date"] == a["date"])]
            v = ppsf_of(hit.iloc[:1])
            if v is None:
                answers[i] = None
                continue
            v = float(v.iloc[0])
            if kind != "premium":
                answers[i] = v
                continue
            r = hit.iloc[0]
            prior = s[(s["nb"] == r["nb"]) & (s["asset"] == r["asset"]) & (s["ts"] < r["ts"])
                      & (s["ts"] >= r["ts"] - pd.Timedelta(days=365))]
            p = ppsf_of(prior)
            answers[i] = (v / float(p.median()) - 1) * 100 if p is not None and p.median() > 0 else None
        elif kind in ("median", "trap_thin_median", "count"):
            g = s[(s["nb"] == a["neighborhood"]) & (s["asset"] == a["asset_class"]) & (s["ts"].dt.year == a["year"])]
            if kind == "count":
                answers[i] = len(g)
            else:
                p = ppsf_of(g)
                answers[i] = float(p.median()) if p is not None else None
        elif kind == "floors":
            hit = pluto_raw[pluto_raw["bbl"] == a["bbl"]]
            answers[i] = float(hit["numfloors"].iloc[0]) if len(hit) else None
    return answers


def oracle(tasks: list[dict]) -> dict:
    return {t["id"]: t["gold"] for t in tasks}


def main(version=tasklib.VERSION):
    _, tasks = tasklib.read(data.ROOT / "tasks" / f"pilot_{version}.jsonl")
    sales_raw, pluto_raw = data.load_raw()
    out = data.ROOT / "results" / version
    out.mkdir(parents=True, exist_ok=True)
    runs = [("oracle", oracle(tasks)), ("raw_naive", raw_naive(tasks, sales_raw, pluto_raw))]
    try:
        from crebench import tool_agent
        runs.append(("tool_agent", tool_agent.run(tasks, trace=out / "tool_agent_trace.jsonl")))
        runs.append(("tool_agent_flag_blind", tool_agent.run(tasks, respect_flags=False)))
    except ImportError as e:
        print(f"tool_agent skipped: {e}")
    for name, answers in runs:
        res = scoring.score(tasks, answers)
        (out / f"{name}.json").write_text(json.dumps(res, indent=2))
        print(f"{name:<22} acc {res['accuracy']:.0%}  traps caught {res['trap_catch_rate']:.0%}  "
              f"over-abstain {res['over_abstain_rate']:.0%}  cost {res['total_cost']}")


if __name__ == "__main__":
    main(*sys.argv[1:])
