"""The four company agents. Each one runs the same weekly loop, built with LangGraph:

    read alerts -> forecast -> propose 3 plans -> what-if simulator -> negotiate -> rule check -> place order -> review
                                    ^                                                   |
                                    +------------------ rejected: revise ---------------+

The LLM reads, proposes and negotiates. Python does all the calculations.
"""
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from . import config as c
from . import tools
from .llm import Offer, SimpleOrder, ThreePlans
from .memory import Memory

PLAN_INSTRUCTIONS = """You manage the {company} in a medicine supply chain. Goal: low total cost, and no patient without medicine.
Propose exactly 3 different order quantities: one careful, one balanced, one bold.
A calculator gives you a recommended order. Stay close to it in calm weeks. Move away from it only for a good reason, such as a reliable disruption.
An order arrives after 2 weeks. Too much stock costs money and can expire. Ignore rumours.
Give one short sentence per plan, and the number (1, 2 or 3) of your favourite."""

SIMPLE_INSTRUCTIONS = """You manage the {company} in a medicine supply chain. Goal: low total cost, and no patient without medicine.
Decide how many units to order this week. An order arrives after 2 weeks. Storage costs 0.25 per unit per week, a missing unit costs 10.
Give the quantity and one short reason."""

BUYER_INSTRUCTIONS = """You are the buyer for the {company}. You will soon run out of medicine, so you want a fast delivery contract from your supplier.
Normal price is 10 per unit. You may offer 8 to 20. A missing unit costs 10, so do not overpay.
Use decision "accept" to take the supplier's last offer, "offer" to make a new one, "reject" to stop. A signed contract is binding."""

SELLER_INSTRUCTIONS = """You are the seller for the {company}. Your customer asks for a fast delivery contract. Express delivery costs you 1.50 more per unit.
Promise only stock that is free. A signed contract is binding. You both want patients to get medicine.
Use decision "accept" to agree, "offer" to propose other numbers, "reject" to stop."""


class State(TypedDict, total=False):
    """The notes one agent carries through the loop in one week."""
    company: str
    forecast: dict
    recommended: int
    plans: list
    quantity: int
    contract_units: int
    contract_cost: float
    attempts: int
    problems: list


