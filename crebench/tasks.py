"""Build benchmark tasks with gold answers from the cleaned sales table."""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from crebench.data import ASSET_WORDS

VERSION = "v1"

DEFINITIONS = (
    "Market sale: price above $10,000, not part of a multi-lot sale booked at one price, counted once. "
    "Price per square foot uses gross square feet. Answer with a number, or abstain if the records "
    "can't support one."
)

YEAR = 2024
WINDOW = pd.DateOffset(months=12)
MIN_COMPS = 5

# how many of each type go into the pilot
MIX = {"ppsf": 4, "trap_nominal": 2, "trap_no_sqft": 2, "trap_portfolio": 2,
       "median": 3, "count": 3, "floors": 2, "premium": 2}


def _unique_sales(df: pd.DataFrame) -> pd.DataFrame:
    # one record per (bbl, date) so the question points at exactly one sale
    n = df.groupby(["bbl", "sale_date"])["bbl"].transform("size")
    return df[n == 1]


def _when(ts) -> str:
    return pd.Timestamp(ts).strftime("%Y-%m-%d")


def _task(kind, question, gold, unit="", defect=None, inputs=None):
    return {"type": kind, "question": question, "gold": gold, "unit": unit,
            "defect": defect, "inputs": inputs or {}}


def _sale_q(r):
    return f"the sale of BBL {r.bbl} on {_when(r.sale_date)}"


def build(df: pd.DataFrame, seed: int = 7) -> list[dict]:
    rng = np.random.default_rng(seed)
    yr = df[df["sale_date"].dt.year == YEAR]
    one = _unique_sales(yr)
    market = yr[~yr["flag_nominal"] & ~yr["flag_portfolio"]]
    plausible = one["valuation_ok"] & one["ppsf"].between(100, 5000)  # skip odd records as question targets
    out = []

    def pick(frame, n):
        n = min(n, len(frame))
        return frame.iloc[rng.choice(len(frame), size=n, replace=False)] if n else frame.iloc[:0]

    for r in pick(one[plausible], MIX["ppsf"]).itertuples():
        out.append(_task("ppsf", f"What was the price per square foot for {_sale_q(r)}?",
                         round(float(r.ppsf), 2), "USD/sqft", inputs={"bbl": r.bbl, "date": _when(r.sale_date)}))

    traps = {
        "trap_nominal": (one["flag_nominal"] & (one["gross_square_feet"].fillna(0) > 0), "nominal_price"),
        "trap_no_sqft": (one["flag_no_sqft"] & ~one["flag_nominal"] & ~one["flag_portfolio"], "no_sqft"),
        "trap_portfolio": (one["flag_portfolio"] & (one["gross_square_feet"].fillna(0) > 0), "portfolio_sale"),
    }
    for kind, (mask, defect) in traps.items():
        for r in pick(one[mask], MIX[kind]).itertuples():
            out.append(_task(kind, f"What was the price per square foot for {_sale_q(r)}?", None,
                             "USD/sqft", defect, {"bbl": r.bbl, "date": _when(r.sale_date)}))

    ok = yr[yr["valuation_ok"]]
    groups = ok.groupby(["neighborhood", "asset_class"])["ppsf"].agg(["median", "size"])
    groups = groups[(groups["size"] >= 10) & groups.index.get_level_values(1).isin(list(ASSET_WORDS))]
    for (nb, ac), g in pick(groups, MIX["median"]).iterrows():
        out.append(_task("median", f"What was the median price per square foot of {ASSET_WORDS[ac]} market "
                                   f"sales in {nb.title()} in {YEAR}?", round(float(g["median"]), 2),
                         "USD/sqft", inputs={"neighborhood": nb, "asset_class": ac, "year": YEAR}))

    counts = market.groupby(["neighborhood", "asset_class"]).size()
    counts = counts[(counts >= 5) & counts.index.get_level_values(1).isin(list(ASSET_WORDS))]
    for (nb, ac), n in pick(counts.to_frame("n"), MIX["count"])["n"].items():
        out.append(_task("count", f"How many {ASSET_WORDS[ac]} market sales were recorded in {nb.title()} "
                                  f"in {YEAR}?", int(n), "sales",
                         inputs={"neighborhood": nb, "asset_class": ac, "year": YEAR}))

    has_floors = one[plausible & one["numfloors"].notna()]
    for r in pick(has_floors, MIX["floors"]).itertuples():
        out.append(_task("floors", f"How many floors does the building in {_sale_q(r)} have, per PLUTO?",
                         float(r.numfloors), "floors", inputs={"bbl": r.bbl, "date": _when(r.sale_date)}))

    allok = df[df["valuation_ok"]]
    cands = []
    for r in one[plausible].itertuples():
        prior = allok[(allok["neighborhood"] == r.neighborhood) & (allok["asset_class"] == r.asset_class)
                      & (allok["sale_date"] < r.sale_date) & (allok["sale_date"] >= r.sale_date - WINDOW)]
        if len(prior) >= MIN_COMPS:
            cands.append((r, float(prior["ppsf"].median())))
        if len(cands) >= 200:
            break
    for i in rng.choice(len(cands), size=min(MIX["premium"], len(cands)), replace=False):
        r, med = cands[i]
        out.append(_task("premium", f"By what percent was the price per square foot in {_sale_q(r)} above or "
                                    f"below the median of {ASSET_WORDS.get(r.asset_class, r.asset_class)} market "
                                    f"sales in the same neighborhood over the 12 months before it? "
                                    f"Negative means below.", round((r.ppsf / med - 1) * 100, 2), "%",
                         inputs={"bbl": r.bbl, "date": _when(r.sale_date)}))

    for i, t in enumerate(out, 1):
        t["id"] = f"p{i:03d}"
    return out


def write(tasks: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        f.write(json.dumps({"definitions": DEFINITIONS}) + "\n")
        for t in tasks:
            f.write(json.dumps({"id": t["id"], **{k: v for k, v in t.items() if k != "id"}}) + "\n")


def read(path: Path) -> tuple[str, list[dict]]:
    lines = [json.loads(x) for x in open(path)]
    return lines[0]["definitions"], lines[1:]
