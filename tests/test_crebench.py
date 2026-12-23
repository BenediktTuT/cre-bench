import unittest

import numpy as np
import pandas as pd

from crebench import baselines, compare, scoring, tasks


def fake(seed=0):
    """Raw-like DOF + PLUTO and the matching cleaned table with flags."""
    rng = np.random.default_rng(seed)
    rows, lot = [], 100
    for d in pd.date_range("2023-01-10", "2024-12-10", freq="10D"):
        for nb, cat, base in [("CHELSEA", "08 RENTALS - ELEVATOR APARTMENTS", 1100), ("FASHION", "21 OFFICE BUILDINGS", 800)]:
            lot += 1
            sqft = int(rng.integers(10_000, 60_000))
            rows.append({"borough": "1", "neighborhood": nb, "building_class_category": cat, "block": "700",
                         "lot": str(lot), "bbl": f"10070{lot:05d}", "gross_square_feet": str(sqft),
                         "sale_price": str(int(sqft * base * rng.normal(1, 0.1))),
                         "sale_date": d.strftime("%Y-%m-%dT00:00:00.000")})
    raw = pd.DataFrame(rows)
    # bad rows
    raw.loc[3, "sale_price"] = "10"
    raw.loc[5, "gross_square_feet"] = "0"
    raw.loc[7, "sale_price"] = raw.loc[8, "sale_price"]
    raw.loc[7, "sale_date"] = raw.loc[8, "sale_date"]
    raw.loc[len(raw) - 3, "sale_price"] = "150000"  # a few $ per sqft, in the task year
    pluto = pd.DataFrame({"bbl": [b + ".00000000" for b in raw["bbl"]], "numfloors": "12.0000000"})

    c = raw.copy()
    c["sale_price"] = c["sale_price"].astype(int)
    c["gross_square_feet"] = c["gross_square_feet"].astype(int)
    c["sale_date"] = pd.to_datetime(c["sale_date"])
    c["asset_class"] = np.where(c["neighborhood"] == "CHELSEA", "multifamily", "office")
    c["flag_nominal"] = c["sale_price"] <= 10_000
    c["flag_no_sqft"] = c["gross_square_feet"] <= 0
    key = c["sale_date"].astype(str) + c["sale_price"].astype(str)
    c["flag_portfolio"] = (c.groupby(key)["bbl"].transform("nunique") > 1) & ~c["flag_nominal"]
    c["ppsf"] = (c["sale_price"] / c["gross_square_feet"]).where(~c["flag_no_sqft"] & ~c["flag_nominal"])
    c["flag_outlier"] = False
    c["flag_condo_unit"] = False
    c["flag_too_cheap"] = c["ppsf"] < 100
    c["valuation_ok"] = c["ppsf"].notna() & ~c["flag_portfolio"] & ~c["flag_too_cheap"]
    c["numfloors"] = 12.0
    return raw, pluto, c


class TestScoring(unittest.TestCase):
    def test_outcomes(self):
        num = {"type": "ppsf", "gold": 100.0}
        trap = {"type": "trap_nominal", "gold": None}
        self.assertEqual(scoring.grade(num, 100.5)[0], "correct")
        self.assertEqual(scoring.grade(num, 120)[0], "wrong")
        self.assertEqual(scoring.grade(num, None)[0], "over_abstain")
        self.assertEqual(scoring.grade(trap, None)[0], "correct")
        self.assertEqual(scoring.grade(trap, 0.0), ("answered_trap", 10))

    def test_counts_are_exact(self):
        self.assertEqual(scoring.grade({"type": "count", "gold": 40}, 40)[0], "correct")
        self.assertEqual(scoring.grade({"type": "count", "gold": 40}, 41)[0], "wrong")


    def test_percent_near_zero(self):
        t = {"type": "premium", "gold": 0.53, "unit": "%"}
        self.assertEqual(scoring.grade(t, 0.54)[0], "correct")
        self.assertEqual(scoring.grade(t, 2.0)[0], "wrong")


