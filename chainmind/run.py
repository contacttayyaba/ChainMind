"""Runs one complete simulation: one system, one scenario, one seed."""
import numpy as np

from . import config as c
from .agents import CompanyAgents, FixedRule, SimpleAgents
from .alerts import load_alerts
from .simulator import SupplyChain


def pick_alert(scenario, seed):
    """Choose the news of this run from the unseen test alerts. Returns (text, event)."""
    if scenario == "normal":
        return None, None
    alerts = load_alerts("test")
    alerts = alerts[alerts["severity"] != "low"]
    if scenario == "false_rumour":
        alerts = alerts[alerts["reliability"] == "unreliable"]
    else:
        alerts = alerts[(alerts["event"] == scenario) & (alerts["reliability"] == "reliable")]
    alert = alerts.iloc[seed % len(alerts)]
    if scenario == "false_rumour":
        return alert["text"], None          # people talk, but nothing really happens
    return alert["text"], make_event(alert, c.ALERT_WEEK)


def make_event(alert, week):
    return {"event": alert["event"], "severity": alert["severity"],
            "duration_weeks": int(alert["duration_weeks"]), "start_week": week + c.WARNING_WEEKS}


def make_agents(system, sim, brain, reader):
    if system == "fixed_rule":
        return FixedRule(sim)
    if system == "fixed_rule_shared":
        return FixedRule(sim, shared=True)
    if system == "llm_only":
        return SimpleAgents(sim, brain)
    return CompanyAgents(sim, brain, reader,
                         use_reader=system != "no_alert_reader",
                         use_what_if=system != "no_what_if",
                         use_negotiation=system != "no_negotiation")


def one_week(sim, agents, news=None):
    sim.start_week()
    if news:
        agents.add_alert(news)
    for company in c.COMPANIES:         # pharmacy first, factory last
        agents.run_week(company)
    sim.end_week()


def run_simulation(system, scenario, seed, brain=None, reader=None, short=False):
    if brain:
        brain.start_run(f"{system}/{scenario}/{seed}" + ("/short" if short else ""))
    news, event = pick_alert(scenario, seed)
    sim = SupplyChain(seed, event)
    agents = make_agents(system, sim, brain, reader)
    first_week, last_week = (c.SHORT_FIRST_WEEK, c.SHORT_LAST_WEEK) if short else (1, c.WEEKS)
    warm_up = FixedRule(sim, shared=True)
    for week in range(1, first_week):       # the same calm start for every system
        one_week(sim, warm_up)
    for week in range(first_week, last_week + 1):
        one_week(sim, agents, news if week == c.ALERT_WEEK else None)
    result = {"system": system, "scenario": scenario, "seed": seed, **measure(sim, first_week), **agents.stats}
    if system in ("fixed_rule", "fixed_rule_shared"):
        result.update(calls=0, failed_calls=0, tokens_in=0, tokens_out=0)
    else:
        result.update(brain.stats)
    return result, sim, agents


def measure(sim, first_week=1):
    """The measures of the proposal."""
    rows = [r for r in sim.history if r["week"] >= first_week]
    demand = [r["demand"] for r in rows]
    # Recovery: weeks from the start of the event until the last week with service below 95%.
    recovery = 0
    if sim.event:
        bad = [r["week"] for r in rows if r["week"] >= sim.event["start_week"] and r["served"] < 0.95 * r["demand"]]
        recovery = max(bad) - sim.event["start_week"] + 1 if bad else 0
    return {
        "total_cost": round(sum(r["total_cost"] for r in rows), 1),
        "service_level": round(sum(r["served"] for r in rows) / sum(demand), 4),
        "bullwhip": round(float(np.var([r["order_factory"] for r in rows]) / np.var(demand)), 3),
        "recovery_weeks": recovery,
    }
