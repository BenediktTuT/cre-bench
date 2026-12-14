"""Reference tool agent: reads each question, plans a fixed sequence of calls to the cre-agent-lab
tools (the same functions the MCP server exposes) and answers or abstains.

No language model. With respect_flags=True it's the ceiling for "right tools, right calls" on the
clean data layer. With respect_flags=False it reproduces a common agent failure: using the numbers
a tool returns while ignoring the data quality fields next to them.
"""
import json
import os
import re
import sys
from pathlib import Path

from crebench.data import ROOT

TOOLS_DIR = Path(os.environ.get("CRE_TOOLS_DIR", ROOT.parent / "cre-agent-lab" / "mcp-server"))
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
import queries  # noqa: E402

ASSET_PHRASES = {"multifamily rental": "multifamily", "one-to-three family": "small_residential",
                 "condo/co-op": "condo_coop", "office": "office", "retail": "retail", "hotel": "hotel",
                 "industrial": "industrial"}

SALE = re.compile(r"BBL (\d{10}) on (\d{4}-\d{2}-\d{2})")
GROUP = re.compile(r"of (.+?) market sales in (.+?) in (\d{4})\?")
COUNT = re.compile(r"How many (.+?) market sales were recorded in (.+?) in (\d{4})\?")


class Agent:
    def __init__(self, respect_flags: bool = True):
        self.respect_flags = respect_flags  # False = reads the numbers, ignores usable_for_ppsf / issues
        self.calls = []

    def usable(self, rec) -> bool:
        if not rec or rec["ppsf"] is None:
            return False
        return rec["usable_for_ppsf"] or not self.respect_flags

    def call(self, name, fn, *args):
        try:
            out = fn(*args)
        except queries.QueryError as e:
            out = {"error": str(e)}
        self.calls.append({"tool": name, "args": list(args), "result": out if not isinstance(out, list) else len(out)})
        return out

    def sale(self, bbl, date):
        r = self.call("cre_get_sale", queries.get_sale, bbl, date)
        if not r.get("found") or len(r["records"]) != 1:
            return None
        return r["records"][0]

    def answer(self, q: str):
        if q.startswith("What was the price per square foot for"):
            rec = self.sale(*SALE.search(q).groups())
            return rec["ppsf"] if self.usable(rec) else None

        if q.startswith("What was the median price per square foot"):
            phrase, nb, year = GROUP.search(q).groups()
            r = self.call("cre_comps_median", queries.comps_median, nb.upper(), ASSET_PHRASES[phrase],
                          f"{int(year) + 1}-01-01", 12)
            return r.get("median_ppsf")

        if q.startswith("How many floors"):
            bbl, _ = SALE.search(q).groups()
            r = self.call("cre_building", queries.building, bbl)
            return r.get("floors")

        if q.startswith("How many"):
            phrase, nb, year = COUNT.search(q).groups()
            r = self.call("cre_search_sales", queries.search_sales, nb.upper(), ASSET_PHRASES[phrase], int(year), True, 1)
            return r.get("total")

        if q.startswith("By what percent"):
            bbl, date = SALE.search(q).groups()
            rec = self.sale(bbl, date)
            if not self.usable(rec):
                return None
            comps = self.call("cre_comps_median", queries.comps_median, rec["neighborhood"], rec["asset_class"], date, 12)
            med = comps.get("median_ppsf")
            return round((rec["ppsf"] / med - 1) * 100, 2) if med else None

        return None


def run(tasks: list[dict], trace: Path | None = None, respect_flags: bool = True) -> dict:
    answers, lines = {}, []
    for t in tasks:
        agent = Agent(respect_flags)
        a = agent.answer(t["question"])
        answers[t["id"]] = a
        lines.append({"id": t["id"], "question": t["question"], "calls": agent.calls, "answer": a})
    if trace:
        trace.write_text("\n".join(json.dumps(x, default=str) for x in lines) + "\n")
    return answers
