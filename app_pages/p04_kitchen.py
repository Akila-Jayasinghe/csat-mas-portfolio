"""Page for practical 4: allergy-safe kitchen."""
import re

import streamlit as st

from app_pages.common import diagram, lab_tab, load_results, start_page, table
from practicals.p04_kitchen import DISHES, INGREDIENTS, NEEDS, KitchenModel, reason

try_it, lab, results, works = start_page(
    4, "Allergy-safe kitchen",
    "A delivery kitchen must never send the wrong dish to someone with an allergy or a diet.", "p04_kitchen")


def nice(name):
    return re.sub(r"(?<!^)([A-Z])", r" \1", name).capitalize()     # HalalChicken becomes Halal chicken


@st.cache_resource(show_spinner="The reasoner is working (about 3 seconds)")
def knowledge(my_ingredients):
    """Run the reasoner once for each new dish, and remember the answer."""
    dishes = dict(DISHES)
    if my_ingredients:
        dishes["My dish"] = list(my_ingredients)
    return reason(dishes)


with try_it:
    left, right = st.columns(2)
    dish = left.selectbox("Dish", [*DISHES, "My dish"], help="Choose My dish to build your own dish.")
    needs = right.multiselect("What the customer needs", list(NEEDS), default=["Vegetarian", "No nuts"])
    mine = ()
    if dish == "My dish":
        mine = tuple(sorted(st.multiselect("Ingredients of my dish", list(INGREDIENTS), format_func=nice,
                                           default=["Rice", "Mushroom", "Cashew"])))
    if dish == "My dish" and not mine:
        st.info("Choose at least one ingredient.")
    else:
        model = KitchenModel([("Customer", dish, needs)], knowledge(mine)).run()
        order, info = model.customers[0], model.knowledge[dish]
        if order.decision == "Refuse":
            st.error("**Refused.** The dish is not proved safe for this customer.")
        else:
            st.success(f"**Safe.** It is cooked in: {order.decision}.")
        left, right = st.columns(2)
        with left:
            st.markdown("**Reasons**")
            st.markdown("\n".join(f"- {r}" for r in order.reasons) or "The customer has no special needs.")
            st.markdown("**Ingredients:** " + ", ".join(nice(i) for i in info["ingredients"]))
            st.markdown("**Classes that the reasoner proved:** " + ", ".join(f"`{c}`" for c in info["classes"]))
        with right:
            st.markdown("**Messages between the agents**")
            table(model.log)

with lab:
    lab_tab("p04", "An ontology and SWRL rules should send vegetarian pizzas to the vegetarian chef.", [
        "The notebook stops with an error, because it mixes two versions of Mesa.",
        "After the fix it runs, but Margherita is marked as not vegetarian, and the order goes to the general chef.",
        "The reasoner is called without the pizza world, so it never reads the facts about the pizzas.",
        ("With the pizza world, Margherita is still not vegetarian. The ontology never says that the topping list "
        "is complete, so there could be meat that nobody listed. This is the open-world assumption."),
    ])

with results:
    data = load_results("p04")
    if data:
        a, b = st.columns(2)
        a.metric("Open recipes (lab style)", f"{data['correct_open']} of {data['orders']} correct", border=True)
        b.metric("Complete recipes (improved)", f"{data['correct_complete']} of {data['orders']} correct", border=True)
        st.write("The expected answers come from the recipes and the needs of each customer.")
        table(data["rows"])

with works:
    diagram("""flowchart LR
    C[Customer] -->|dish and needs| D[Dispatcher]
    D <-->|proved safe?| O[(Ontology and Pellet)]
    D --> V[Vegetarian kitchen] --> K[Courier]
    D --> N[Nut station] --> K
    D --> M[Main kitchen] --> K
    D -.->|refusal with a reason| C""", "The dispatcher asks the ontology, then a kitchen cooks and a courier delivers")
    st.markdown("""
- **Complete recipes (closure):** every dish says "I have only these ingredients". Now the reasoner can prove what
  a dish does **not** contain.
- **Separate food groups (disjoint classes):** something that is a plant can never be meat.
- **Reasoner (Pellet):** puts every dish into classes such as VeganDish or NutFreeDish.
- **SWRL rules:** choose the kitchen. Dishes with nuts have their own station.
- **Agents:** the dispatcher sends an order to a kitchen only if every need is proved.

**Limits:** the answer is only as good as the recipe list. A real kitchen must also stop food from touching
other food. This is an example and not medical advice.
""")