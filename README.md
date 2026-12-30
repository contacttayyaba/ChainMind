# ChainMind: setup and run guide (Windows)

Four AI agents run a simulated medicine supply chain: factory, distributor, wholesaler and pharmacy.
Read `STUDY_GUIDE.md` to understand how it works.

## 1. Install (one time)

1. Right-click the ZIP file, choose **Extract All**, and extract it to `C:\` so that you get `C:\ChainMind`.
2. Open the Start menu, type `cmd` and press Enter.
3. Type these lines one by one:

```
cd C:\ChainMind
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

You see `(.venv)` at the start of the line when it is active.
**Every time you open a new cmd window, type the `cd` line and the `activate` line again.**

## 2. Try it without a key

```
python check_setup.py
streamlit run app.py
```

The first command downloads a small language model once, so it needs internet.
The second command opens the dashboard in your browser. Press **Start new simulation**, then **Next week**.
Press Ctrl+C in the cmd window to stop the dashboard.

The *practice brain* uses simple if/else rules. **It is not an LLM. Never report its numbers as your results.**

## 3. Add your Groq key

```
copy .env.example .env
notepad .env
```

Write your key after `GROQ_API_KEY=` with no spaces, save and close. Then test it:

```
python check_setup.py --groq
```

Never share the `.env` file and never show it in a video.

## 4. Get your real results

| Order | Command | Calls |
|---|---|---|
| 1 | `python score_alert_reader.py --brain groq` | 60 |
| 2 | `python run_experiment.py --brain groq --pilot` | about 240 |
| 3 | `python run_experiment.py --brain groq --seeds 10` | about 19,000 |
| 4 | `python analyse_results.py --brain groq` | 0 |

- The tables and charts are saved in `results\groq`.
- You can stop with Ctrl+C at any time. Start the same command again and it continues. Finished answers are not paid for twice.
- **Groq's free plan allows about 100 calls a day per model.** That is enough for step 1 or for one short live demo, but not for the full experiment. The pilot prints a price estimate for the paid plan.
- On the paid plan, change `GROQ_REQUESTS_PER_MINUTE=9` to `200` in the `.env` file.

### Free choice: an AI model on your own laptop

This has no daily limit and costs nothing, but it is slower. It needs about 8 GB of RAM and 10 GB of free disk space.

1. Install Ollama from https://ollama.com/download and open it.
2. In the cmd window (with `.venv` active):

```
pip install -r requirements.txt
ollama pull gemma3:4b
python check_setup.py --local
```

The last command shows the speed of your laptop and how many hours the experiment takes. Then:

| Order | Command | Calls |
|---|---|---|
| 1 | `python score_alert_reader.py --brain local` | 60 |
| 2 | `python run_experiment.py --brain local --short --seeds 3` | about 3,500 |
| 3 | `python analyse_results.py --brain local --short` | 0 |

- Results are saved in `results\local_short`.
- `--short` means: the agents play weeks 5 to 18 (not all 24 weeks). All scenarios and all systems stay in.
- Stop with Ctrl+C when you need the laptop. The same command continues later.
- More time? Use `--seeds 5`. The finished runs are kept.
- Do not mix Groq and local results in one table. They are different models.

## 5. Common problems

| Message | What to do |
|---|---|
| `python is not recognized` | Install Python again and tick "Add python.exe to PATH" |
| `No module named ...` | Type `.venv\Scripts\activate` first |
| `DLL load failed` | Install the "Microsoft Visual C++ Redistributable (x64)" and restart |
| `the simple backup is used` | The language model was not downloaded. Check your internet and try again |
| `Groq did not accept your key` | Check the key in `.env` |
| `Ollama is not running` | Open the Ollama app from the Start menu |
| `limit for today is used up` | Continue tomorrow with the same command |

## The files

| File | Job |
|---|---|
| `chainmind/config.py` | All numbers and settings |
| `chainmind/simulator.py` | The supply chain: stock, trucks, patients, costs |
| `chainmind/tools.py` | Forecaster, optimiser, what-if simulator, rule check |
| `chainmind/alerts.py` | Alert reader with RAG |
| `chainmind/llm.py` | Groq connection and the practice brain |
| `chainmind/memory.py` | Lessons from past weeks (SQLite) |
| `chainmind/agents.py` | The four agents (LangGraph) and the comparison systems |
| `chainmind/run.py` | One complete simulation and the measures |
| `app.py` | Dashboard |
| `score_alert_reader.py`, `run_experiment.py`, `analyse_results.py` | Experiments |
| `data/alerts.csv` | 120 labelled alerts |
| `tests/` | Automatic checks: `python -m pytest` |
