"""Practical 2: a cinema seat planner that keeps groups together.

Two kinds of agents:
  CustomerGroup  arrives at its own time and asks for seats
  BoxOffice      the only agent that can change the seat map

Try it:   python -m practicals.p02_cinema
Measure:  python -m practicals.p02_cinema measure
"""
import json
import random
import sys
from pathlib import Path

import mesa

ROWS, COLS = 8, 14          # 112 seats
STEPS = 31                  # length of one evening
FREE = 0                    # 0 means that nobody owns the seat

METHODS = {
    "random": "Random seats",
    "best": "Best free seats",
    "together": "Groups together",
}
PRICES = {"Front": 700, "Standard": 900, "Prime": 1400}     # example prices in LKR


def seat_type(row):
    """Rows 0-1 are at the front, rows 6-7 are the best rows at the back."""
    if row <= 1:
        return "Front"
    return "Prime" if row >= 6 else "Standard"


def seat_quality(row, col):
    """A number from 0 (bad) to 1 (best). The best seats are central, two thirds back."""
    distance_row = abs(row - (ROWS - 1) * 0.66) / (ROWS - 1)
    distance_col = abs(col - (COLS - 1) / 2) / (COLS - 1)
    return 1 - 0.9 * distance_row - 0.9 * distance_col


class BoxOffice(mesa.Agent):
    """Owns the seat map. No other agent may change it."""

    def __init__(self, unique_id, model):
        super().__init__(unique_id, model)
        self.owner = {(r, c): FREE for r in range(ROWS) for c in range(COLS)}

    def free_seats(self):
        return [seat for seat, owner in self.owner.items() if owner == FREE]

    def reserve(self, group_id, seats):
        """Check ALL the seats first. Only then write the owner of each seat."""
        if any(self.owner[seat] != FREE for seat in seats):
            return False
        for seat in seats:
            self.owner[seat] = group_id
        return True

    def best_block(self, size):
        """The best free seats that are side by side in one row, or an empty list."""
        best, best_score = [], -1
        for row in range(ROWS):
            for first in range(COLS - size + 1):
                block = [(row, first + i) for i in range(size)]
                if all(self.owner[seat] == FREE for seat in block):
                    score = sum(seat_quality(*seat) for seat in block) / size
                    if score > best_score:
                        best, best_score = block, score
        return best


class CustomerGroup(mesa.Agent):
    """A group of 1 to 6 people who come together."""

    def __init__(self, unique_id, model, size, arrival):
        super().__init__(unique_id, model)
        self.size = size
        self.arrival = arrival
        self.seats = []
        self.clashes = 0            # how often the group asked for a taken seat
        self.served = False

    def step(self):
        if self.served or self.model.time < self.arrival:
            return
        self.served = True
        office = self.model.office
        if len(office.free_seats()) < self.size:
            return                  # turned away: not enough seats
        if self.model.method == "random":
            self.take_random_seats(office)
        else:
            seats = office.best_block(self.size) if self.model.method == "together" else []
            if not seats:           # "best", or no block is left for the group
                seats = sorted(office.free_seats(), key=lambda s: -seat_quality(*s))[:self.size]
            if office.reserve(self.unique_id, seats):
                self.seats = seats

    def take_random_seats(self, office):
        while len(self.seats) < self.size:
            seat = (self.random.randrange(ROWS), self.random.randrange(COLS))
            if office.reserve(self.unique_id, [seat]):
                self.seats.append(seat)
            else:
                self.clashes += 1

    def is_split(self):
        """True if the people do not sit side by side in one row."""
        rows = {r for r, c in self.seats}
        cols = [c for r, c in self.seats]
        return len(rows) > 1 or max(cols) - min(cols) != len(cols) - 1


class Cinema(mesa.Model):
    """One evening in the cinema."""

    def __init__(self, method="together", groups=40, rush=True, seed=1):
        super().__init__()
        self.random = random.Random(seed)       # used for the random seats
        plan = random.Random(seed)              # used for the customers, the same for every method
        self.method, self.time = method, 0
        self.office = BoxOffice(0, self)
        self.schedule = mesa.time.BaseScheduler(self)
        for number in range(1, groups + 1):
            size = plan.choices([1, 2, 3, 4, 5, 6], weights=[12, 38, 16, 20, 8, 6])[0]
            arrival = int(plan.triangular(0, 30, 22)) if rush else plan.randrange(30)
            self.schedule.add(CustomerGroup(number, self, size, arrival))
        self.history = []                       # a copy of the seat map after each step

    def step(self):
        self.schedule.step()
        self.history.append(dict(self.office.owner))
        self.time += 1

    def run(self):
        for _ in range(STEPS):
            self.step()
        return self

    def report(self):
        groups = self.schedule.agents
        seated = [g for g in groups if g.seats]
        bigger = [g for g in seated if g.size > 1]
        sold = [seat for g in seated for seat in g.seats]
        return {
            "Seats filled (%)": 100 * len(sold) / (ROWS * COLS),
            "Groups split (%)": 100 * sum(g.is_split() for g in bigger) / max(1, len(bigger)),
            "Clashes with a taken seat": sum(g.clashes for g in groups),
            "Groups turned away": len(groups) - len(seated),
            "Money (LKR)": sum(PRICES[seat_type(r)] for r, c in sold),
            "Double bookings": len(sold) - len(set(sold)),
        }


def compare(evenings=100):
    """Every method gets the same customers. Returns the average of all evenings."""
    rows = []
    for method, name in METHODS.items():
        reports = [Cinema(method, seed=seed).run().report() for seed in range(evenings)]
        average = {key: round(sum(r[key] for r in reports) / evenings, 1) for key in reports[0]}
        rows.append({"Method": name, **average})
    return rows


def lab_rule(runs=5000, customers=15, size=10):
    """Repeat one step of the lab: a booking works if nobody STANDS on the seat,
    but nobody writes down that the seat is sold."""
    rng, bad_runs = random.Random(0), 0
    for _ in range(runs):
        seat = lambda: (rng.randrange(size), rng.randrange(size))
        standing = {seat() for _ in range(customers)}
        sold = [s for s in (seat() for _ in range(customers)) if s not in standing]
        if len(sold) != len(set(sold)):
            bad_runs += 1
    return {"runs": runs, "runs with a seat sold twice (%)": round(100 * bad_runs / runs, 1)}


def measure():
    result = {"evenings": 100, "groups": 40, "compare": compare(100), "lab_rule": lab_rule()}
    file = Path("results") / "p02.json"
    file.write_text(json.dumps(result, indent=2), encoding="utf-8")
    for row in result["compare"]:
        print(row)
    print("Lab rule:", result["lab_rule"])
    print("Saved to", file)


def demo():
    """Print one evening as text. A number is a group, a dot is a free seat."""
    for method, name in METHODS.items():
        cinema = Cinema(method, groups=20, seed=1).run()
        print(f"\n{name}")
        for row in range(ROWS):
            print(" ".join(f"{cinema.office.owner[row, col] or '.':>2}" for col in range(COLS)))
        print(cinema.report())


if __name__ == "__main__":
    measure() if "measure" in sys.argv else demo()