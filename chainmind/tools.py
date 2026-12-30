"""The calculation tools of the agents. Python does all the maths, never the LLM.

    forecast_demand   - demand forecaster (exponential smoothing)
    best_order        - order optimiser (base-stock formula)
    test_plan         - what-if simulator (Monte Carlo)
    check_order       - rule check for orders
    check_contract    - rule check for contracts
"""
import numpy as np

from . import config as c


# ---------------------------------------------------------------- forecaster
def surge_factor(week, events):
    """How much a CONFIRMED demand surge multiplies demand in a given week."""
    for e in events:
        if e["event"] == "demand_surge" and e["start_week"] <= week < e["start_week"] + e["duration_weeks"]:
            return 1 + c.SURGE_EXTRA[e["severity"]]
    return 1.0


def forecast_demand(history, week, events=(), weeks_ahead=c.FORECAST_WEEKS):
    """Predict the next weeks.

    Exponential smoothing: new level = 0.3 x newest week + 0.7 x old level.
    Surge weeks are first divided by the surge, so that they do not disturb the normal level.
    """
    level = c.AVERAGE_DEMAND
    errors = []
    first_week = week - len(history) + 1
    for i, demand in enumerate(history):
        normal_demand = demand / surge_factor(first_week + i, events)
        errors.append(normal_demand - level)
        level = c.SMOOTHING * normal_demand + (1 - c.SMOOTHING) * level

    # The spread mixes the usual spread with the errors we really made.
    spread = float(np.sqrt((4 * c.DEMAND_SPREAD ** 2 + sum(e * e for e in errors)) / (4 + len(errors))))
    expected = [level * surge_factor(week + k, events) for k in range(1, weeks_ahead + 1)]
    return {
        "expected": [round(x, 1) for x in expected],
        "low": [round(max(0, x - 1.65 * spread), 1) for x in expected],
        "high": [round(x + 1.65 * spread, 1) for x in expected],
        "spread": round(spread, 1),
    }


# ---------------------------------------------------------------- optimiser
def best_order(position, forecast):
    """Base-stock formula: order enough to bring stock back up to a target level.

    target = demand until this order arrives + safety stock
    """
    weeks = c.DELIVERY_WEEKS
    safety_stock = c.SAFETY_FACTOR * forecast["spread"] * np.sqrt(weeks)
    target = sum(forecast["expected"][:weeks]) + safety_stock
    return max(0, round(target - position))


def predicted_shortage(company, week, stock, arrivals, to_fill, forecast, events=()):
    """Units that will be missing BEFORE a normal order can arrive. Only a fast contract can help then.

    A normal order takes 2 weeks, so we look 1 week ahead. If the road is blocked we look 2 weeks ahead.
    """
    _, delay = supply_effect(company, week, events)
    weeks = min(2, delay - 1)
    return round(max(0, sum(forecast["expected"][:weeks]) + to_fill - stock - sum(arrivals[:weeks])))


