"""Practical 4: a kitchen that sends a dish only if the reasoner PROVES that it is safe.

Agents:
  Customer      orders a dish and states the needs
  Dispatcher    asks the ontology if the dish is proved safe
  3 kitchens    vegetarian kitchen, nut station, main kitchen
  Courier       delivers the dish

Try it:   python -m practicals.p04_kitchen
Measure:  python -m practicals.p04_kitchen measure
"""
import json
import sys
from pathlib import Path

import jdk4py
import mesa
import owlready2
from owlready2 import (
    AllDifferent,
    AllDisjoint,
    Imp,
    Not,
    ObjectProperty,
    OneOf,
    Thing,
    World,
    sync_reasoner_pellet,
)

owlready2.JAVA_EXE = str(jdk4py.JAVA)       # Pellet needs Java. jdk4py brings it, also to the website.

# Every ingredient with its food groups.
INGREDIENTS = {
    "TomatoSauce": ["Plant"], "Basil": ["Plant"], "Mushroom": ["Plant"], "Rice": ["Plant"],
    "Jackfruit": ["Plant"], "CoconutMilk": ["Plant"], "WheatDough": ["Plant", "Gluten"],
    "Peanut": ["Plant", "Nut"], "Cashew": ["Plant", "Nut"], "Mozzarella": ["Dairy"], "Egg": ["EggFood"],
    "HalalChicken": ["Meat", "HalalMeat"], "Pepperoni": ["Meat", "Pork"], "Prawn": ["Seafood"],
}
DISHES = {
    "Margherita pizza": ["WheatDough", "TomatoSauce", "Mozzarella", "Basil"],
    "Pepperoni pizza": ["WheatDough", "TomatoSauce", "Mozzarella", "Pepperoni"],
    "Chicken pizza": ["WheatDough", "TomatoSauce", "Mozzarella", "HalalChicken"],
    "Mushroom pizza without cheese": ["WheatDough", "TomatoSauce", "Mushroom", "Basil"],
    "Jackfruit curry and rice": ["Rice", "Jackfruit", "CoconutMilk"],
    "Prawn fried rice": ["Rice", "Prawn", "Egg"],
    "Chicken satay": ["HalalChicken", "Peanut"],
    "Cashew curry and rice": ["Rice", "Cashew", "CoconutMilk"],
}
# What the customer needs, and the class that the dish must be proved to have.
NEEDS = {
    "Vegetarian": "VegetarianDish", "Vegan": "VeganDish", "Halal": "HalalDish", "No nuts": "NutFreeDish",
    "No gluten": "GlutenFreeDish", "No dairy": "DairyFreeDish", "No egg": "EggFreeDish",
}
KITCHENS = {"VegKitchen": "Vegetarian kitchen", "NutStation": "Nut station", "MainKitchen": "Main kitchen"}


# ---------- 1. The ontology and the reasoner ----------

