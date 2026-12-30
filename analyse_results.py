"""Turns the saved runs into tables, charts and answers to the research questions.

    python analyse_results.py                  practice results
    python analyse_results.py --brain groq     real results
"""
import argparse

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from chainmind import config as c

NAMES = {"fixed_rule": "Fixed rule", "fixed_rule_shared": "Fixed rule + shared demand", "llm_only": "LLM only",
         "chainmind": "ChainMind", "no_alert_reader": "No alert reader", "no_what_if": "No what-if simulator",
         "no_negotiation": "No negotiation"}
COLOURS = {"fixed_rule": "#8a8f98", "fixed_rule_shared": "#c3c7ce", "llm_only": "#e0913a", "chainmind": "#2563b8"}


def compare(runs, system, other, scenarios, column):
    """Difference (system - other) on the same seeds, with a 95% bootstrap confidence interval.

    Bootstrap: draw the pairs again and again (5000 times) and look at how much the average moves.
    """
    a = runs[(runs["system"] == system) & runs["scenario"].isin(scenarios)].set_index(["scenario", "seed"])[column]
    b = runs[(runs["system"] == other) & runs["scenario"].isin(scenarios)].set_index(["scenario", "seed"])[column]
    pairs = pd.concat([a, b], axis=1, join="inner").to_numpy()
    if len(pairs) < 2:
        return None
    random = np.random.default_rng(0)
    draws = pairs[random.integers(0, len(pairs), (5000, len(pairs)))].mean(axis=1)
    difference, base = pairs[:, 0].mean() - pairs[:, 1].mean(), pairs[:, 1].mean()
    result = {"pairs": len(pairs), "difference": difference}
    result["low"], result["high"] = np.percentile(draws[:, 0] - draws[:, 1], [2.5, 97.5])
    if base > 0:
        result["percent"] = 100 * difference / base
        result["percent_low"], result["percent_high"] = np.percentile(100 * (draws[:, 0] / draws[:, 1] - 1), [2.5, 97.5])
    return result


def clear(result):
    """A difference is clear only when the interval does not include zero."""
    return "clear difference" if result["low"] > 0 or result["high"] < 0 else "NOT clear, the interval includes zero"


def bar_chart(runs, column, title, unit, file, note, scale=1):
    fig, ax = plt.subplots(figsize=(9, 4.6))
    table = runs[runs["system"].isin(c.MAIN_SYSTEMS)]
    for i, system in enumerate(c.MAIN_SYSTEMS):
        part = table[table["system"] == system].groupby("scenario")[column].mean().reindex(c.SCENARIOS) * scale
        ax.bar(np.arange(len(c.SCENARIOS)) + (i - 1.5) * 0.2, part, 0.18, label=NAMES[system], color=COLOURS[system])
    ax.set_xticks(range(len(c.SCENARIOS)), [s.replace("_", " ").capitalize() for s in c.SCENARIOS])
    ax.set_title(title + note, loc="left", fontweight="bold")
    ax.set_ylabel(unit)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False, ncols=4, loc="upper center", bbox_to_anchor=(0.5, -0.1), fontsize=9)
    fig.tight_layout()
    fig.savefig(file, dpi=150)
    plt.close(fig)


