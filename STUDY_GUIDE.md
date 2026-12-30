# Study guide: understand and explain ChainMind

## The idea in 30 seconds

Four companies pass a medicine along: factory, distributor, wholesaler, pharmacy. Each has an AI agent.
When something goes wrong (a disease wave, a closed factory, a blocked road), the agents read the news, plan, make contracts and order.
**The LLM reads, proposes and negotiates. Python calculates.** Then we measure whether this is better than a simple formula.

## One week of one agent

| Step | What happens | Who does it | Where in the code |
|---|---|---|---|
| 1. Read alerts | News text becomes facts: event, place, severity, weeks, reliable or not | LLM + RAG | `alerts.py` |
| 2. Forecast | Predicts demand for 4 weeks | Python | `forecast_demand` in `tools.py` |
| 3. Propose 3 plans | Careful, balanced, bold | LLM | `propose_plans` in `agents.py` |
| 4. What-if | Tries each plan 200 times and takes the cheapest | Python | `test_plan` in `tools.py` |
| 5. Negotiate | Asks the supplier for a fast delivery, only if medicine will run out | LLM, checked by Python | `negotiate` in `agents.py` |
| 6. Rule check | Too big or too expensive? Rejected, try again. After 2 rejections the fixed rule decides | Python | `check_order` in `tools.py` |
| 7. Place order | The order goes to the supplier | Python | `simulator.py` |
| 8. Review | Was my forecast right? Save a lesson | Python + SQLite | `memory.py` |

## Learn it in this order

1. Start the dashboard in practice mode. Trigger a factory shutdown. Read "What the agents did" for that week.
2. Open `config.py`. Change `SHORTAGE_COST` from 10 to 2 and play again. What changes? Put it back.
3. Read `tools.py`, then `simulator.py`, then `agents.py`. Find each of the 8 steps.
4. Write your own alert in the "Alert reader" tab.
5. Explain one week aloud without looking at this page.

## Words you must know

- **Agent**: a program that gets a goal, uses tools, looks at the result and decides the next step.
- **LangGraph**: draws the agent as steps (nodes) and arrows (edges). The arrow back from rule check to propose plans is the reason we use it.
- **RAG**: first search for useful examples, then give them to the LLM.
- **Embedding**: a list of numbers for a sentence. Similar meaning gives similar numbers.
- **FAISS**: a library that quickly finds the most similar embeddings.
- **Structured output / Pydantic**: the LLM must fill in a form instead of writing free text.
- **Exponential smoothing**: new level = 30% newest week + 70% old level.
- **Base-stock formula**: order enough to bring stock back to a target. Target = 2 weeks of demand + safety stock.
- **Safety stock**: extra units for surprises: 1.65 x spread x square root of 2.
- **Monte Carlo**: try the same plan many times with random demand.
- **Bullwhip effect**: small changes in patient demand become big changes in factory orders.
- **Ablation**: remove one part and see what gets worse.
- **Seed**: the start number of the random generator. Same seed, same patients, so the comparison is fair.
- **95% bootstrap interval**: draw the results again and again to see how much the average moves. If the interval includes zero, the difference is not clear.
- **F1**: one score that is high only when the reader finds the right answers and makes few wrong guesses.

## Questions your supervisor may ask

**Is this just a chatbot?** No. A chatbot answers and stops. These agents act every week, see the result and change their plan. There is no web search.

**Why does Python calculate and not the LLM?** LLMs make mistakes with numbers. A formula gives the same correct answer every time and can be tested.

**What if the LLM wants something crazy?** The rule check blocks it. After two rejections the safe fixed rule decides, and this is counted.

**What if Groq does not answer?** Three tries, then the fixed rule. Failed calls are counted separately.

**Why binding contracts?** In earlier research (Dhar, 2025) cooperating agents failed because one company kept the stock. Here promised stock is reserved and sent first.

**How do you know the reader works?** It is tested on 60 alerts that are never used as examples.

**Why two fixed rules?** The normal one sees only its own customer's orders. The second one also sees patient demand, as ChainMind does. It shows whether ChainMind wins because of its agents or only because it has more information.

**What are the limits?** One medicine, four companies, invented alerts and costs, and events that always start two weeks after the news. The results are about this simulation, not about real companies.

**What if a part does not help?** Then I report it. That is the purpose of the ablation.

## Small differences from the proposal (tell your supervisor)

1. A second fixed rule with shared demand was added to make the comparison fairer.
2. The simulator picks the cheapest of the three plans, so the LLM is asked once and not twice. This saves calls.
3. The alert is read once and all four agents share the facts.
4. Agents negotiate only when medicine will run out before a normal order can arrive.
5. Because of these changes, the experiment needs about 19,000 calls and not 30,000.

6. If you use `--short`: the agents play weeks 5 to 18, with fewer repeats and a small local model. Explain that this was done because the free Groq plan is too small.

## Your own work before you submit

- [ ] Ask a second person to check at least 20 alert labels in `data/alerts.csv` (the proposal promises this). Correct any strange Urdu.
- [ ] Run the experiment with the real LLM.
- [ ] Change something yourself and test it, for example a new alert, cost or scenario.
- [ ] Say honestly in the report how you used an AI assistant.
