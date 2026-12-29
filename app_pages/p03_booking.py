"""Page for practical 3: cinema organizer."""
import pandas as pd
import streamlit as st

from app_pages.common import diagram, lab_tab, start_page, table
from practicals.p03_booking import EXAMPLE, QUESTIONS, SHOWS, CinemaOrganizer, ask

try_it, lab, results, works = start_page(
    3, "Cinema organizer",
    "A group of friends wants one movie that suits everyone, with seats side by side.", "p03_booking")

# Keep the ontology while the visitor uses the page, so old bookings stay.
if "cinema" not in st.session_state:
    st.session_state.cinema = CinemaOrganizer()
model = st.session_state.cinema

with try_it:
    st.write("Rate each movie from 0 to 5. **0 means \"I will not watch it\"**, and the organizer respects that. "
             "You can change every cell and add a new row. The first person invites the others.")
    start = pd.DataFrame([{"Name": name, "Coming": name != "Ruwan", **scores} for name, scores in EXAMPLE.items()])
    people = st.data_editor(start, hide_index=True, num_rows="dynamic", width="stretch", column_config={
        movie: st.column_config.NumberColumn(f"{movie} ({time})", min_value=0, max_value=5, step=1)
        for movie, time in SHOWS.items()})

    a, b, _ = st.columns([2, 2, 5])
    if a.button("Organize the evening", type="primary"):
        people["Name"] = people["Name"].fillna("").str.strip()
        people = people[people["Name"] != ""].fillna(0)
        names = list(people["Name"])
        if not 1 <= len(names) <= 8 or len(set(names)) < len(names) or {"Organizer", "Cinema"} & set(names):
            st.error("Enter 1 to 8 people with different names. The names Organizer and Cinema are used by agents.")
        else:
            ratings = {p["Name"]: {m: int(p[m]) for m in SHOWS} for p in people.to_dict("records")}
            model.organize(ratings, dict(zip(names, people["Coming"].astype(bool))))
    if b.button("Delete all bookings"):
        st.session_state.cinema = CinemaOrganizer()
        st.rerun()

    if model.result:
        if model.result["ok"]:
            seats = ", ".join(f"{name} {seat}" for name, seat in model.result["seats"].items())
            st.success(f"**{model.result['movie']}** at {SHOWS[model.result['movie']]}. Seats: {seats}.")
        else:
            st.warning(model.result["reason"])
        left, right = st.columns([1, 2])
        with left:
            st.markdown("**Average ratings**")
            table([{"Movie": m, "Average": round(v, 2)}
                   for m, v in sorted(model.result["average"].items(), key=lambda pair: -pair[1])])
        with right:
            st.markdown("**Messages between the agents**")
            table([{"From": m.sender, "To": m.receiver, "Type": m.kind, "Message": m.text} for m in model.log])

with lab:
    lab_tab("p03", "Customer agents ask a booking agent for seats. The booking agent reads the seats from booking.owl.", [
        "The notebook stops with an error until the file booking.owl is added.",
        "The agents sent 100 requests. 10 were confirmed and 90 were refused, because there are only 10 seats.",
        "The ontology knows only that a seat is a seat, and if it is free. It cannot say who booked it, for which "
        "movie, or when.",
        "The bookings are lost when the program ends, because the file is never changed.",
    ])

with results:
    st.write("The ontology is the database of this cinema. These SPARQL questions use the bookings from the first tab.")
    question = st.selectbox("Question", list(QUESTIONS))
    rows = ask(model.graph, QUESTIONS[question])
    left, right = st.columns(2)
    left.code("PREFIX bk: <http://example.org/booking.owl#>" + QUESTIONS[question], language="sparql")
    with right:
        if rows:
            table([{k: round(float(v), 2) if k == "average" else v for k, v in row.items()} for row in rows])
        else:
            st.info("No answer yet. Organize an evening in the first tab.")
    st.write(f"The ontology now has **{len(model.graph):,} facts** (triples) and "
             f"**{len(ask(model.graph, QUESTIONS['Who booked which seat?']))} bookings**.")
    st.download_button("Download the ontology", model.graph.serialize(format="pretty-xml"),
                       "cinema_organizer.owl", "application/rdf+xml", help="You can open it in Protégé.")

with works:
    diagram("""sequenceDiagram
    participant S as Subscriber
    participant F as Friends
    participant O as Organizer
    participant C as Cinema
    S->>F: CFP: rate the movies
    F-->>S: PROPOSE ratings, or REFUSE
    S->>O: INFORM: all ratings
    O->>C: REQUEST: seats side by side
    C-->>O: INFORM seats, or REFUSE
    O-->>F: INFORM: movie and seat""", "Messages between the subscriber, the friends, the organizer and the cinema")
    st.markdown("""
- **Subscriber:** invites the friends and collects their answers.
- **Friend:** accepts or refuses, and rates each movie.
- **Organizer:** removes every movie that somebody rated 0, and chooses the best average. If this movie has no
  seats side by side, it asks for the next one.
- **Cinema:** the wrapper agent. Only this agent reads and changes the ontology.

This design follows the Cinema Organizer case study from lectures 2 and 3.

**Limits:** the bookings stay only while the page is open. The movies and times are examples.
""")