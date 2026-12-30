# ChainMind results (PRACTICE, not an LLM)

260 runs. Model: practice rules, not an LLM. Alert search: simple letter groups (backup).

**These numbers come from simple practice rules, not from an LLM. Do not put them in the report.**

## Averages

| Scenario | System | Runs | Cost | Service | Bullwhip | Recovery (weeks) | Cost variation |
|---|---|---|---|---|---|---|---|
| normal | Fixed rule | 10 | 3049 | 99.0% | 23.5 | 0.0 | 18% |
| normal | Fixed rule + shared demand | 10 | 2473 | 99.0% | 11.0 | 0.0 | 15% |
| normal | LLM only | 10 | 7119 | 77.4% | 2.4 | 0.0 | 9% |
| normal | ChainMind | 10 | 2900 | 99.4% | 12.9 | 0.0 | 17% |
| demand_surge | Fixed rule | 10 | 7096 | 91.5% | 4.8 | 4.2 | 19% |
| demand_surge | Fixed rule + shared demand | 10 | 7868 | 90.7% | 3.6 | 4.5 | 22% |
| demand_surge | LLM only | 10 | 17072 | 84.5% | 6.7 | 5.0 | 6% |
| demand_surge | ChainMind | 10 | 6803 | 97.7% | 3.9 | 5.8 | 16% |
| factory_shutdown | Fixed rule | 10 | 5464 | 94.7% | 25.4 | 9.7 | 49% |
| factory_shutdown | Fixed rule + shared demand | 10 | 6771 | 90.7% | 19.0 | 10.8 | 50% |
| factory_shutdown | LLM only | 10 | 39398 | 87.1% | 20.1 | 10.3 | 26% |
| factory_shutdown | ChainMind | 10 | 5794 | 99.3% | 16.9 | 6.6 | 39% |
| transport_block | Fixed rule | 10 | 5464 | 91.2% | 27.3 | 8.8 | 24% |
| transport_block | Fixed rule + shared demand | 10 | 4897 | 90.8% | 13.5 | 8.8 | 24% |
| transport_block | LLM only | 10 | 20848 | 84.5% | 31.7 | 6.5 | 9% |
| transport_block | ChainMind | 10 | 3586 | 99.4% | 15.0 | 4.6 | 18% |
| false_rumour | Fixed rule | 10 | 3049 | 99.0% | 23.5 | 0.0 | 18% |
| false_rumour | Fixed rule + shared demand | 10 | 2473 | 99.0% | 11.0 | 0.0 | 15% |
| false_rumour | LLM only | 10 | 13686 | 94.4% | 36.4 | 0.0 | 3% |
| false_rumour | ChainMind | 10 | 3281 | 99.4% | 17.0 | 0.0 | 29% |
| factory_shutdown | No alert reader | 10 | 6179 | 98.5% | 16.6 | 7.4 | 57% |
| factory_shutdown | No what-if simulator | 10 | 4925 | 99.5% | 16.7 | 6.5 | 38% |
| factory_shutdown | No negotiation | 10 | 6514 | 93.9% | 20.0 | 10.1 | 44% |
| false_rumour | No alert reader | 10 | 2900 | 99.4% | 12.9 | 0.0 | 17% |
| false_rumour | No what-if simulator | 10 | 2954 | 99.5% | 14.5 | 0.0 | 35% |
| false_rumour | No negotiation | 10 | 3066 | 99.2% | 15.8 | 0.0 | 27% |

## Question 1: is ChainMind better during disruptions?

- **Against Fixed rule** (30 matched pairs): cost -10.2% (95% interval -18.9% to -0.9%, clear difference); service +6.4 points (+5.1 to +7.6, clear difference).
- **Against Fixed rule + shared demand** (30 matched pairs): cost -17.2% (95% interval -23.0% to -10.4%, clear difference); service +8.1 points (+6.7 to +9.5, clear difference).
- **Against LLM only** (30 matched pairs): cost -79.1% (95% interval -82.3% to -75.0%, clear difference); service +13.4 points (+12.1 to +14.7, clear difference).

## Question 2: which part helps most?

Change when one part is removed. A higher cost or lower service means the part was useful.

| Removed part | Scenario | Cost change | 95% interval | Service change (points) | Cost result |
|---|---|---|---|---|---|
| alert reader | factory_shutdown | +6.6% | -11.5% to +22.0% | -0.8 | NOT clear, the interval includes zero |
| alert reader | false_rumour | -11.6% | -30.6% to +0.0% | +0.0 | NOT clear, the interval includes zero |
| what-if simulator | factory_shutdown | -15.0% | -22.8% to -6.6% | +0.1 | clear difference |
| what-if simulator | false_rumour | -10.0% | -14.5% to -5.8% | +0.1 | clear difference |
| negotiation | factory_shutdown | +12.4% | +6.6% to +16.5% | -5.5 | clear difference |
| negotiation | false_rumour | -6.6% | -8.9% to -3.5% | -0.3 | clear difference |

## Question 3: do false rumours cause panic-buying?

The same seeds are used in both scenarios, so any extra cost comes from the rumour.

- LLM only: cost +92.3% with a rumour.
- ChainMind: cost +13.1% with a rumour.
- No alert reader: cost +0.0% with a rumour.

## Targets of the proposal

| Measure | Target | Result | Reached? |
|---|---|---|---|
| Total cost | 10% below the fixed rule | -10.2% | yes |
| Service level | 90% in disruptions | 98.8% | yes |
| Bullwhip ratio | lower than LLM only | 11.9 against 19.5 | yes |
| Recovery time | shorter than the fixed rule | 5.7 against 7.6 weeks | yes |
| Alert reading (F1) | 0.85 | 0.98 | yes |

## Reliability

- Practice calls: 18,858. Failed after 3 tries: 0.
- Orders rejected by the rule check: 1568. Times the safe fixed rule took over: 64.
- Tokens: 0 in, 0 out.