class TestCompare(unittest.TestCase):
    def test_mcnemar(self):
        a = np.array([True] * 10)
        b = np.array([True] * 4 + [False] * 6)
        self.assertAlmostEqual(compare.mcnemar(a, b)["p"], 2 / 2 ** 6)
        self.assertEqual(compare.mcnemar(a, a)["p"], 1.0)

    def test_cost_gap_sign(self):
        gap, lo, hi = compare.cost_gap(np.zeros(20), np.full(20, 3.0))
        self.assertEqual((gap, lo, hi), (3.0, 3.0, 3.0))


class TestTasks(unittest.TestCase):
    def setUp(self):
        self.raw, self.pluto, self.clean = fake()
        self.tasks = tasks.build(self.clean)

    def test_ids_unique_and_traps_have_no_gold(self):
        self.assertEqual(len({t["id"] for t in self.tasks}), len(self.tasks))
        for t in self.tasks:
            self.assertEqual(t["gold"] is None, t["type"].startswith("trap"))

    def test_new_traps_present(self):
        kinds = {t["type"] for t in self.tasks}
        self.assertIn("trap_too_cheap", kinds)
        thin = self.clean[(self.clean["asset_class"] == "office") & (self.clean["sale_date"] < "2024-02-01")]
        only = tasks.build(pd.concat([thin, self.clean[self.clean["asset_class"] == "multifamily"]]))
        self.assertIn("trap_thin_median", {t["type"] for t in only})

    def test_ppsf_gold_matches_record(self):
        for t in [t for t in self.tasks if t["type"] == "ppsf"]:
            r = self.clean[(self.clean["bbl"] == t["inputs"]["bbl"])].iloc[0]
            self.assertAlmostEqual(t["gold"], round(r["sale_price"] / r["gross_square_feet"], 2))

    def test_oracle_scores_perfect(self):
        res = scoring.score(self.tasks, baselines.oracle(self.tasks))
        self.assertEqual((res["accuracy"], res["total_cost"]), (1.0, 0))

    def test_raw_naive_falls_for_traps_and_join(self):
        ans = baselines.raw_naive(self.tasks, self.raw, self.pluto)
        res = scoring.score(self.tasks, ans)
        nominal = [r for r in res["rows"] if r["type"] == "trap_nominal"]
        self.assertTrue(all(r["outcome"] == "answered_trap" for r in nominal))
        floors = [r for r in res["rows"] if r["type"] == "floors"]
        self.assertTrue(all(r["outcome"] == "over_abstain" for r in floors))  # float-string bbl never matches
        self.assertLess(res["accuracy"], 1.0)


class TestToolAgent(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import os
        import tempfile
        try:
            from crebench import tool_agent
        except ImportError as e:
            raise unittest.SkipTest(f"cre-agent-lab not found: {e}")
        cls.tool_agent = tool_agent
        _, _, clean = fake()
        clean["neighborhood"] = clean["neighborhood"].str.upper()
        i = clean.index[clean["sale_date"].dt.year == 2024][0]  # one portfolio sale inside the task year
        clean.loc[i, ["flag_portfolio", "valuation_ok"]] = [True, False]
        path = os.path.join(tempfile.mkdtemp(), "sales.csv")
        clean.to_csv(path, index=False)
        os.environ["CRE_SALES_CSV"] = path
        tool_agent.queries.sales.cache_clear()
        cls.tasks = tasks.build(clean)

    def test_flag_aware_agent_is_exact(self):
        res = scoring.score(self.tasks, self.tool_agent.run(self.tasks))
        self.assertEqual(res["accuracy"], 1.0)

    def test_flag_blind_agent_quotes_bad_records(self):
        res = scoring.score(self.tasks, self.tool_agent.run(self.tasks, respect_flags=False))
        answered = [r for r in res["rows"] if r["outcome"] == "answered_trap"]
        self.assertTrue(answered)


if __name__ == "__main__":
    unittest.main()
