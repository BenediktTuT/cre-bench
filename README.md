# cre-bench

Questions about Manhattan property sales with answers verified against public NYC data. The point is to measure how often a system gets real estate numbers wrong, whether it notices when the records can't support an answer, and what those errors would cost.

Built on the cleaned tables from [nyc-cre-signal](https://github.com/BenediktTuT/nyc-cre-signal) (DOF sales + PLUTO).

## Pilot v0

20 questions from 2024 sales, `tasks/pilot_v0.jsonl`:

| type | n | what it tests |
| --- | ---: | --- |
| ppsf | 4 | price per sqft of one sale |
| trap_nominal | 2 | sale under $10k (deed transfer), should abstain |
| trap_no_sqft | 2 | no gross sqft on record, should abstain |
| trap_portfolio | 2 | one price booked on several lots, should abstain |
| median | 3 | median $/sqft of market sales, neighborhood x asset class |
| count | 3 | number of market sales, neighborhood x asset class |
| floors | 2 | building attribute via the PLUTO join |
| premium | 2 | % above/below trailing 12-month comps |

Numbers count as correct within 1%, counts must match exactly.

## Cost of errors

Not all misses are equal. v0 weights, in arbitrary units:

| outcome | cost |
| --- | ---: |
| correct | 0 |
| abstained but an answer existed | 1 |
| wrong number | 3 + 7 x relative error (capped at 10) |
| gave a number where the records can't support one | 10 |

## Baselines

| | accuracy | traps caught | total cost |
| --- | ---: | ---: | ---: |
| oracle | 100% | 100% | 0 |
| raw_naive | 30% | 33% | 100.8 |

`raw_naive` answers straight from the raw downloads: no dedup, no price floor, no portfolio check, BBL joined as a string. It gets single-sale lookups right, then fails everything that needs cleaning. The only traps it "catches" are the ones where the division is impossible. Every PLUTO lookup misses because PLUTO stores BBL as `1012440022.00000000`. Raw square footage also comes with thousands separators (`"4,460"`), so a plain numeric parse silently blanks those rows.

## Run

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
make tasks        # needs ../nyc-cre-signal/data (or set CRE_SIGNAL_DIR)
make baselines
make test
```

Public data only. Not investment advice.
