"""Page for practical 5: hidden mood early warning."""
import numpy as np
import pandas as pd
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
from practicals.p05_mood import EXAMPLES, ServiceDesk, beliefs

try_it, lab, results, works = start_page(
    5, "Hidden mood early warning",
    "A company sees what customers do, but not how they feel. It wants to help before they leave.", "p05_mood")

with try_it:
    example = st.segmented_control("Example", list(EXAMPLES), default="Customer mood", required=True)
    tables = EXAMPLES[example]
    states, events = tables["states"], tables["events"]
    bad = states[tables["risk"]]

    st.subheader("1. One person")
    st.write("Choose up to six events in order. The agent never sees the real state, only the events.")
    first = [0, 1, 1, 2, 1, None]
    chosen = []
    for i, column in enumerate(st.columns(6)):
        event = column.selectbox(f"Event {i + 1}", events, index=first[i], key=f"{example} {i}", placeholder="None")
        if event:
            chosen.append(event)
    if chosen:
        belief = beliefs(tables, [events.index(e) for e in chosen])
        rows = pd.DataFrame(100 * belief, columns=states)
        rows.insert(0, "Event", [f"{i + 1}. {e}" for i, e in enumerate(chosen)])
        line_chart(rows, "Event", states, "Belief after each event (%)", y_title="%")
        st.write(f"The agent now believes **{states[belief[-1].argmax()]}** with {100 * belief[-1].max():.0f}%.")

    st.subheader("2. A whole group, 30 steps")
    a, b, c = st.columns(3)
    limit = a.slider(f"Act when the belief in \"{bad}\" passes (%)", 30, 95, 60, 5) / 100
    people = b.slider("People", 5, 50, 20)
    seed = c.number_input("Random number", 1, 999, 1)
    desk = ServiceDesk(tables, people, limit, seed=seed).run()
    without = ServiceDesk(tables, people, limit, active=False, seed=seed).run().risk_time()
    needed = [action["Really needed"] for action in desk.actions]
    a, b, c, d = st.columns(4)
    a.metric(f"{bad}, no agent", f"{without:.0f}%", border=True)
    b.metric(f"{bad}, with agent", f"{desk.risk_time():.0f}%", border=True)
    c.metric("Actions", len(needed), border=True)
    d.metric("Really needed", f"{100 * np.mean(needed):.0f}%" if needed else "None", border=True)
    st.caption(f"Action: {tables['action']}. I assume that it works 6 times out of 10.")
    with st.expander("Every action"):
        table(desk.actions)

with lab:
    lab_tab("p05", "A service agent guesses the hidden mood of a customer from a purchase, a complaint or silence.", [
        ("Every event is decoded alone. When I replaced the transition table with nonsense, the guesses were the same, "
        "so the history is never used."),
        "The real mood of a customer never changes in the run.",
        "The guess is printed, but the agent does nothing with it.",
    ])

with results:
    data = load_results("p05")
    if data:
        pick = st.segmented_control("Example measured", list(EXAMPLES), default="Customer mood", required=True)
        data = data[pick]
        st.write(f"I simulated {data['customers']} people with {data['events']} events each, and compared every guess "
                 "with the real state.")
        bar_chart(data["accuracy"], "Method", "Correct (%)", "How often is the guess right? (%)")
        line_chart(data["stay"], "Stay (%)", [row["Method"] for row in data["accuracy"]],
                   "Guesses that are right, when states last longer (%)",
                   "Chance that the state stays the same in the next step (%)", "%")
        a, b, c = st.columns(3)
        a.metric("Bad state, no agent", f"{data['without_agent']}%", border=True)
        b.metric("Bad state, with agent", f"{data['with_agent']}%", border=True)
        c.metric("Actions really needed", f"{data['needed']}%", border=True)
        st.caption("Average of 40 runs with 20 people.")

with works:
    diagram("""flowchart LR
    M([Hidden mood]) -->|creates| E[Event]
    E --> S[Service agent]
    S <-->|updates| B[(Belief for each customer)]
    S -->|risk is high| H[Offer help]
    H -.->|can improve| M""", "The hidden mood creates events, and the service agent keeps a belief and offers help")
    st.markdown("""
- **Hidden and observed:** the mood is hidden. The purchase, the complaint and the silence are observed.
- **Forward algorithm (live belief):** after each event, the agent first predicts how the mood can change
  (transition table). Then it corrects the belief with the new event (emission table).
- **Viterbi:** looks back at the end, and finds the most likely path of moods.
- **Action:** when the belief in the bad state passes the limit, the agent helps. Then it waits three steps.
""")
    t = st.selectbox("Show the tables of", list(EXAMPLES))
    left, right = st.columns(2)
    names = EXAMPLES[t]["states"]
    left.markdown("**Transition table** (from the row to the column)")
    left.dataframe(pd.DataFrame(EXAMPLES[t]["transition"], names, names))
    right.markdown("**Emission table** (which events a state creates)")
    right.dataframe(pd.DataFrame(EXAMPLES[t]["emission"], names, EXAMPLES[t]["events"]))
    st.markdown("**Limits:** the people are simulated, and the numbers in the tables are examples. "
                "A company must learn them from its own data and tell customers how it uses the data.")