def reason(dishes, closed=True):
    """Build the ontology, run Pellet, and return for each dish its classes and its kitchen.

    closed=False works like the lab: nobody says that the ingredient list is complete.
    """
    world = World()                                     # a new, empty world for every run
    onto = world.get_ontology("http://example.org/kitchen.owl")
    with onto:
        class Dish(Thing): pass
        class Kitchen(Thing): pass
        class Ingredient(Thing): pass
        class Plant(Ingredient): pass
        class Dairy(Ingredient): pass
        class EggFood(Ingredient): pass
        class Meat(Ingredient): pass
        class Seafood(Ingredient): pass
        class Pork(Meat): pass
        class HalalMeat(Meat): pass
        class Nut(Ingredient): pass
        class Gluten(Ingredient): pass
        class hasIngredient(ObjectProperty): domain, range = [Dish], [Ingredient]
        class cookedIn(ObjectProperty): domain, range = [Dish], [Kitchen]

        # Definitions. The reasoner puts a dish into a class only if it can prove the definition.
        class VegetarianDish(Dish):
            equivalent_to = [Dish & Not(hasIngredient.some(Meat | Seafood))]  # noqa: RUF012
        class VeganDish(Dish):
            equivalent_to = [Dish & hasIngredient.only(Plant)]  # noqa: RUF012
        class HalalDish(Dish):                          # every meat must be halal
            equivalent_to = [Dish & Not(hasIngredient.some(Meat & Not(HalalMeat)))]  # noqa: RUF012
        class NutFreeDish(Dish):
            equivalent_to = [Dish & Not(hasIngredient.some(Nut))]  # noqa: RUF012
        class GlutenFreeDish(Dish):
            equivalent_to = [Dish & Not(hasIngredient.some(Gluten))]  # noqa: RUF012
        class DairyFreeDish(Dish):
            equivalent_to = [Dish & Not(hasIngredient.some(Dairy))]  # noqa: RUF012
        class EggFreeDish(Dish):
            equivalent_to = [Dish & Not(hasIngredient.some(EggFood))]  # noqa: RUF012
        class NutDish(Dish):
            equivalent_to = [Dish & hasIngredient.some(Nut)]  # noqa: RUF012
        class MeatOrSeafoodDish(Dish):
            equivalent_to = [Dish & hasIngredient.some(Meat | Seafood)]  # noqa: RUF012

        # KEY IDEA 1: food groups are separate. Something that is a plant can never be meat.
        AllDisjoint([Plant, Dairy, EggFood, Meat, Seafood])
        AllDisjoint([Pork, HalalMeat])

        items = {}
        for name, groups in INGREDIENTS.items():
            items[name] = onto[groups[0]](name)
            items[name].is_a.extend(onto[group] for group in groups[1:])
            for special in [Nut, Gluten]:               # also say what it is NOT
                if special.name not in groups:
                    items[name].is_a.append(Not(special))
        AllDifferent(list(items.values()))
        for kitchen in KITCHENS:
            Kitchen(kitchen)

        things = {}
        for number, (dish, parts) in enumerate(dishes.items()):
            things[dish] = Dish(f"dish{number}", hasIngredient=[items[p] for p in parts])
            if closed:
                # KEY IDEA 2: the recipe is complete. The dish has ONLY these ingredients.
                things[dish].is_a.append(hasIngredient.only(OneOf([items[p] for p in parts])))

        # SWRL rules choose the kitchen.
        for rule in ["NutDish(?d) -> cookedIn(?d, NutStation)",
                     "VegetarianDish(?d) ^ NutFreeDish(?d) -> cookedIn(?d, VegKitchen)",
                     "MeatOrSeafoodDish(?d) ^ NutFreeDish(?d) -> cookedIn(?d, MainKitchen)"]:
            Imp().set_as_rule(rule)

    sync_reasoner_pellet(world, infer_property_values=True, debug=0)

    answer = {}
    for dish, thing in things.items():
        classes = {c.name for c in thing.INDIRECT_is_a if hasattr(c, "name")} - {"Thing", "Dish"}
        kitchen = thing.cookedIn[0].name if thing.cookedIn else None
        answer[dish] = {"ingredients": dishes[dish], "classes": sorted(classes), "kitchen": kitchen}
    return answer


def is_proved(info, need):
    return NEEDS[need] in info["classes"]


def explain(info, need):
    """A reason in plain words. The decision itself comes from the reasoner."""
    if is_proved(info, need):
        return f"{need}: proved."
    bad = {"Vegetarian": {"Meat", "Seafood"}, "Vegan": {"Meat", "Seafood", "Dairy", "EggFood"},
           "Halal": {"Pork"}, "No nuts": {"Nut"}, "No gluten": {"Gluten"}, "No dairy": {"Dairy"},
           "No egg": {"EggFood"}}[need]
    found = [i for i in info["ingredients"] if bad & set(INGREDIENTS[i])]
    return f"{need}: not safe, because of {', '.join(found)}." if found else f"{need}: cannot be proved."


# ---------- 2. The agents ----------

class Customer(mesa.Agent):
    def __init__(self, unique_id, model, name, dish, needs):
        super().__init__(unique_id, model)
        self.name, self.dish, self.needs = name, dish, needs
        self.decision, self.reasons = None, []

    def step(self):
        self.model.say(self.name, "Dispatcher", f"{self.dish}. Needs: {', '.join(self.needs) or 'none'}")
        self.model.orders.append(self)


class Dispatcher(mesa.Agent):
    def step(self):
        while self.model.orders:
            order = self.model.orders.pop(0)
            info = self.model.knowledge[order.dish]
            order.reasons = [explain(info, need) for need in order.needs]
            if not all(is_proved(info, need) for need in order.needs):
                order.decision = "Refuse"
                self.model.say("Dispatcher", order.name, "Refused. " + " ".join(order.reasons))
            elif info["kitchen"] is None:
                order.decision = "On hold"
                self.model.say("Dispatcher", order.name, "On hold. No kitchen is proved to be right.")
            else:
                order.decision = KITCHENS[info["kitchen"]]
                self.model.say("Dispatcher", order.decision, f"Please cook: {order.dish}")
                self.model.to_cook[info["kitchen"]].append(order)


