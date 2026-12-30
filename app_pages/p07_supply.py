"""Page for practical 7: supply chain that learns."""
import streamlit as st

from app_pages.common import (
    bar_chart,
    diagram,
    lab_tab,
    line_chart,
    load_results,
    start_page,
    table,
)
from practicals.p07_supply import (
    PRODUCTS,
    LabRule,
    OrderUpTo,
    QLearner,
    ReorderPoint,
    SupplyChain,
    train,
)

try_it, lab, results, works = start_page(
    7, "Supply chain that learns",
    "A shop must decide how much to order today, when the goods arrive days later.", "p07_supply")


@st.cache_resource(show_spinner="The agent is learning from 40,000 simulated days")
def trained_agent(product, delivery_days):
    return train(PRODUCTS[product], delivery_days)[0]


with try_it:
    a, b, c, d = st.columns([2, 2, 3, 2])
    product = a.selectbox("Product", list(PRODUCTS))
    delivery_days = b.slider("Days for a delivery", 1, 4, 2)
    name = c.selectbox("Who decides the order", [QLearner.name, LabRule.name, OrderUpTo.name, ReorderPoint.name])
    seed = d.number_input("Random number", 1, 999, 1)
    if name == QLearner.name:
        rule = trained_agent(product, delivery_days)
    elif name == LabRule.name:
        rule = LabRule()
    elif name == OrderUpTo.name:
        rule = OrderUpTo(st.slider("Target", 2, 40, 10))
    else:
        low, high = st.slider("Order when the position falls to the low number, up to the high number", 0, 40, (6, 12))
        rule = ReorderPoint(low, high)

    chain = SupplyChain(rule, PRODUCTS[product], delivery_days, seed).run(100)
    report = chain.report()
    a, b, c, d = st.columns(4)
    a.metric("Profit per day", f"{report['Profit per day']:.1f}", border=True)
    b.metric("Served at once", f"{report['Served at once (%)']:.0f}%", border=True)
    c.metric("Order swing, shop", f"{report['Order swing, shop']:.1f}", border=True,
             help="1 means that orders jump as much as the demand of the customers. A bigger number means bigger jumps.")
    d.metric("Order swing, distributor", f"{report['Order swing, distributor']:.1f}", border=True)
    line_chart(chain.history, "Day", ["Shop stock", "Waiting customers"], "Stock and waiting customers", "Day", "Items")
    line_chart(chain.history, "Day", ["Demand", "Shop order", "Distributor order"],
               "Orders jump more at each step of the chain", "Day", "Items")
    with st.expander("Messages between the agents"):
        table([{"Day": m.day, "From": m.sender, "To": m.receiver, "Type": m.kind, "Items": m.quantity,
                "Arrives on day": m.arrives} for m in chain.log])

with lab:
    lab_tab("p07", "A retailer uses Q-learning to decide how much to order from a distributor.", [
        ("The reward is calculated before the delivery arrives. An order can never change its own reward, so the "
        "agent cannot learn from it. With the same demand, order 0 and order 6 gave the same profit of 19."),
        "Goods get stuck. At the end the retailer had 3 items and the distributor had 15.",
        "In 161 of 200 days there was no profit, and the average profit fell from about 12 to about 2.",
    ])

with results:
    data = load_results("p07")
    if data:
        pick = st.segmented_control("Product measured", list(PRODUCTS), default="Rice packs", required=True)
        rows = data["products"][pick]["rows"]
        st.write(f"Every rule had the same {data['runs']} test runs of {data['days']} days. "
                 f"A delivery takes {data['delivery_days']} days. Training and tuning used other days.")
        left, right = st.columns(2)
        with left:
            bar_chart(rows, "Rule", "Profit per day", "Profit per day")
        with right:
            bar_chart(rows, "Rule", "Served at once (%)", "Customers served at once (%)")
        learning = data["products"][pick]["learning"]
        step = data["training_days"] // len(learning)
        line_chart([{"Day": step * (i + 1), "Profit per day": p} for i, p in enumerate(learning)],
                   "Day", ["Profit per day"], "The agent while it learns", "Simulated days", "Profit per day")
        table(rows)

with works:
    diagram("""flowchart LR
    C([Customers]) -->|demand| R[Shop]
    R -->|order| D[Distributor]
    D -->|order| F[Factory]
    F -->|goods, days later| D
    D -->|goods, days later| R""", "Orders go from the shop to the factory, and goods come back days later")
    st.markdown("""
- **State:** the position of the shop. This is the stock, plus goods on the way, minus items that customers wait for.
- **Action:** order 0, 2, 4, 6 or 8 items.
- **Reward:** sales minus the cost of storage, waiting customers and ordering.
- **The key idea:** yesterday's order is judged today, after goods and customers have moved. In the lab it was judged
  too early.
- **Bullwhip effect:** the distributor guesses the future from the last five days, so its orders jump more than the
  real demand.

**Limits:** prices and costs are examples, and the factory can make any amount.
""")