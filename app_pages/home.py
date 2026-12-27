"""Home page: who made this, and the list of practicals."""
from pathlib import Path

import streamlit as st

PAGES = Path(__file__).parent

# (number, page file, title, one-line description)
PRACTICALS = [
    (1, "p01_briefing.py", "Briefing team", "Agents read a report, code checks the facts, and a person decides."),
    (2, "p02_cinema.py", "Cinema seats", "Groups book seats together, and no seat is sold twice."),
    (3, "p03_booking.py", "Cinema organizer", "Agents choose a movie for friends and store bookings in an ontology."),
    (4, "p04_kitchen.py", "Allergy-safe kitchen", "A reasoner proves that a dish is safe before it is sent."),
    (5, "p05_mood.py", "Hidden mood", "An agent guesses how a customer feels from what they do."),
    (6, "p06_robot.py", "Warehouse robot", "A robot learns the shortest route with a Deep Q-Network."),
    (7, "p07_supply.py", "Supply chain", "A shop learns how much to order when deliveries take days."),
    (8, "p08_netlogo.py", "NetLogo models", "Virus spread and T cell search, from Assignment 01."),
    (9, "p09_triage.py", "Triage assistant", "Code scores the patient, a model writes, and a doctor signs."),
    (10, "p10_hospital.py", "Hospital registration", "Agents register many patients at once with safe bookings."),
]

st.title("Multi-agent systems portfolio")
st.write("Practicals for CS32032 Complex Systems and Agent Technology, "
         "General Sir John Kotelawala Defence University.")
st.write("**V.P. Akila Jayasinghe** | D/BCS/24/0003")

st.subheader("The practicals")

left, right = st.columns(2)
for number, file, title, text in PRACTICALS:
    column = left if number <= 5 else right      # 1 to 5 on the left, 6 to 10 on the right
    with column.container(border=True):
        st.markdown(f"**{number}. {title}**")
        st.write(text)
        if (PAGES / file).exists():
            st.page_link(f"app_pages/{file}", label="Open", icon=":material/arrow_forward:")
        else:
            st.caption("Coming soon")

st.caption("The lab notebooks are by Dr. Kaneeka Vidanage.")