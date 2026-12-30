"""Small tests. Run them with:  python -m pytest"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from chainmind import config as c, tools
from chainmind.agents import CompanyAgents
from chainmind.alerts import AlertReader, load_alerts
from chainmind.llm import Plan, PracticeBrain, ThreePlans
from chainmind.memory import Memory
from chainmind.run import pick_alert, run_simulation
from chainmind.simulator import SupplyChain
from score_alert_reader import f1_score

READER = AlertReader(simple=True)


def test_same_seed_same_patients():
    assert list(SupplyChain(3).base_demand) == list(SupplyChain(3).base_demand)
    assert list(SupplyChain(3).base_demand) != list(SupplyChain(4).base_demand)


@pytest.mark.parametrize("scenario", c.SCENARIOS)
def test_no_medicine_appears_or_disappears(scenario):
    """Everything made = everything served + expired + still in the system."""
    _, sim, _ = run_simulation("chainmind", scenario, 1, PracticeBrain(), READER)
    start = 4 * c.START_STOCK + 8 * c.AVERAGE_DEMAND
    made = 0
    for row in sim.history:
        capacity = c.FACTORY_CAPACITY
        if sim.event_is_active("factory_shutdown", row["week"]):
            capacity *= 1 - c.SHUTDOWN_LOSS[sim.event["severity"]]
        made += min(row["order_factory"], capacity)
    served = sum(r["served"] for r in sim.history)
    expired = sum(r["expiry"] for r in sim.history) / c.EXPIRY_COST
    left = sum(sim.stock_of(n) + sim.incoming(n) for n in c.COMPANIES)
    assert start + made == pytest.approx(served + expired + left)


def test_alerts_file():
    alerts = load_alerts()
    assert len(alerts) == 120 and alerts["text"].is_unique
    assert (alerts["split"] == "test").sum() == 60
    assert (alerts["reliability"] == "unreliable").sum() == 30
    assert set(load_alerts("test")["severity"]) == {"low", "medium", "high"}


def test_reader_never_sees_test_alerts():
    test_texts = set(load_alerts("test")["text"])
    for text in list(test_texts)[:10]:
        assert not set(READER.find_similar(text)["text"]) & test_texts


def test_forecast_uses_confirmed_surge():
    event = {"event": "demand_surge", "severity": "high", "start_week": 8, "duration_weeks": 3}
    assert tools.forecast_demand([100] * 6, 6, [event])["expected"][1] > 180
    assert tools.forecast_demand([100] * 6, 6)["expected"][1] == pytest.approx(100)


def test_rule_check():
    assert tools.check_order("pharmacy", 100, []) == []
    assert tools.check_order("pharmacy", 400, [])
    assert tools.check_order("factory", 200, [])
    assert tools.check_order("pharmacy", 100, [2600, 2600, 2600])
    assert tools.check_contract(50, 12, 5, 4, 60) == []
    assert tools.check_contract(80, 12, 5, 4, 60)


def test_contract_is_delivered_in_one_week():
    sim = SupplyChain(0)
    sim.start_week()
    sim.sign_contract("pharmacy", "wholesaler", 20, 12, 2)
    for name in c.COMPANIES:
        sim.place_order(name, 0)
    sim.end_week()
    assert sim.contracts[0]["status"] == "delivered"
    assert any(t["arrive"] == 2 and t["from_contract"] for t in sim.on_the_way["pharmacy"])


class BadBrain(PracticeBrain):
    """Always wants far too much."""
    def _propose_plans(self, f):
        return ThreePlans(plans=[Plan(quantity=9999, idea="x")] * 3, favourite=1)


class SilentBrain(PracticeBrain):
    """Every call fails."""
    def ask(self, *args, **kwargs):
        return None


def test_two_rejections_then_fixed_rule():
    _, sim, agents = run_simulation("chainmind", "normal", 0, BadBrain(), READER)
    assert agents.stats["fallbacks"] == 4 * c.WEEKS
    assert agents.stats["rejected_orders"] == 2 * 4 * c.WEEKS


def test_failed_calls_do_not_stop_the_run():
    result, _, _ = run_simulation("chainmind", "factory_shutdown", 0, SilentBrain(), READER)
    assert result["service_level"] > 0.5


def test_rumour_is_not_an_event():
    text, event = pick_alert("false_rumour", 0)
    assert text and event is None
    _, _, agents = run_simulation("chainmind", "false_rumour", 0, PracticeBrain(), READER)
    if agents.alerts[0]["details"].reliability == "unreliable":
        assert agents.confirmed_events() == []


def test_memory():
    memory = Memory()
    memory.save("pharmacy", 8, "demand_surge", 100, 180)
    assert "too low" in memory.recall("pharmacy", "demand_surge")[0]
    assert memory.recall("factory", "demand_surge") == []


def test_f1():
    assert f1_score(["a", "b"], ["a", "b"]) == 1
    assert f1_score(["a", "a"], ["b", "b"]) == 0


def test_short_run():
    result, sim, _ = run_simulation("chainmind", "factory_shutdown", 0, PracticeBrain(), READER, short=True)
    full, _, _ = run_simulation("chainmind", "factory_shutdown", 0, PracticeBrain(), READER)
    assert len(sim.history) == c.SHORT_LAST_WEEK
    assert result["calls"] < full["calls"]
