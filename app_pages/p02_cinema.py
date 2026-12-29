"""Page for practical 2: cinema seat planner."""
import streamlit as st

from app_pages.common import bar_chart, diagram, lab_tab, load_results, start_page, table
from practicals.p02_cinema import COLS, METHODS, PRICES, ROWS, Cinema

try_it, lab, results, works = start_page(
    2, "Cinema seat planner",
    "A cinema wants full halls, no double bookings, and friends who sit together.", "p02_cinema")

COLORS = ["#4e9ae8", "#f58b4c", "#3cc0a0", "#f2b632", "#ee8fb4", "#6fbf5e", "#a48be8"]


def seat_name(seat):
    return f"{'ABCDEFGH'[seat[0]]}{seat[1] + 1}"        # (0, 0) becomes A1


def seat_map(owner):
    """Draw one coloured square for each seat."""
    points = []
    for (row, col), group in owner.items():
        points.append({
            "value": [col, row],
            "name": f"{seat_name((row, col))}: " + (f"group {group}" if group else "free"),
            "itemStyle": {"color": COLORS[group % 7] if group else "#e3e7ed", "borderRadius": 5},
            "label": {"show": group > 0, "formatter": str(group), "color": "#1b2430"},
        })
    taken = sum(group > 0 for group in owner.values())
    st.echarts_chart({
        "title": {"text": "SCREEN", "left": "center", "textStyle": {"fontSize": 12}},
        "tooltip": {"formatter": "{b}"},
        "grid": {"left": 30, "right": 10, "top": 30, "bottom": 10},
        "xAxis": {"type": "category", "data": list(range(1, COLS + 1)), "show": False},
        "yAxis": {"type": "category", "data": list("ABCDEFGH"), "inverse": True,
                  "axisLine": {"show": False}, "axisTick": {"show": False}},
        "series": [{"type": "scatter", "symbol": "roundRect", "symbolSize": [42, 28], "data": points}],
    }, alt=f"Seat map with {taken} of {ROWS * COLS} seats taken", height=340)


with try_it:
    a, b, c, d = st.columns([2, 2, 1, 1], vertical_alignment="bottom")
    method = a.selectbox("How seats are chosen", list(METHODS), index=2, format_func=METHODS.get)
    groups = b.slider("Groups that arrive", 5, 60, 34)
    rush = c.toggle("Rush", True, help="On: most groups arrive close together.")
    seed = d.number_input("Evening number", 0, 999, 1,
                          help="The same number gives the same customers for every method.")

    cinema = Cinema(method, groups, rush, seed).run()
    report = cinema.report()
    for box, (label, value) in zip(st.columns(5), [
            ("Seats filled", f"{report['Seats filled (%)']:.0f}%"),
            ("Groups split", f"{report['Groups split (%)']:.0f}%"),
            ("Clashes", report["Clashes with a taken seat"]),
            ("Double bookings", report["Double bookings"]),
            ("Money (LKR)", f"{report['Money (LKR)']:,}")]):
        box.metric(label, value, border=True)

    step = st.slider("Time in the evening", 1, len(cinema.history), len(cinema.history),
                     help="Move it back to watch the hall fill.")
    seat_map(cinema.history[step - 1])
    st.caption("The number on a seat is the group that owns it. Prices: "
               + ", ".join(f"{name} LKR {price:,}" for name, price in PRICES.items()) + ".")
    with st.expander("Result of every group"):
        table([{"Group": g.unique_id, "People": g.size, "Arrives at": g.arrival,
                "Seats": ", ".join(seat_name(s) for s in g.seats) or "Turned away",
                "Clashes": g.clashes} for g in cinema.schedule.agents])

data = load_results("p02")

with lab:
    findings = [
        "A booking is only a printed line. No agent writes down that the seat is sold.",
        "Two customers can be told that they booked the same seat.",
        "There are no groups, no prices and no seat quality.",
    ]
    if data:
        rule = data["lab_rule"]
        findings[1] += (f" I repeated one step of the lab {rule['runs']:,} times, and a seat was sold twice in "
                        f"{rule['runs with a seat sold twice (%)']}% of them.")
    lab_tab("p02", "Customers choose random seats in a 10 x 10 hall and print whether the booking worked.", findings)

with results:
    if data:
        st.write(f"Every method served the same {data['evenings']} random evenings, "
                 f"with {data['groups']} groups and {ROWS * COLS} seats.")
        left, right = st.columns(2)
        with left:
            bar_chart(data["compare"], "Method", "Groups split (%)", "Groups that were split (%)")
        with right:
            bar_chart(data["compare"], "Method", "Clashes with a taken seat", "Clashes with a taken seat, per evening")
        table(data["compare"])

with works:
    diagram("""flowchart LR
    A[Customer group] -->|1. asks for seats| B[Box office]
    B -->|2. checks all seats| C[(Seat map)]
    B -->|3. writes the owner| C
    B -->|4. seats or refusal| A""", "A group asks the box office, and only the box office changes the seat map")
    st.markdown("""
- **Customer group:** arrives at its own time with 1 to 6 people and asks for seats.
- **Box office:** the only agent that can change the seat map. It checks all the seats, and then it reserves
  all of them in one step. This is why a seat can never have two owners.
- **Groups together:** the box office looks for the best free seats that are side by side. If there is no such
  place, the group gets the best single seats.

**Limits:** nobody cancels a booking, and the prices and group sizes are examples.
""")