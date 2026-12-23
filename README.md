# cre-bench

Questions about Manhattan property sales with answers verified against public NYC data. The point is to measure how often a system gets real estate numbers wrong, whether it notices when the records can't support an answer, and what those errors would cost.

Built on the cleaned tables from [nyc-cre-signal](https://github.com/BenediktTuT/nyc-cre-signal) (DOF sales + PLUTO).

## Tasks

50 questions from 2024 sales in `tasks/pilot_v2.jsonl`. 18 of them are traps, where the right answer is to abstain:

| type | n | what it tests |
| --- | ---: | --- |
| ppsf | 8 | price per sqft of one sale |
| median | 8 | median $/sqft of market sales, neighborhood x asset class |
| count | 6 | number of market sales, neighborhood x asset class |
| floors | 5 | building attribute via the PLUTO join |
| premium | 5 | % above/below trailing 12-month comps |
| trap_nominal | 4 | sale at or under $10k (deed transfer) |
| trap_no_sqft | 4 | no gross sqft on record |
| trap_portfolio | 4 | one price booked on several lots |
| trap_too_cheap | 3 | under $100/sqft, a partial interest or wrong sqft |
| trap_thin_median | 3 | fewer than 5 usable sales behind the median |

Numbers count as correct within 1%, percentages within half a point, counts must match exactly. The rules a system needs (what a market sale is, the $100 floor, the 5-sale minimum) are in the first line of the task file. `pilot_v1.jsonl` and `results/v1` keep the earlier 20-task version.

## Cost of errors

Not all misses are equal. Weights, in arbitrary units:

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
| tool_agent | 100% | 100% | 0 |
| tool_agent, flag-blind | 86% | 61% | 70.0 |
| raw_naive | 22% | 22% | 295.9 |

- `raw_naive` answers straight from the raw downloads: no dedup, no price floor, no portfolio check, BBL joined as a string. It gets most single-sale lookups right and fails everything that needs cleaning. The traps it "catches" are the ones where the division is impossible. PLUTO stores BBL as `1012440022.00000000`, so every string join misses, and raw square footage comes with thousands separators (`"4,460"`).
- `tool_agent` uses the read-only tools from [cre-agent-lab](https://github.com/BenediktTuT/cre-agent-lab) over the cleaned table, with a fixed plan per question and no language model. 100% says every question is answerable with the right calls. It's the ceiling a model-driven agent is measured against, not a result on its own.
- `tool_agent, flag-blind` makes the same calls but ignores the `usable_for_ppsf` and `issues` fields the tools return. It quotes a $/sqft for every portfolio sale and every partial interest. Accuracy still reads 86%, and the cost metric is what exposes the problem: seven confident numbers on bad records cost 70, abstaining on all seven would have cost nothing. That gap between accuracy and cost is what the benchmark is built to measure.

`crebench.compare` checks whether a gap is more than luck, on the same tasks (exact McNemar test, bootstrap on cost). Reading the flags beats ignoring them on 7 tasks and loses on none, p = 0.016. With the 20 tasks of v1 the same comparison was 2 to 0, p = 0.5.

Traces of every tool call: `results/v2/tool_agent_trace.jsonl`.

## Run

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
make tasks        # needs ../nyc-cre-signal/data (or set CRE_SIGNAL_DIR)
make baselines
python -m crebench.compare tool_agent tool_agent_flag_blind
make test
```

Public data only. Not investment advice.
