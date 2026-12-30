"""Practical 7: a shop that learns how much to order, when the goods arrive days later.

Agents:
  Retailer      sells to customers and decides the order
  Distributor   fills the orders and buys from the factory
  Factory       makes the goods

Try it:   python -m practicals.p07_supply
Measure:  python -m practicals.p07_supply measure
"""
import json
import random
import sys
from collections import namedtuple
from pathlib import Path

import mesa
import numpy as np

# demand: every value in the list is equally likely on a day.
# holding: cost for each item in stock per day. waiting: cost for each waiting customer per day.
Product = namedtuple("Product", "demand price holding waiting order_cost")
PRODUCTS = {
    "Rice packs": Product([1, 2, 3, 4], 10, 1, 4, 3),               # normal demand
    "Umbrellas": Product([0, 0, 0, 1, 2, 8], 10, 1, 3, 3),          # quiet, with sudden peaks
    "Fresh milk": Product([3, 4, 4, 5], 10, 2.5, 6, 3),             # expensive to keep
}
Message = namedtuple("Message", "day sender receiver kind quantity arrives")


# ---------- 1. Four ways to decide the order ----------
# position = items in stock + items on the way - items that customers still wait for

class LabRule:
    """Order only when a customer cannot be served, and only that amount."""
    name = "Order when empty (lab)"

    def choose(self, position):
        return max(0, -position)


class OrderUpTo:
    """Every day, fill the position up to a target."""
    name = "Order up to a target"

    def __init__(self, target):
        self.target = target

    def choose(self, position):
        return max(0, self.target - position)


class ReorderPoint:
    """Wait until the position is low, and then order up to a high level."""
    name = "Reorder point"

    def __init__(self, low, high):
        self.low, self.high = low, high

    def choose(self, position):
        return self.high - position if position <= self.low else 0


class QLearner:
    """Learn the best order for each position from experience."""
    name = "Q-learning agent"
    ACTIONS = [0, 2, 4, 6, 8]  # noqa: RUF012

    def __init__(self, seed=0):
        self.q = np.zeros((61, len(self.ACTIONS)))              # one row for each position from -20 to 40
        self.visits = np.zeros_like(self.q)
        self.epsilon = 0.0                                      # chance to try a random order
        self.learning = True
        self.random = random.Random(seed)

    def row(self, position):
        return min(60, max(0, position + 20))

    def choose(self, position):
        if self.random.random() < self.epsilon:
            return self.random.choice(self.ACTIONS)             # explore
        return self.ACTIONS[int(self.q[self.row(position)].argmax())]       # use what it knows

    def learn(self, position, order, reward, next_position):
        if not self.learning:
            return
        s, a, s2 = self.row(position), self.ACTIONS.index(order), self.row(next_position)
        self.visits[s, a] += 1
        alpha = max(0.02, self.visits[s, a] ** -0.7)            # big steps at first, small steps later
        self.q[s, a] += alpha * (reward + 0.95 * self.q[s2].max() - self.q[s, a])


# ---------- 2. The agents ----------

class Company(mesa.Agent):
    def __init__(self, name, model, stock):
        super().__init__(name, model)
        self.stock, self.owed, self.on_order = stock, 0, 0
        self.orders = []

    @property
    def position(self):
        return self.stock + self.on_order - self.owed

    def receive(self, message):
        if message.kind == "delivery":
            self.stock += message.quantity
            self.on_order -= message.quantity
        else:                                                   # an order from a customer company
            self.owed += message.quantity

    def ship(self):
        """Give as much as possible of what is owed. The rest waits."""
        quantity = min(self.stock, self.owed)
        self.stock -= quantity
        self.owed -= quantity
        return quantity

    def order(self, supplier, quantity):
        self.orders.append(quantity)
        if quantity:
            self.on_order += quantity
            self.model.send(self.unique_id, supplier, "order", quantity, delay=0)


class Retailer(Company):
    def __init__(self, model, rule):
        super().__init__("Retailer", model, stock=8)
        self.rule = rule
        self.demand, self.served, self.profit = [], [], []
        self.yesterday = None

    def step(self):
        product = self.model.product
        # 1. Sell. Customers who already wait are served first.
        demand = self.random.choice(product.demand)
        self.served.append(min(demand, max(0, self.stock - self.owed)))
        self.demand.append(demand)
        self.owed += demand
        sold = self.ship()
        profit = sold * product.price - self.stock * product.holding - self.owed * product.waiting

        # 2. KEY IDEA: judge YESTERDAY's order only now, after goods and customers have moved.
        if self.yesterday and hasattr(self.rule, "learn"):
            position, order, cost = self.yesterday
            self.rule.learn(position, order, profit - cost, self.position)

        # 3. Decide today's order.
        position = self.position
        order = self.rule.choose(position)
        cost = product.order_cost if order else 0
        self.order("Distributor", order)
        self.yesterday = (position, order, cost)
        self.profit.append(profit - cost)


class Distributor(Company):
    def __init__(self, model):
        super().__init__("Distributor", model, stock=20)
        self.received = []                                      # the last orders from the shop

    def receive(self, message):
        super().receive(message)
        if message.kind == "order":
            self.received[-1] += message.quantity

    def step(self):
        quantity = self.ship()
        if quantity:
            self.model.send("Distributor", "Retailer", "delivery", quantity, self.model.delivery_days)
        # Guess the future from the last five days. This reaction makes orders jump (bullwhip effect).
        average = np.mean(self.received[-5:])
        target = round(average * (self.model.delivery_days + 3)) + 6
        self.order("Factory", max(0, target - self.position))


