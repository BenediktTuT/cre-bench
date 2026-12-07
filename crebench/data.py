"""Load the nyc-cre-signal outputs: raw DOF + PLUTO and the cleaned, flagged sales."""
import os
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SIGNAL_DIR = Path(os.environ.get("CRE_SIGNAL_DIR", ROOT.parent / "nyc-cre-signal"))

NOMINAL_PRICE = 10_000

# same keyword order as nyc-cre-signal
ASSET_KEYWORDS = [("OFFICE", "office"), ("LOFT", "office"), ("STORE", "retail"), ("HOTEL", "hotel"),
                  ("WAREHOUSE", "industrial"), ("FACTOR", "industrial"), ("GARAGE", "industrial"),
                  ("RENTALS", "multifamily"), ("FAMILY", "small_residential"),
                  ("CONDO", "condo_coop"), ("COOP", "condo_coop")]

ASSET_WORDS = {"office": "office", "retail": "retail", "hotel": "hotel", "industrial": "industrial",
               "multifamily": "multifamily rental", "small_residential": "one-to-three family",
               "condo_coop": "condo/co-op"}


def asset_class(category) -> str:
    c = str(category).upper()
    for key, label in ASSET_KEYWORDS:
        if key in c:
            return label
    return "other"


def load_clean(signal_dir: Path = SIGNAL_DIR) -> pd.DataFrame:
    df = pd.read_csv(signal_dir / "data" / "interim" / "sales.csv", dtype={"bbl": str}, low_memory=False)
    df["sale_date"] = pd.to_datetime(df["sale_date"])
    return df


def load_raw(signal_dir: Path = SIGNAL_DIR) -> tuple[pd.DataFrame, pd.DataFrame]:
    raw = signal_dir / "data" / "raw"
    return (pd.read_csv(raw / "dof_sales.csv", dtype=str, low_memory=False),
            pd.read_csv(raw / "pluto.csv", dtype=str, low_memory=False))
