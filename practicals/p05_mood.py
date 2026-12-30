"""Practical 5: read a customer's hidden mood from the whole history, and help early.

Agents:
  CustomerAgent   has a real mood that changes over time, and produces events
  ServiceAgent    sees only the events, keeps a belief for each customer, and offers help

Try it:   python -m practicals.p05_mood
Measure:  python -m practicals.p05_mood measure
"""
import json
import random
import sys
from pathlib import Path

import mesa
import numpy as np
from hmmlearn import hmm

# ---------- 1. The three tables of a hidden Markov model ----------

CUSTOMER = {                                            # numbers from the lab notebook
    "states": ["Happy", "Neutral", "Unhappy"],          # hidden
    "events": ["Purchase", "Complaint", "Silence"],     # observed
    "start": np.array([0.5, 0.3, 0.2]),
    "transition": np.array([[0.6, 0.3, 0.1],            # mood today -> mood tomorrow
                            [0.2, 0.5, 0.3],
                            [0.1, 0.4, 0.5]]),
    "emission": np.array([[0.7, 0.1, 0.2],              # mood -> event
                          [0.3, 0.2, 0.5],
                          [0.1, 0.6, 0.3]]),
    "risk": 2, "action": "Call the customer and offer help",
}
DRIVER = {                                              # the same method for another problem (my own numbers)
    "states": ["Safe", "Distracted", "Aggressive"],
    "events": ["Steady speed", "Lane drift", "Speeding", "Hard braking"],
    "start": np.array([0.7, 0.2, 0.1]),
    "transition": np.array([[0.85, 0.10, 0.05],
                            [0.25, 0.65, 0.10],
                            [0.10, 0.10, 0.80]]),
    "emission": np.array([[0.80, 0.08, 0.06, 0.06],
                          [0.30, 0.50, 0.05, 0.15],
                          [0.10, 0.10, 0.50, 0.30]]),
    "risk": 2, "action": "Warn the driver",
}
EXAMPLES = {"Customer mood": CUSTOMER, "Driver behaviour": DRIVER}


# ---------- 2. Three ways to guess the hidden state ----------

def update_belief(hmm_tables, belief, event):
    """One step of the forward algorithm. belief is None for the first event."""
    if belief is None:
        prior = hmm_tables["start"]
    else:
        prior = belief @ hmm_tables["transition"]       # 1. predict: the mood may have changed
    new = prior * hmm_tables["emission"][:, event]      # 2. correct: how well does each mood fit the event?
    return new / new.sum()                              # 3. make the numbers add up to 1


def beliefs(hmm_tables, events):
    """The belief after each event."""
    history, belief = [], None
    for event in events:
        belief = update_belief(hmm_tables, belief, event)
        history.append(belief)
    return np.array(history)


def guess_one_event(hmm_tables, events):
    """The lab method: every event is decoded alone, so the history is lost."""
    return [int(update_belief(hmm_tables, None, event).argmax()) for event in events]


def guess_live(hmm_tables, events):
    """Use everything that happened until now."""
    return beliefs(hmm_tables, events).argmax(axis=1).tolist()


def guess_viterbi(hmm_tables, events):
    """Look back at the end, and find the most likely path of moods (hmmlearn)."""
    model = hmm.CategoricalHMM(n_components=len(hmm_tables["states"]), n_features=len(hmm_tables["events"]))
    model.startprob_, model.transmat_ = hmm_tables["start"], hmm_tables["transition"]
    model.emissionprob_ = hmm_tables["emission"]
    return model.decode(np.array(events).reshape(-1, 1), algorithm="viterbi")[1].tolist()


METHODS = {"One event (lab)": guess_one_event, "Live belief": guess_live, "Viterbi (looks back)": guess_viterbi}


# ---------- 3. The agents ----------

class CustomerAgent(mesa.Agent):
    def __init__(self, unique_id, model):
        super().__init__(unique_id, model)
        self.mood, self.moods = None, []

    def step(self):
        t = self.model.tables
        chances = t["start"] if self.mood is None else t["transition"][self.mood]
        self.mood = self.random.choices(range(len(chances)), chances)[0]            # the mood can change
        self.moods.append(self.mood)
        event = self.random.choices(range(len(t["events"])), t["emission"][self.mood])[0]
        self.model.events.append((self.unique_id, event))                           # only the event is visible


