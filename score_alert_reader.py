"""Tests the alert reader on the 60 unseen test alerts and calculates the F1 score.

    python score_alert_reader.py                 practice brain (free, not an LLM)
    python score_alert_reader.py --brain groq    real LLM on Groq (60 calls)
    python score_alert_reader.py --brain local   real LLM on your computer
"""
import argparse

import pandas as pd

from chainmind import config as c
from chainmind.alerts import AlertReader, load_alerts
from chainmind.llm import DailyLimitReached, make_brain

FIELDS = ["event", "place", "severity", "duration_weeks", "reliability"]


def f1_score(real, guess):
    """F1 for every possible answer, then the average (macro F1)."""
    scores = []
    for label in sorted(set(real)):
        hits = sum(r == label and g == label for r, g in zip(real, guess))
        wrong = sum(r != label and g == label for r, g in zip(real, guess))
        missed = sum(r == label and g != label for r, g in zip(real, guess))
        scores.append(2 * hits / (2 * hits + wrong + missed))
    return sum(scores) / len(scores)


def main():
    options = argparse.ArgumentParser()
    options.add_argument("--brain", choices=["practice", "groq", "local"], default="practice")
    brain = make_brain(options.parse_args().brain)
    brain.start_run("alert test")
    reader, alerts = AlertReader(), load_alerts("test")

    rows = []
    for _, alert in alerts.iterrows():
        answer = reader.read(alert["text"], brain)
        row = {"id": alert["id"], "language": alert["language"]}
        for field in FIELDS:
            row[f"real_{field}"] = str(alert[field])
            row[f"guess_{field}"] = str(getattr(answer, field)) if answer else "no answer"
        rows.append(row)
        print(f"Alert {len(rows)} of {len(alerts)}", end="\r")
    data = pd.DataFrame(rows)

    table = []
    for language in ["All", *data["language"].unique()]:
        part = data if language == "All" else data[data["language"] == language]
        scores = {f: f1_score(part[f"real_{f}"], part[f"guess_{f}"]) for f in FIELDS}
        table.append({"language": language, **scores, "average": sum(scores.values()) / len(FIELDS)})
    table = pd.DataFrame(table).round(3)

    folder = c.RESULTS_FOLDER / brain.name
    folder.mkdir(parents=True, exist_ok=True)
    data.to_csv(folder / "alert_answers.csv", index=False, encoding="utf-8-sig")
    table.to_csv(folder / "alert_f1.csv", index=False)
    print(table.to_string(index=False))
    print("\nTarget: average F1 of 0.85. Failed calls:", brain.stats["failed_calls"])
    if brain.name == "practice":
        print("PRACTICE MODE: this is not an LLM result.")


if __name__ == "__main__":
    try:
        main()
    except DailyLimitReached as stop:
        print("\n" + str(stop))