def main():
    options = argparse.ArgumentParser()
    options.add_argument("--brain", choices=["practice", "groq", "local"], default="practice")
    options.add_argument("--short", action="store_true")
    options = options.parse_args()
    brain = options.brain
    folder = c.RESULTS_FOLDER / (brain + ("_short" if options.short else ""))
    if not (folder / "runs.csv").exists():
        print("There are no results yet. First run:  python run_experiment.py --brain", brain, "--short" if options.short else "")
        return
    runs = pd.read_csv(folder / "runs.csv")
    note = "" if brain != "practice" else " (PRACTICE, not an LLM)"
    lines = ["# ChainMind results" + note, "", f"{len(runs)} runs. Model: {', '.join(runs['model'].unique())}. "
             f"Alert search: {', '.join(runs['alert_search'].unique())}.", ""]
    if options.short:
        lines += [f"Short experiment: every system starts with the same fixed rule in weeks 1 to {c.SHORT_FIRST_WEEK - 1}. "
                  f"Only weeks {c.SHORT_FIRST_WEEK} to {c.SHORT_LAST_WEEK} are played by the systems and measured.", ""]
    if brain == "practice":
        lines += ["**These numbers come from simple practice rules, not from an LLM. Do not put them in the report.**", ""]

    seeds = runs["seed"].nunique()
    if seeds < 10:
        lines += [f"**Only {seeds} repeats per scenario (the proposal planned 10). Read all differences with care.**", ""]

    # ---------- table 1: averages ----------
    columns = ["total_cost", "service_level", "bullwhip", "recovery_weeks"]
    means = runs.groupby(["scenario", "system"], sort=False)[columns].mean()
    means["cost_variation_%"] = 100 * runs.groupby(["scenario", "system"], sort=False)["total_cost"].std() / means["total_cost"]
    means["runs"] = runs.groupby(["scenario", "system"], sort=False).size()
    means.round(3).to_csv(folder / "table_averages.csv")
    lines += ["## Averages", "", "| Scenario | System | Runs | Cost | Service | Bullwhip | Recovery (weeks) | Cost variation |",
              "|---|---|---|---|---|---|---|---|"]
    for (scenario, system), r in means.iterrows():
        lines.append(f"| {scenario} | {NAMES[system]} | {r['runs']:.0f} | {r['total_cost']:.0f} | {r['service_level']:.1%} "
                     f"| {r['bullwhip']:.1f} | {r['recovery_weeks']:.1f} | {r['cost_variation_%']:.0f}% |")

    # ---------- question 1 ----------
    lines += ["", "## Question 1: is ChainMind better during disruptions?", ""]
    for other in ["fixed_rule", "fixed_rule_shared", "llm_only"]:
        cost = compare(runs, "chainmind", other, c.DISRUPTIONS, "total_cost")
        service = compare(runs, "chainmind", other, c.DISRUPTIONS, "service_level")
        if cost and service:
            lines += [f"- **Against {NAMES[other]}** ({cost['pairs']} matched pairs): cost {cost['percent']:+.1f}% "
                      f"(95% interval {cost['percent_low']:+.1f}% to {cost['percent_high']:+.1f}%, {clear(cost)}); service "
                      f"{100 * service['difference']:+.1f} points ({100 * service['low']:+.1f} to {100 * service['high']:+.1f}, "
                      f"{clear(service)})."]

    # ---------- question 2 ----------
    lines += ["", "## Question 2: which part helps most?", "",
              "Change when one part is removed. A higher cost or lower service means the part was useful.", "",
              "| Removed part | Scenario | Cost change | 95% interval | Service change (points) | Cost result |", "|---|---|---|---|---|---|"]
    for system in c.ABLATIONS:
        for scenario in c.ABLATION_SCENARIOS:
            cost = compare(runs, system, "chainmind", [scenario], "total_cost")
            service = compare(runs, system, "chainmind", [scenario], "service_level")
            if cost and service:
                lines.append(f"| {NAMES[system][3:]} | {scenario} | {cost['percent']:+.1f}% | {cost['percent_low']:+.1f}% to "
                             f"{cost['percent_high']:+.1f}% | {100 * service['difference']:+.1f} | {clear(cost)} |")

    # ---------- question 3 ----------
    lines += ["", "## Question 3: do false rumours cause panic-buying?", "",
              "The same seeds are used in both scenarios, so any extra cost comes from the rumour.", ""]
    for system in ["llm_only", "chainmind", "no_alert_reader"]:
        a = runs[(runs["system"] == system) & (runs["scenario"] == "false_rumour")].set_index("seed")["total_cost"]
        # without an alert, the version without the reader behaves like ChainMind in normal weeks
        calm_system = "chainmind" if system == "no_alert_reader" else system
        b = runs[(runs["system"] == calm_system) & (runs["scenario"] == "normal")].set_index("seed")["total_cost"]
        both = pd.concat([a, b], axis=1, join="inner").to_numpy()
        if len(both):
            lines.append(f"- {NAMES[system]}: cost {100 * (both[:, 0].mean() / both[:, 1].mean() - 1):+.1f}% with a rumour.")

    # ---------- targets ----------
    lines += ["", "## Targets of the proposal", "", "| Measure | Target | Result | Reached? |", "|---|---|---|---|"]

    def target(name, goal, result, reached):
        lines.append(f"| {name} | {goal} | {result} | {'yes' if reached else 'no'} |")

    bad = runs[runs["scenario"].isin(c.DISRUPTIONS)].groupby("system")[columns].mean()
    cost = compare(runs, "chainmind", "fixed_rule", c.DISRUPTIONS, "total_cost")
    if cost and {"chainmind", "llm_only", "fixed_rule"} <= set(bad.index):
        mind, rule, plain = bad.loc["chainmind"], bad.loc["fixed_rule"], bad.loc["llm_only"]
        target("Total cost", "10% below the fixed rule", f"{cost['percent']:+.1f}%", cost["percent"] <= -10)
        target("Service level", "90% in disruptions", f"{mind['service_level']:.1%}", mind["service_level"] >= 0.9)
        target("Bullwhip ratio", "lower than LLM only", f"{mind['bullwhip']:.1f} against {plain['bullwhip']:.1f}",
               mind["bullwhip"] < plain["bullwhip"])
        target("Recovery time", "shorter than the fixed rule",
               f"{mind['recovery_weeks']:.1f} against {rule['recovery_weeks']:.1f} weeks", mind["recovery_weeks"] < rule["recovery_weeks"])
    alert_file = c.RESULTS_FOLDER / brain / "alert_f1.csv"
    if alert_file.exists():
        f1 = pd.read_csv(alert_file)["average"].iloc[0]
        target("Alert reading (F1)", "0.85", f"{f1:.2f}", f1 >= 0.85)

    # ---------- reliability ----------
    llm = runs[~runs["system"].str.startswith("fixed_rule")]
    lines += ["", "## Reliability", "", f"- {'Practice calls' if brain == 'practice' else 'LLM calls'}: {llm['calls'].sum():,}. Failed after 3 tries: {llm['failed_calls'].sum()}.",
              f"- Orders rejected by the rule check: {llm['rejected_orders'].sum()}. Times the safe fixed rule took over: {llm['fallbacks'].sum()}.",
              f"- Tokens: {llm['tokens_in'].sum():,} in, {llm['tokens_out'].sum():,} out."]

    bar_chart(runs, "total_cost", "Average total cost: lower is better", "Cost", folder / "chart_cost.png", note)
    bar_chart(runs, "service_level", "Patients served on time: higher is better", "Percent of demand",
              folder / "chart_service.png", note, scale=100)
    (folder / "SUMMARY.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"\nSaved in {folder}: SUMMARY.md, table_averages.csv and 2 charts")


if __name__ == "__main__":
    main()