class ServiceAgent(mesa.Agent):
    def __init__(self, unique_id, model, limit, active):
        super().__init__(unique_id, model)
        self.limit, self.active = limit, active
        self.belief, self.wait_until = {}, {}

    def step(self):
        model, t = self.model, self.model.tables
        for customer, event in model.events:
            belief = update_belief(t, self.belief.get(customer), event)
            self.belief[customer] = belief
            risk = belief[t["risk"]]
            if self.active and risk >= self.limit and model.time >= self.wait_until.get(customer, 0):
                self.help(customer, risk)
        model.events.clear()

    def help(self, customer, risk):
        model, person = self.model, self.model.customers[customer]
        self.wait_until[customer] = model.time + 3                  # do not call the same person every step
        needed = person.mood == model.tables["risk"]
        worked = self.random.random() < model.success
        if worked:
            person.mood = 0
            self.belief[customer] = np.eye(len(model.tables["states"]))[0]
        model.actions.append({"Step": model.time, "Person": customer, "Risk (%)": round(100 * risk),
                              "Really needed": needed, "Worked": worked})


class ServiceDesk(mesa.Model):
    def __init__(self, tables=CUSTOMER, people=20, limit=0.6, active=True, success=0.6, seed=1):
        super().__init__()
        self.random = random.Random(seed)
        self.tables, self.success, self.time = tables, success, 0
        self.events, self.actions = [], []
        self.schedule = mesa.time.BaseScheduler(self)               # customers first, then the service agent
        self.customers = [CustomerAgent(i, self) for i in range(people)]
        for agent in [*self.customers, ServiceAgent("service", self, limit, active)]:
            self.schedule.add(agent)

    def run(self, steps=30):
        for _ in range(steps):
            self.schedule.step()
            self.time += 1
        return self

    def risk_time(self):
        """How much of the time people were in the bad state (%)."""
        moods = [mood for customer in self.customers for mood in customer.moods]
        return 100 * moods.count(self.tables["risk"]) / len(moods)


# ---------- 4. Measure ----------

def simulate(tables, steps, rng):
    """Create one customer. Return the real moods and the events."""
    moods, events = [], []
    for step in range(steps):
        chances = tables["start"] if step == 0 else tables["transition"][moods[-1]]
        moods.append(int(rng.choice(len(chances), p=chances)))
        events.append(int(rng.choice(len(tables["events"]), p=tables["emission"][moods[-1]])))
    return moods, events


def accuracy(tables, customers=300, steps=30, seed=0):
    """How often does each method guess the real mood (%)?"""
    rng = np.random.default_rng(seed)
    right = {name: 0 for name in METHODS}
    for _ in range(customers):
        moods, events = simulate(tables, steps, rng)
        for name, method in METHODS.items():
            right[name] += sum(g == m for g, m in zip(method(tables, events), moods))
    return {name: round(100 * count / (customers * steps), 1) for name, count in right.items()}


def moods_that_last(tables, stay):
    """The same model, but every mood stays the same with the chance `stay`."""
    n = len(tables["states"])
    return {**tables, "transition": np.full((n, n), (1 - stay) / (n - 1)) + np.eye(n) * (stay - (1 - stay) / (n - 1))}


def measure():
    result = {}
    for name, tables in EXAMPLES.items():
        runs = 40
        without = [ServiceDesk(tables, active=False, seed=s).run().risk_time() for s in range(runs)]
        desks = [ServiceDesk(tables, active=True, seed=s).run() for s in range(runs)]
        actions = [a for desk in desks for a in desk.actions]
        result[name] = {
            "customers": 300, "events": 30,
            "accuracy": [{"Method": m, "Correct (%)": v} for m, v in accuracy(tables).items()],
            "stay": [{"Stay (%)": round(100 * stay), **accuracy(moods_that_last(tables, stay), customers=150)}
                     for stay in [0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95]],
            "without_agent": round(float(np.mean(without)), 1),
            "with_agent": round(float(np.mean([d.risk_time() for d in desks])), 1),
            "actions_per_run": round(len(actions) / runs, 1),
            "needed": round(100 * float(np.mean([a["Really needed"] for a in actions])), 1),
        }
        print("\n" + name)
        for row in result[name]["accuracy"]:
            print(f"  {row['Method']:22} {row['Correct (%)']} % correct")
        for row in result[name]["stay"]:
            print("  ", row)
        print("  time in the bad state (%): without the agent", result[name]["without_agent"],
              "| with the agent", result[name]["with_agent"], "| actions needed (%)", result[name]["needed"])
    Path("results/p05.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print("\nSaved to results/p05.json")


def demo():
    names = ["Purchase", "Complaint", "Complaint", "Silence", "Complaint"]
    print("Belief after each event:")
    for name, belief in zip(names, beliefs(CUSTOMER, [CUSTOMER["events"].index(n) for n in names])):
        print(f"  {name:10}", {mood: round(float(b), 2) for mood, b in zip(CUSTOMER["states"], belief)})
    desk = ServiceDesk().run()
    print(f"\n20 customers, 30 steps: {len(desk.actions)} offers of help")
    print(f"Time unhappy: {desk.risk_time():.0f} %, without the agent: {ServiceDesk(active=False).run().risk_time():.0f} %")


if __name__ == "__main__":
    measure() if "measure" in sys.argv else demo()