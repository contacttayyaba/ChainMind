"""Runs the experiment and saves one row per simulation. You can stop it and start it again.

    python run_experiment.py                             practice brain, everything (a few minutes)
    python run_experiment.py --brain groq --pilot        2 real runs, then a cost estimate
    python run_experiment.py --brain groq --seeds 10     the full experiment
    python run_experiment.py --brain local --short --seeds 3   free, on your own computer
"""
import argparse

import pandas as pd

from chainmind import config as c
from chainmind.alerts import AlertReader
from chainmind.llm import DailyLimitReached, make_brain
from chainmind.run import run_simulation


def make_plan(seeds):
    """The list of all simulations. Seed by seed, so an unfinished experiment is still fair."""
    plan = []
    for seed in range(seeds):
        plan += [(system, scenario, seed) for scenario in c.SCENARIOS for system in c.MAIN_SYSTEMS]
        plan += [(system, scenario, seed) for scenario in c.ABLATION_SCENARIOS for system in c.ABLATIONS]
    return plan


def estimate(rows, seeds):
    """Uses the pilot runs to guess the price of the full experiment."""
    calls = tokens_in = tokens_out = 0
    for system, _, _ in make_plan(seeds):
        if system.startswith("fixed_rule"):
            continue
        r = rows[rows["system"] == ("llm_only" if system == "llm_only" else "chainmind")].iloc[0]
        calls, tokens_in, tokens_out = calls + r["calls"], tokens_in + r["tokens_in"], tokens_out + r["tokens_out"]
    dollars = tokens_in / 1e6 * c.PRICE_IN + tokens_out / 1e6 * c.PRICE_OUT
    print(f"\nEstimate for {seeds} seeds: about {calls:,.0f} calls and ${dollars:.2f} on a paid plan. "
          f"On the free plan (100 calls a day): about {calls / 100:,.0f} days.")
    print("Check the present prices on groq.com/pricing.")


def main():
    options = argparse.ArgumentParser()
    options.add_argument("--brain", choices=["practice", "groq", "local"], default="practice")
    options.add_argument("--seeds", type=int, default=c.SEEDS)
    options.add_argument("--pilot", action="store_true", help="only 2 runs, to measure the cost")
    options.add_argument("--short", action="store_true", help="the agents play weeks 5 to 18 only")
    options = options.parse_args()

    brain, reader = make_brain(options.brain), AlertReader()
    folder = c.RESULTS_FOLDER / (brain.name + ("_short" if options.short else ""))
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / "runs.csv"
    done = pd.read_csv(file).to_dict("records") if file.exists() else []
    finished = {(r["system"], r["scenario"], r["seed"]) for r in done}

    plan = make_plan(options.seeds)
    if options.pilot:
        plan = [("llm_only", "factory_shutdown", 0), ("chainmind", "factory_shutdown", 0)]
    for number, job in enumerate(plan, start=1):
        if job in finished:
            continue
        print(f"Run {number} of {len(plan)}: {' / '.join(map(str, job))}")
        result, _, _ = run_simulation(*job, brain, reader, options.short)
        result["model"] = getattr(brain, "model", "practice rules, not an LLM")
        result["alert_search"] = reader.embedder.name
        done.append(result)
        pd.DataFrame(done).to_csv(file, index=False)

    if options.pilot and brain.name == "groq":
        estimate(pd.DataFrame(done), c.SEEDS)
    print(f"\nFinished. The results are in {file}")
    if not options.pilot:
        print(f"Next step:  python analyse_results.py --brain {brain.name}{' --short' if options.short else ''}")


if __name__ == "__main__":
    try:
        main()
    except DailyLimitReached as stop:
        print("\n" + str(stop))
