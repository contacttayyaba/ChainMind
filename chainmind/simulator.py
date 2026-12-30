"""The supply chain simulator.

One medicine moves through four companies:
    factory -> distributor -> wholesaler -> pharmacy -> patients

One simulated week looks like this:
    1. start_week()   deliveries arrive, old medicine expires, patients buy
    2. place_order()  every company places one order (pharmacy first)
    3. end_week()     trucks leave, costs are counted
"""
import numpy as np

from . import config as c


class SupplyChain:
    def __init__(self, seed=0, event=None):
        """event is a dictionary such as
        {"event": "demand_surge", "severity": "high", "duration_weeks": 4, "start_week": 8}
        or None when nothing special happens."""
        self.event = event
        self.week = 0

        # Demand is created once from the seed.
        # The same seed always gives the same patients, so every system gets a fair test.
        random = np.random.default_rng(seed)
        demand = random.normal(c.AVERAGE_DEMAND, c.DEMAND_SPREAD, c.WEEKS)
        self.base_demand = np.maximum(0, demand).round()

        # Stock is a list of batches: [week_made, quantity]
        self.stock = {name: [[-6 + 2 * i, c.START_STOCK]] for i, name in enumerate(c.COMPANIES)}
        # Deliveries on the way: {"arrive": week, "batches": [...], "from_contract": bool}
        self.on_the_way = {name: [] for name in c.COMPANIES}
        for i, name in enumerate(c.COMPANIES):
            for arrive in (1, 2):
                self.on_the_way[name].append(
                    {"arrive": arrive, "batches": [[-4 + 2 * i, c.AVERAGE_DEMAND]], "from_contract": False})

        self.owes = {name: 0 for name in c.COMPANIES}         # units owed to the customer
        self.order_now = {name: 0 for name in c.COMPANIES}    # this week's orders
        self.order_history = {name: [] for name in c.COMPANIES}
        self.spending = {name: [] for name in c.COMPANIES}
        self.contracts = []                                   # the contract ledger
        self.customer_demand = []
        self.history = []                                     # one row per week

    # ---------- small helpers ----------
    def stock_of(self, name):
        return sum(quantity for _, quantity in self.stock[name])

    def promised_by(self, name):
        """Stock this company has promised in contracts but not sent yet."""
        return sum(k["quantity"] for k in self.contracts if k["seller"] == name and k["status"] == "signed")

    def promised_to(self, name):
        return sum(k["quantity"] for k in self.contracts if k["buyer"] == name and k["status"] == "signed")

    def free_stock_of(self, name):
        return self.stock_of(name) - self.promised_by(name)

    def incoming(self, name):
        """Units on the way to this company."""
        return sum(q for truck in self.on_the_way[name] for _, q in truck["batches"])

    def arrivals(self, name, weeks_ahead):
        """How many units arrive in each of the next weeks."""
        result = [0] * weeks_ahead
        for truck in self.on_the_way[name]:
            index = truck["arrive"] - self.week - 1
            if 0 <= index < weeks_ahead:
                result[index] += sum(q for _, q in truck["batches"])
        for k in self.contracts:
            index = k["delivery_week"] - self.week - 1
            if k["buyer"] == name and k["status"] == "signed" and 0 <= index < weeks_ahead:
                result[index] += k["quantity"]
        return result

    def order_to_fill(self, name):
        """What the customer of this company wants right now (new order + old debt)."""
        if name == "pharmacy":
            return 0    # patients were already served in start_week()
        return self.owes[name] + self.order_now[c.CUSTOMER_OF[name]]

    def position(self, name):
        """Inventory position = what we have + what is coming - what we must send."""
        supplier = c.SUPPLIER_OF.get(name)
        supplier_debt = self.owes[supplier] if supplier else 0
        return (self.stock_of(name) + self.incoming(name) + supplier_debt + self.promised_to(name)
                - self.promised_by(name) - self.order_to_fill(name))

    def event_is_active(self, kind, week=None):
        week = self.week if week is None else week
        e = self.event
        return bool(e and e["event"] == kind
                    and e["start_week"] <= week < e["start_week"] + e["duration_weeks"])

    # ---------- step 1 ----------
    def start_week(self):
        self.week += 1
        self.row = {"week": self.week, "storage": 0, "shortage": 0, "late": 0, "expiry": 0, "transport": 0}
        self.order_now = {name: 0 for name in c.COMPANIES}

        for name in c.COMPANIES:
            # trucks arrive
            still_driving = []
            for truck in self.on_the_way[name]:
                if truck["arrive"] <= self.week:
                    self.stock[name].extend(truck["batches"])
                else:
                    still_driving.append(truck)
            self.on_the_way[name] = still_driving
            # old medicine is thrown away
            fresh = []
            for made, quantity in sorted(self.stock[name]):
                if self.week - made > c.SHELF_LIFE_WEEKS:
                    self.row["expiry"] += quantity * c.EXPIRY_COST
                else:
                    fresh.append([made, quantity])
            self.stock[name] = fresh

        # patients come to the pharmacy
        demand = self.base_demand[self.week - 1]
        if self.event_is_active("demand_surge"):
            demand = round(demand * (1 + c.SURGE_EXTRA[self.event["severity"]]))
        served = sum(q for _, q in self._take("pharmacy", demand))
        missing = demand - served
        self.customer_demand.append(float(demand))
        self.row.update(demand=float(demand), served=float(served))
        self.row["shortage"] = missing * c.SHORTAGE_COST

    def _take(self, name, quantity):
        """Take units out of stock, oldest first. Returns the batches taken."""
        taken = []
        self.stock[name].sort()
        while quantity > 0 and self.stock[name]:
            made, available = self.stock[name][0]
            amount = min(quantity, available)
            taken.append([made, amount])
            quantity -= amount
            if amount == available:
                self.stock[name].pop(0)
            else:
                self.stock[name][0][1] -= amount
        return taken

    # ---------- step 2 ----------
    def place_order(self, name, quantity):
        quantity = float(max(0, round(quantity)))
        self.order_now[name] = quantity
        self.order_history[name].append(quantity)
        cost = quantity * c.UNIT_PRICE
        cost += sum(k["quantity"] * k["price"] for k in self.contracts
                    if k["buyer"] == name and k["signed_week"] == self.week)
        self.spending[name].append(cost)

    def sign_contract(self, buyer, seller, quantity, price, delivery_week):
        contract = {"signed_week": self.week, "buyer": buyer, "seller": seller,
                    "quantity": float(quantity), "price": float(price),
                    "delivery_week": int(delivery_week), "status": "signed"}
        self.contracts.append(contract)
        return contract

    # ---------- step 3 ----------
    def end_week(self):
        # contracts are binding, so they are sent before normal orders
        for k in self.contracts:
            if k["status"] == "signed" and k["delivery_week"] - c.EXPRESS_WEEKS <= self.week:
                batches = self._take(k["seller"], k["quantity"])
                sent = sum(q for _, q in batches)
                self._send(k["buyer"], batches, k["delivery_week"], from_contract=True)
                self.row["transport"] += sent * c.EXPRESS_COST
                k["status"] = "delivered" if sent >= k["quantity"] else "broken"

        # normal orders
        for seller, buyer in c.CUSTOMER_OF.items():
            wanted = self.owes[seller] + self.order_now[buyer]
            can_send = min(wanted, max(0, self.free_stock_of(seller)))
            batches = self._take(seller, can_send)
            delay = c.DELIVERY_WEEKS
            if buyer == c.BLOCKED_ROUTE_BUYER and self.event_is_active("transport_block"):
                delay += c.BLOCK_DELAY[self.event["severity"]]
            self._send(buyer, batches, self.week + delay)
            self.owes[seller] = wanted - can_send
            self.row["transport"] += can_send * c.TRANSPORT_COST
            self.row["late"] += self.owes[seller] * c.LATE_COST

        # the factory makes new medicine
        capacity = c.FACTORY_CAPACITY
        if self.event_is_active("factory_shutdown"):
            capacity = capacity * (1 - c.SHUTDOWN_LOSS[self.event["severity"]])
        made = min(self.order_now["factory"], capacity)
        self._send("factory", [[self.week, made]], self.week + c.DELIVERY_WEEKS)

        for name in c.COMPANIES:
            self.row["storage"] += self.stock_of(name) * c.STORAGE_COST
            self.row[f"stock_{name}"] = float(self.stock_of(name))
            self.row[f"order_{name}"] = self.order_now[name]
        self.row["total_cost"] = sum(self.row[k] for k in ("storage", "shortage", "late", "expiry", "transport"))
        self.history.append(self.row)

    def _send(self, buyer, batches, arrive, from_contract=False):
        batches = [b for b in batches if b[1] > 0]
        if batches:
            self.on_the_way[buyer].append({"arrive": arrive, "batches": batches, "from_contract": from_contract})