# ---------------------------------------------------------------- what-if simulator
def test_plan(quantity, company, week, stock, arrivals, to_fill, history, events=(), seed=0):
    """Try one plan 200 times with random demand. Returns average cost and shortage risk.

    After this week's order the company follows the base-stock formula.
    Two assumptions keep it simple:
      - a company sees patient demand as its future demand;
      - during a factory shutdown, companies below the factory get part of their order.
    """
    weeks = c.WHAT_IF_WEEKS
    forecast = forecast_demand(history, week, events, weeks + 3)
    expected = np.array(forecast["expected"])
    random = np.random.default_rng(seed)
    demand = np.maximum(0, random.normal(expected[:weeks], forecast["spread"], (c.WHAT_IF_RUNS, weeks)))

    coming = np.zeros((c.WHAT_IF_RUNS, weeks + 8))
    coming[:, :len(arrivals)] += arrivals
    limit = c.FACTORY_CAPACITY if company == "factory" else c.TRUCK_LIMIT
    safety_stock = c.SAFETY_FACTOR * forecast["spread"] * np.sqrt(c.DELIVERY_WEEKS)
    shortage_price = c.SHORTAGE_COST if company == "pharmacy" else c.SHORTAGE_COST / 2

    on_hand = np.full(c.WHAT_IF_RUNS, float(stock - to_fill))   # below zero = units we owe
    cost = np.zeros(c.WHAT_IF_RUNS)
    short = np.zeros(c.WHAT_IF_RUNS)

    order = np.full(c.WHAT_IF_RUNS, float(quantity))
    for w in range(weeks):
        # the order of week (week + w) leaves now
        share, delay = supply_effect(company, week + w, events)
        coming[:, w + delay - 1] += np.minimum(order, limit) * share
        # one week later: a delivery arrives and customers buy
        on_hand += coming[:, w] - demand[:, w]
        missing = np.maximum(0, -on_hand)
        cost += np.maximum(0, on_hand) * c.STORAGE_COST + missing * shortage_price
        short += missing
        if company == "pharmacy":
            on_hand = np.maximum(0, on_hand)    # patients do not wait
        # next order from the base-stock formula
        target = expected[w + 1:w + 1 + c.DELIVERY_WEEKS].sum() + safety_stock
        order = np.maximum(0, target - on_hand - coming[:, w + 1:].sum(axis=1))

    return {"quantity": round(quantity), "expected_cost": round(float(cost.mean())),
            "shortage_risk": round(float((short > 1).mean()), 2)}


def supply_effect(company, week, events):
    """What a CONFIRMED event does to an order placed in this week: (share that comes, weeks needed)."""
    share, delay = 1.0, c.DELIVERY_WEEKS
    for e in events:
        if e["start_week"] <= week < e["start_week"] + e["duration_weeks"]:
            if e["event"] == "factory_shutdown":
                loss = c.SHUTDOWN_LOSS[e["severity"]]
                share = 1 - loss if company == "factory" else 1 - loss / 2
            if e["event"] == "transport_block" and company == c.BLOCKED_ROUTE_BUYER:
                delay += c.BLOCK_DELAY[e["severity"]]
    return share, delay


# ---------------------------------------------------------------- rule check
def check_order(company, quantity, past_spending, contract_cost=0):
    """Returns a list of problems. An empty list means the order is allowed."""
    problems = []
    if quantity < 0:
        problems.append("The order cannot be below zero.")
    limit = c.FACTORY_CAPACITY if company == "factory" else c.TRUCK_LIMIT
    if quantity > limit:
        problems.append(f"Capacity: {quantity} units is above the limit of {limit}.")
    recent = sum(past_spending[-(c.BUDGET_WEEKS - 1):]) + contract_cost
    if recent + quantity * c.UNIT_PRICE > c.BUDGET_LIMIT:
        allowed = max(0, int((c.BUDGET_LIMIT - recent) // c.UNIT_PRICE))
        problems.append(f"Budget: only {allowed} units can be paid for this week.")
    return problems


def largest_allowed_order(company, quantity, past_spending, contract_cost=0):
    """Cut an order down until it passes the rule check."""
    limit = c.FACTORY_CAPACITY if company == "factory" else c.TRUCK_LIMIT
    recent = sum(past_spending[-(c.BUDGET_WEEKS - 1):]) + contract_cost
    affordable = int((c.BUDGET_LIMIT - recent) // c.UNIT_PRICE)
    return max(0, min(round(quantity), limit, affordable))


def check_contract(quantity, price, delivery_week, week, free_stock):
    problems = []
    if not 0 < quantity <= c.CONTRACT_LIMIT:
        problems.append(f"A contract must be between 1 and {c.CONTRACT_LIMIT} units.")
    if quantity > free_stock:
        problems.append(f"The seller has only {free_stock:.0f} free units.")
    if not c.PRICE_RANGE[0] <= price <= c.PRICE_RANGE[1]:
        problems.append(f"The price must be between {c.PRICE_RANGE[0]} and {c.PRICE_RANGE[1]}.")
    if delivery_week not in (week + 1, week + 2):
        problems.append("Delivery must be in one or two weeks.")
    return problems