class KitchenAgent(mesa.Agent):
    def step(self):
        while self.model.to_cook[self.unique_id]:
            order = self.model.to_cook[self.unique_id].pop(0)
            self.model.say(KITCHENS[self.unique_id], "Courier", f"Ready: {order.dish}")
            self.model.ready.append(order)


class Courier(mesa.Agent):
    def step(self):
        while self.model.ready:
            order = self.model.ready.pop(0)
            self.model.say("Courier", order.name, f"Delivered: {order.dish}")


class KitchenModel(mesa.Model):
    """orders: a list of (customer name, dish, needs). knowledge: the answer of reason()."""

    def __init__(self, orders, knowledge):
        super().__init__()
        self.knowledge, self.log = knowledge, []
        self.orders, self.ready, self.to_cook = [], [], {k: [] for k in KITCHENS}
        self.customers = [Customer(i, self, *order) for i, order in enumerate(orders)]
        self.schedule = mesa.time.BaseScheduler(self)       # everybody acts in this order
        for agent in [*self.customers, Dispatcher("dispatcher", self),
                      *[KitchenAgent(k, self) for k in KITCHENS], Courier("courier", self)]:
            self.schedule.add(agent)

    def say(self, sender, receiver, text):
        self.log.append({"From": sender, "To": receiver, "Message": text})

    def run(self):
        self.schedule.step()
        return self


# ---------- 3. The test with 12 orders ----------

TEST_ORDERS = [
    ("Nimal", "Margherita pizza", ["Vegetarian"]),                          # 1
    ("Sara", "Margherita pizza", ["Vegan"]),                                # 2
    ("Fathima", "Chicken pizza", ["Halal"]),                                # 3
    ("Fathima", "Pepperoni pizza", ["Halal"]),                              # 4
    ("Kumar", "Jackfruit curry and rice", ["Vegan", "No gluten"]),          # 5
    ("Ishan", "Chicken satay", ["No nuts"]),                                # 6
    ("Ishan", "Prawn fried rice", ["No nuts", "No gluten"]),                # 7
    ("Dilani", "Cashew curry and rice", ["Vegan"]),                         # 8
    ("Dilani", "Mushroom pizza without cheese", ["Vegan", "No nuts"]),      # 9
    ("Ruwan", "Mushroom pizza without cheese", ["No gluten"]),              # 10
    ("Ruwan", "Pepperoni pizza", []),                                       # 11
    ("Sara", "Prawn fried rice", ["Vegetarian"]),                           # 12
]
# The expected answers, from the recipes and the rules in the guide.
# V = Vegetarian kitchen, N = Nut station, M = Main kitchen, R = Refuse
MY_ANSWERS = "VRMRVRMNVRMR"

LETTERS = {"V": "Vegetarian kitchen", "N": "Nut station", "M": "Main kitchen", "R": "Refuse"}


def decisions(knowledge):
    return [customer.decision for customer in KitchenModel(TEST_ORDERS, knowledge).run().customers]


def measure():
    if len(MY_ANSWERS) != 12 or set(MY_ANSWERS) - set(LETTERS):
        sys.exit("First write your 12 letters in MY_ANSWERS, for example VRMR...")
    lab_style, improved = decisions(reason(DISHES, closed=False)), decisions(reason(DISHES))
    rows = []
    for i, (name, dish, needs) in enumerate(TEST_ORDERS):
        rows.append({"Order": i + 1, "Dish": dish, "Needs": ", ".join(needs) or "none",
                     "My answer": LETTERS[MY_ANSWERS[i]], "Open recipes (lab style)": lab_style[i],
                     "Complete recipes": improved[i]})
        print(*rows[-1].values(), sep=" | ")
    result = {"orders": 12, "rows": rows,
              "correct_open": sum(r["My answer"] == r["Open recipes (lab style)"] for r in rows),
              "correct_complete": sum(r["My answer"] == r["Complete recipes"] for r in rows)}
    Path("results/p04.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print("\nCorrect with open recipes (lab style):", result["correct_open"], "of 12")
    print("Correct with complete recipes:        ", result["correct_complete"], "of 12")


def demo():
    for closed in [False, True]:
        info = reason(DISHES, closed)["Margherita pizza"]
        print(f"\nMargherita, complete recipe = {closed}")
        print("  classes:", info["classes"], "| kitchen:", info["kitchen"])
    model = KitchenModel([("Nimal", "Margherita pizza", ["Vegetarian"]),
                          ("Ishan", "Chicken satay", ["No nuts"])], reason(DISHES)).run()
    print()
    for m in model.log:
        print(f"{m['From']:>18} -> {m['To']:18} {m['Message']}")


if __name__ == "__main__":
    measure() if "measure" in sys.argv else demo()