class CompanyAgents:
    def __init__(self, sim, brain, reader=None, use_reader=True, use_what_if=True, use_negotiation=True):
        self.sim, self.brain, self.reader = sim, brain, reader
        self.use_reader, self.use_what_if, self.use_negotiation = use_reader, use_what_if, use_negotiation
        self.alerts = []            # news of this run: {"week", "text", "details"}
        self.memory = Memory()
        self.last_forecast = {}     # what each company expected for this week
        self.log = []               # everything the agents did, shown on the dashboard
        self.stats = {"rejected_orders": 0, "fallbacks": 0, "contracts": 0}
        self.graph = self._build_graph()

    def _build_graph(self):
        g = StateGraph(State)
        steps = [self.read_alerts, self.forecast, self.propose_plans, self.what_if,
                 self.negotiate, self.rule_check, self.fixed_rule, self.place_order, self.review]
        for step in steps:
            g.add_node(step.__name__, step)
        g.add_edge(START, "read_alerts")
        g.add_edge("read_alerts", "forecast")
        g.add_edge("forecast", "propose_plans")
        g.add_edge("propose_plans", "what_if")
        g.add_edge("what_if", "negotiate")
        g.add_edge("negotiate", "rule_check")
        g.add_conditional_edges("rule_check", self.after_rule_check,
                                ["place_order", "propose_plans", "fixed_rule"])
        g.add_edge("fixed_rule", "place_order")
        g.add_edge("place_order", "review")
        g.add_edge("review", END)
        return g.compile()

    def run_week(self, company):
        self.graph.invoke({"company": company, "contract_units": 0, "contract_cost": 0.0,
                           "attempts": 0, "problems": []})

    # ---------- small helpers ----------
    def add_alert(self, text):
        self.alerts.append({"week": self.sim.week, "text": text, "details": None})

    def note(self, company, step, text):
        self.log.append({"week": self.sim.week, "company": company, "step": step, "text": text})

    def confirmed_events(self):
        """Only reliable news counts as a real event."""
        events = []
        for alert in self.alerts:
            d = alert["details"]
            if d and d.reliability == "reliable":
                events.append({"event": d.event, "severity": d.severity,
                               "duration_weeks": min(8, max(1, d.duration_weeks)),
                               "start_week": alert["week"] + c.WARNING_WEEKS})
        return events

    def situation(self):
        for e in self.confirmed_events():
            if self.sim.week < e["start_week"] + e["duration_weeks"]:
                return e["event"]
        return "calm"

    def raw_alerts(self):
        return "\n".join(f"(week {a['week']}) {a['text']}" for a in self.alerts)

    # ---------- the 8 steps ----------
    def read_alerts(self, state):
        if self.use_reader:
            for alert in self.alerts:
                if alert["details"] is None and not alert.get("failed"):   # the first company reads, all share the facts
                    alert["details"] = self.reader.read(alert["text"], self.brain)
                    d = alert["details"]
                    alert["failed"] = d is None
                    self.note(state["company"], "read alerts", "The alert could not be read." if d is None else
                              f"{d.event}, {d.severity}, {d.duration_weeks} weeks, {d.place}: {d.reliability}. {d.reason}")
        return {}

    def forecast(self, state):
        name = state["company"]
        f = tools.forecast_demand(self.sim.customer_demand, self.sim.week, self.confirmed_events())
        recommended = tools.best_order(self.sim.position(name), f)
        self.note(name, "forecast", f"Next 4 weeks: {f['expected']}. The optimiser recommends {recommended}.")
        return {"forecast": f, "recommended": recommended}

    def propose_plans(self, state):
        name, sim, f = state["company"], self.sim, state["forecast"]
        limit = c.FACTORY_CAPACITY if name == "factory" else c.TRUCK_LIMIT
        events = [e for e in self.confirmed_events() if sim.week < e["start_week"] + e["duration_weeks"]]
        raw = "" if self.use_reader else self.raw_alerts()
        news = raw or "; ".join(f"{e['event']} ({e['severity']}) in weeks {e['start_week']} to "
                                f"{e['start_week'] + e['duration_weeks'] - 1}" for e in events) or "none"
        question = (f"Week {sim.week} of {c.WEEKS}\n"
                    f"Stock: {sim.stock_of(name):.0f}\n"
                    f"Your customer waits for: {sim.order_to_fill(name):.0f}\n"
                    f"Arriving in the next 4 weeks: {[round(x) for x in sim.arrivals(name, 4)]}\n"
                    f"Expected patient demand, next 4 weeks: {f['expected']}\n"
                    f"Recommended order: {state['recommended']}\n"
                    f"Largest allowed order: {limit}\n"
                    f"{'News' if raw else 'Confirmed news'}: {news}\n"
                    f"Lessons: {' '.join(self.memory.recall(name, self.situation())) or 'none'}")
        if state["problems"]:
            question += f"\nYour last plan was REJECTED. Fix this: {' '.join(state['problems'])}"
        answer = self.brain.ask("propose_plans", ThreePlans, PLAN_INSTRUCTIONS.format(company=name), question,
                                {"recommended": state["recommended"], "events": events, "limit": limit, "raw_alert": raw})
        if answer is None or not answer.plans:
            self.note(name, "propose plans", "The LLM did not answer, so the fixed rule is used.")
            return {"plans": []}
        plans = [{"quantity": p.quantity, "idea": p.idea, "favourite": i == answer.favourite}
                 for i, p in enumerate(answer.plans[:3], start=1)]
        self.note(name, "propose plans", " | ".join(f"{p['quantity']}: {p['idea']}" for p in plans))
        return {"plans": plans}

    def what_if(self, state):
        name, sim, plans = state["company"], self.sim, state["plans"]
        if not plans:
            return {"quantity": state["recommended"]}
        if not self.use_what_if:        # ablation: trust the favourite of the LLM
            best = next((p for p in plans if p["favourite"]), plans[0])
            return {"quantity": best["quantity"]}
        results = [tools.test_plan(max(0, p["quantity"]), name, sim.week, sim.stock_of(name), sim.arrivals(name, 8),
                                   sim.order_to_fill(name) + sim.promised_by(name), sim.customer_demand,
                                   self.confirmed_events(), seed=sim.week) for p in plans]
        best = min(results, key=lambda r: r["expected_cost"])
        self.note(name, "what-if", " | ".join(f"{r['quantity']}: cost {r['expected_cost']}, shortage risk "
                                              f"{r['shortage_risk']:.0%}" for r in results) + f" -> {best['quantity']}")
        # a plan below zero must still reach the rule check
        return {"quantity": plans[results.index(best)]["quantity"]}

    def negotiate(self, state):
        """Buyer and seller speak in turns, up to 3 rounds. Python checks every number."""
        buyer, sim = state["company"], self.sim
        seller = c.SUPPLIER_OF.get(buyer)
        if not self.use_negotiation or not seller or state["attempts"] > 0:
            return {}
        need = tools.predicted_shortage(buyer, sim.week, sim.stock_of(buyer), sim.arrivals(buyer, 4),
                                        sim.order_to_fill(buyer), state["forecast"], self.confirmed_events())
        free = int(sim.free_stock_of(seller))
        if need < 5 or free < 5:
            return {}

        talk, last = [], None
        facts = {"need": need, "free": free, "week": sim.week}
        for round_number in range(1, c.NEGOTIATION_ROUNDS + 1):
            for speaker, role, instructions in ((buyer, "buyer", BUYER_INSTRUCTIONS), (seller, "seller", SELLER_INSTRUCTIONS)):
                private = f"You need about {need} units." if role == "buyer" else f"Your free stock: {free} units."
                question = (f"Week {sim.week}. Delivery can be in week {sim.week + 1} or {sim.week + 2}.\n{private}\n"
                            f"Largest contract: {c.CONTRACT_LIMIT} units. Round {round_number} of {c.NEGOTIATION_ROUNDS}.\n"
                            f"Talk so far:\n" + ("\n".join(talk) or "nothing yet"))
                answer = self.brain.ask(role, Offer, instructions.format(company=speaker), question,
                                        {**facts, "round": round_number, "last": last})
                if answer is None or answer.decision == "reject" or (answer.decision == "accept" and last is None):
                    talk.append(f"{speaker}: no deal")
                    self.note(buyer, "negotiate", " / ".join(talk))
                    return {}
                if answer.decision == "accept":
                    answer = last           # accept always means the last valid numbers on the table
                    cost = answer.quantity * answer.price
                    sim.sign_contract(buyer, seller, answer.quantity, answer.price, answer.delivery_week)
                    self.stats["contracts"] += 1
                    talk.append(f"{speaker}: accepted. CONTRACT: {answer.quantity} units, price {answer.price}, "
                                f"week {answer.delivery_week}")
                    self.note(buyer, "negotiate", " / ".join(talk))
                    return {"contract_units": answer.quantity, "contract_cost": cost}
                problems = tools.check_contract(answer.quantity, answer.price, answer.delivery_week, sim.week, free)
                problems += tools.check_order(buyer, 0, sim.spending[buyer], answer.quantity * answer.price)
                line = f"{speaker}: {answer.quantity} units, price {answer.price}, week {answer.delivery_week}"
                if problems:
                    talk.append(f"{line} (NOT ALLOWED: {' '.join(problems)})")
                    if role == "buyer":
                        break               # the seller cannot answer a forbidden offer
                else:
                    talk.append(f"{line} ({answer.message[:120]})")
                    last = answer
        self.note(buyer, "negotiate", " / ".join(talk) + " / no deal after 3 rounds")
        return {}

    def rule_check(self, state):
        name = state["company"]
        order = state["quantity"]
        if order > 0:
            order = max(0, order - state["contract_units"])    # contract units need no second order
        problems = tools.check_order(name, order, self.sim.spending[name], state["contract_cost"])
        if problems:
            self.stats["rejected_orders"] += 1
            self.note(name, "rule check", f"REJECTED {order}: {' '.join(problems)}")
            return {"problems": problems, "attempts": state["attempts"] + 1}
        return {"problems": [], "quantity": order}

    def after_rule_check(self, state):
        if not state["plans"]:
            return "fixed_rule"
        if not state["problems"]:
            return "place_order"
        return "propose_plans" if state["attempts"] < c.MAX_ATTEMPTS else "fixed_rule"

    def fixed_rule(self, state):
        """The safe way out: the base-stock formula, cut down to the limits."""
        name = state["company"]
        self.stats["fallbacks"] += 1
        order = max(0, state["recommended"] - state["contract_units"])
        order = tools.largest_allowed_order(name, order, self.sim.spending[name], state["contract_cost"])
        self.note(name, "fixed rule", f"The safe fixed rule orders {order}.")
        return {"quantity": order}

    def place_order(self, state):
        self.sim.place_order(state["company"], state["quantity"])
        self.note(state["company"], "place order", f"Ordered {state['quantity']} units.")
        return {}

    def review(self, state):
        name = state["company"]
        if name in self.last_forecast:
            self.memory.save(name, self.sim.week, self.situation(), self.last_forecast[name],
                             self.sim.customer_demand[-1])
        self.last_forecast[name] = state["forecast"]["expected"][0]
        return {}