class Factory(Company):
    def receive(self, message):
        self.model.made += message.quantity                     # the factory can always produce
        self.model.send("Factory", message.sender, "delivery", message.quantity, self.model.delivery_days)


class SupplyChain(mesa.Model):
    def __init__(self, rule, product=PRODUCTS["Rice packs"], delivery_days=2, seed=1):
        super().__init__()
        self.random = random.Random(seed)
        self.product, self.delivery_days = product, delivery_days
        self.day, self.made = 0, 0
        self.travelling, self.log, self.history = [], [], []
        self.retailer, self.distributor = Retailer(self, rule), Distributor(self)
        self.companies = {"Retailer": self.retailer, "Distributor": self.distributor,
                          "Factory": Factory("Factory", self, stock=0)}

    def send(self, sender, receiver, kind, quantity, delay):
        message = Message(self.day, sender, receiver, kind, quantity, self.day + delay)
        self.travelling.append(message)
        self.log.append(message)

    def deliver(self):
        """Give every message that has arrived to its receiver."""
        while arrived := [m for m in self.travelling if m.arrives <= self.day]:
            self.travelling = [m for m in self.travelling if m.arrives > self.day]
            for message in arrived:
                self.companies[message.receiver].receive(message)

    def step(self):
        self.distributor.received.append(0)
        self.deliver()
        self.retailer.step()
        self.deliver()
        self.distributor.step()
        self.deliver()
        self.history.append({"Day": self.day, "Demand": self.retailer.demand[-1], "Shop stock": self.retailer.stock,
                             "Waiting customers": self.retailer.owed, "Shop order": self.retailer.orders[-1],
                             "Distributor order": self.distributor.orders[-1]})
        self.day += 1

    def run(self, days=200):
        for _ in range(days):
            self.step()
        return self

    def report(self, skip=20):
        """The results without the first days, because the start is not typical."""
        shop = self.retailer
        demand_swing = np.var(shop.demand[skip:]) or 1
        return {"Profit per day": float(np.mean(shop.profit[skip:])),
                "Served at once (%)": 100 * sum(shop.served[skip:]) / max(1, sum(shop.demand[skip:])),
                "Order swing, shop": float(np.var(shop.orders[skip:]) / demand_swing),
                "Order swing, distributor": float(np.var(self.distributor.orders[skip:]) / demand_swing)}


# ---------- 3. Train, tune and compare ----------

def train(product, delivery_days=2, rounds=400, seed=0):
    """Let the Q-learning agent practise in many rounds of 100 days.

    Return the agent and its profit per day while it learns (40 points for the chart).
    """
    agent, profit = QLearner(seed), []
    for number in range(rounds):
        agent.epsilon = max(0.02, 1 - number / (0.6 * rounds))      # first explore a lot, then less and less
        chain = SupplyChain(agent, product, delivery_days, seed=10_000 + 1_000 * seed + number)
        profit.append(np.mean(chain.run(100).retailer.profit))      # these are not the test days
    agent.epsilon, agent.learning = 0.0, False                      # finished: only use what it knows
    return agent, np.array(profit).reshape(40, -1).mean(axis=1).round(2).tolist()


def tune(product, delivery_days=2):
    """Find the best settings for the two standard rules, also not on the test days."""
    def profit(rule):
        return SupplyChain(rule, product, delivery_days, seed=20_000).run(600).report()["Profit per day"]
    return (max([OrderUpTo(t) for t in range(4, 34)], key=profit),
            max([ReorderPoint(low, low + more) for low in range(0, 26, 2) for more in [2, 4, 6, 8, 12]], key=profit))


def compare(product, agent, runs=30, days=200):
    """Every rule gets the same test runs."""
    rows = []
    for rule in [LabRule(), *tune(product), agent]:
        reports = [SupplyChain(rule, product, seed=s).run(days).report() for s in range(runs)]
        settings = ", ".join(f"{k} {v}" for k, v in vars(rule).items() if isinstance(v, int) and k != "learning")
        rows.append({"Rule": rule.name, "Settings": settings,
                     **{k: round(float(np.mean([r[k] for r in reports])), 2) for k in reports[0]}})
    return rows


def measure():
    result = {"runs": 30, "days": 200, "training_days": 40_000, "delivery_days": 2, "products": {}}
    for name, product in PRODUCTS.items():
        agent, profit = train(product)
        rows = compare(product, agent)
        result["products"][name] = {"rows": rows, "learning": profit}
        print("\n" + name)
        for row in rows:
            print("  ", row)
    Path("results/p07.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print("\nSaved to results/p07.json")


def demo():
    print("Training for 40,000 simulated days ...")
    agent, _ = train(PRODUCTS["Rice packs"])
    for rule in [LabRule(), agent]:
        report = SupplyChain(rule).run().report()
        print(f"{rule.name:24} profit per day {report['Profit per day']:6.1f} | "
              f"served at once {report['Served at once (%)']:.0f} %")
    print("\nWhat the agent learned:")
    for position in range(0, 13, 2):
        print(f"  position {position:3} -> order {agent.choose(position)}")


if __name__ == "__main__":
    measure() if "measure" in sys.argv else demo()