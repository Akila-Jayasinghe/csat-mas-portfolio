"""Starts the website. Run: python -m streamlit run streamlit_app.py"""
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).parent

# Settings for the browser tab and the page width.
st.set_page_config(page_title="Multi-agent systems portfolio", page_icon="🤖", layout="wide")

# (file, name in the menu). A practical appears when its file exists in app_pages.
PRACTICALS = [
    ("app_pages/p01_briefing.py", "1. Briefing team"),
    ("app_pages/p02_cinema.py", "2. Cinema seats"),
    ("app_pages/p03_booking.py", "3. Cinema organizer"),
    ("app_pages/p04_kitchen.py", "4. Allergy-safe kitchen"),
    ("app_pages/p05_mood.py", "5. Hidden mood"),
    ("app_pages/p06_robot.py", "6. Warehouse robot"),
    ("app_pages/p07_supply.py", "7. Supply chain"),
    ("app_pages/p08_netlogo.py", "8. NetLogo models"),
    ("app_pages/p09_triage.py", "9. Triage assistant"),
    ("app_pages/p10_hospital.py", "10. Hospital registration"),
]

home = st.Page("app_pages/home.py", title="Home", icon=":material/home:", default=True)
ready = [st.Page(file, title=name) for file, name in PRACTICALS if (ROOT / file).exists()]

# Build the menu on the left, then run the page that the visitor chose.
menu = {"": [home]}
if ready:
    menu["Practicals"] = ready
st.navigation(menu).run()