class SimpleAgents(CompanyAgents):
    """The comparison system "llm_only": one LLM question per week. No tools, no negotiation."""

    def run_week(self, name):
        sim = self.sim
        question = (f"Week {sim.week} of {c.WEEKS}\n"
                    f"Stock: {sim.stock_of(name):.0f}\n"
                    f"On the way to you: {sim.incoming(name):.0f}\n"
                    f"Your customer waits for: {sim.order_to_fill(name):.0f}\n"
                    f"Patient demand in the last weeks: {[round(d) for d in sim.customer_demand[-6:]]}\n"
                    f"News: {self.raw_alerts() or 'none'}")
        answer = self.brain.ask("simple_order", SimpleOrder, SIMPLE_INSTRUCTIONS.format(company=name), question,
                                {"stock": sim.stock_of(name), "incoming": sim.incoming(name),
                                 "to_fill": sim.order_to_fill(name), "raw_alert": self.raw_alerts()})
        if answer is None:          # failed call: use the fixed rule and count it
            self.stats["fallbacks"] += 1
            wanted = tools.best_order(sim.position(name), tools.forecast_demand(sim.customer_demand, sim.week))
        else:
            wanted = answer.quantity
        if tools.check_order(name, wanted, sim.spending[name]):
            self.stats["rejected_orders"] += 1
            wanted = tools.largest_allowed_order(name, wanted, sim.spending[name])
        sim.place_order(name, wanted)
        self.note(name, "place order", f"Ordered {wanted}. {answer.reason if answer else 'Fixed rule.'}")


class FixedRule:
    """The baseline without an LLM: the base-stock formula with an exponential smoothing forecast.

    shared=False: a company only sees the orders of its own customer (the usual situation).
    shared=True:  every company sees the real patient demand, as in ChainMind.
    """

    def __init__(self, sim, shared=False):
        self.sim, self.shared = sim, shared
        self.log = []
        self.stats = {"rejected_orders": 0, "fallbacks": 0, "contracts": 0}

    def add_alert(self, text):
        pass        # a formula cannot read news

    def run_week(self, name):
        sim = self.sim
        if self.shared or name == "pharmacy":
            history = sim.customer_demand
        else:
            history = sim.order_history[c.CUSTOMER_OF[name]]
        wanted = tools.best_order(sim.position(name), tools.forecast_demand(history, sim.week))
        sim.place_order(name, tools.largest_allowed_order(name, wanted, sim.spending[name]))
