# ChainMind results

52 runs. Model: gemma3:4b. Alert search: sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2.

Short experiment: every system starts with the same fixed rule in weeks 1 to 4. Only weeks 5 to 18 are played by the systems and measured.

**Only 2 repeats per scenario (the proposal planned 10). Read all differences with care.**

## Averages

| Scenario | System | Runs | Cost | Service | Bullwhip | Recovery (weeks) | Cost variation |
|---|---|---|---|---|---|---|---|
| normal | Fixed rule | 2 | 1394 | 99.7% | 34.8 | 0.0 | 14% |
| normal | Fixed rule + shared demand | 2 | 1088 | 99.7% | 12.0 | 0.0 | 19% |
| normal | LLM only | 2 | 6369 | 98.0% | 1.1 | 0.0 | 25% |
| normal | ChainMind | 2 | 2333 | 99.7% | 13.6 | 0.0 | 82% |
| demand_surge | Fixed rule | 2 | 5705 | 86.6% | 4.1 | 4.5 | 18% |
| demand_surge | Fixed rule + shared demand | 2 | 6229 | 86.4% | 3.3 | 4.5 | 17% |
| demand_surge | LLM only | 2 | 12662 | 87.6% | 0.3 | 4.5 | 14% |
| demand_surge | ChainMind | 2 | 10719 | 87.9% | 1.5 | 5.0 | 30% |
| factory_shutdown | Fixed rule | 2 | 2243 | 97.1% | 34.4 | 6.0 | 23% |
| factory_shutdown | Fixed rule + shared demand | 2 | 3453 | 92.5% | 40.9 | 11.0 | 44% |
| factory_shutdown | LLM only | 2 | 11637 | 91.0% | 12.9 | 11.0 | 11% |
| factory_shutdown | ChainMind | 2 | 8936 | 99.7% | 3.6 | 0.5 | 8% |
| transport_block | Fixed rule | 2 | 3507 | 88.2% | 57.0 | 6.5 | 12% |
| transport_block | Fixed rule + shared demand | 2 | 3250 | 87.6% | 20.3 | 6.5 | 16% |
| transport_block | LLM only | 2 | 8711 | 90.3% | 7.1 | 6.5 | 6% |
| transport_block | ChainMind | 2 | 2918 | 98.3% | 14.3 | 2.5 | 34% |
| false_rumour | Fixed rule | 2 | 1394 | 99.7% | 34.8 | 0.0 | 14% |
| false_rumour | Fixed rule + shared demand | 2 | 1088 | 99.7% | 12.0 | 0.0 | 19% |
| false_rumour | LLM only | 2 | 9595 | 100.0% | 5.1 | 0.0 | 47% |
| false_rumour | ChainMind | 2 | 2333 | 99.7% | 13.6 | 0.0 | 82% |
| factory_shutdown | No alert reader | 2 | 3275 | 99.8% | 10.8 | 0.0 | 36% |
| factory_shutdown | No what-if simulator | 2 | 2473 | 100.0% | 26.6 | 0.0 | 25% |
| factory_shutdown | No negotiation | 2 | 6771 | 99.7% | 11.8 | 0.5 | 37% |
| false_rumour | No alert reader | 2 | 3060 | 99.8% | 11.7 | 0.0 | 96% |
| false_rumour | No what-if simulator | 2 | 3281 | 99.7% | 11.1 | 0.0 | 101% |
| false_rumour | No negotiation | 2 | 2225 | 99.7% | 13.5 | 0.0 | 79% |

## Question 1: is ChainMind better during disruptions?

- **Against Fixed rule** (6 matched pairs): cost +97.1% (95% interval +29.3% to +192.2%, clear difference); service +4.6 points (+1.3 to +8.7, clear difference).
- **Against Fixed rule + shared demand** (6 matched pairs): cost +74.5% (95% interval +25.2% to +136.8%, clear difference); service +6.5 points (+2.3 to +10.8, clear difference).
- **Against LLM only** (6 matched pairs): cost -31.6% (95% interval -51.5% to -16.0%, clear difference); service +5.7 points (+1.9 to +9.6, clear difference).

## Question 2: which part helps most?

Change when one part is removed. A higher cost or lower service means the part was useful.

| Removed part | Scenario | Cost change | 95% interval | Service change (points) | Cost result |
|---|---|---|---|---|---|
| alert reader | factory_shutdown | -63.4% | -70.9% to -56.7% | +0.1 | clear difference |
| alert reader | false_rumour | +31.2% | +0.6% to +39.3% | +0.1 | clear difference |
| what-if simulator | factory_shutdown | -72.3% | -78.6% to -65.3% | +0.3 | clear difference |
| what-if simulator | false_rumour | +40.6% | -3.5% to +52.3% | +0.0 | NOT clear, the interval includes zero |
| negotiation | factory_shutdown | -24.2% | -40.3% to -9.9% | +0.0 | clear difference |
| negotiation | false_rumour | -4.6% | -5.8% to +0.0% | +0.0 | NOT clear, the interval includes zero |

## Question 3: do false rumours cause panic-buying?

The same seeds are used in both scenarios, so any extra cost comes from the rumour.

- LLM only: cost +50.6% with a rumour.
- ChainMind: cost +0.0% with a rumour.
- No alert reader: cost +31.2% with a rumour.

## Targets of the proposal

| Measure | Target | Result | Reached? |
|---|---|---|---|
| Total cost | 10% below the fixed rule | +97.1% | no |
| Service level | 90% in disruptions | 95.3% | yes |
| Bullwhip ratio | lower than LLM only | 6.5 against 6.8 | yes |
| Recovery time | shorter than the fixed rule | 2.7 against 5.7 weeks | yes |
| Alert reading (F1) | 0.85 | 0.93 | yes |

## Reliability

- LLM calls: 2,593. Failed after 3 tries: 13.
- Orders rejected by the rule check: 231. Times the safe fixed rule took over: 21.
- Tokens: 646,776 in, 373,282 out.
