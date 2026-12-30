"""Page for practical 10: hospital registration."""
import uuid

import streamlit as st

from app_pages.common import diagram, lab_tab, load_results, start_page, table
from practicals.p10_hospital import PATIENTS, Hospital, rush_test

try_it, lab, results, works = start_page(
    10, "Hospital registration",
    "Many patients register at once. Emergencies go first, and no slot is given twice.", "p10_hospital")

if "hospital" not in st.session_state:                  # every visitor gets an own hospital
    st.session_state.hospital = Hospital()
    st.session_state.visit = None
hospital = st.session_state.hospital

with try_it:
    left, right = st.columns([2, 3])
    with left:
        example = st.selectbox("Example patient", PATIENTS, format_func=lambda p: f"{p[0]}: {p[3]}")
        with st.form("registration"):
            name = st.text_input("Name", example[0])
            a, b = st.columns(2)
            age = a.number_input("Age", 0, 120, example[1])
            phone = b.text_input("Phone", example[2])
            symptoms = st.text_area("Symptoms", example[3], height=80)
            insurance = st.text_input("Insurance number", example[4], help="Valid: INS-7788 and INS-2211")
            if st.form_submit_button("Register", type="primary"):
                st.session_state.visit = hospital.register(str(uuid.uuid4()), name, age, phone, symptoms, insurance)
    with right:
        visit = st.session_state.visit
        if visit is None:
            st.info("Register a patient to see the agents work.")
        elif visit["errors"]:
            st.error(" ".join(visit["errors"]))
        elif visit["waits_for_nurse"]:
            st.warning(f"**The graph waits for a nurse.** Possible emergency: {visit['name']}, \"{visit['symptoms']}\"")
            a, b = st.columns(2)
            nurse = a.text_input("Nurse", "Nurse Silva")
            reason = b.text_input("Reason")
            yes = a.button("Confirm the emergency", type="primary", width="stretch")
            no = b.button("Not an emergency", width="stretch")
            if (yes or no) and not (nurse.strip() and reason.strip()):
                st.error("Write the name of the nurse and a reason.")
            elif yes or no:
                st.session_state.visit = hospital.nurse_answers(visit["key"], yes, nurse, reason)
                st.rerun()
        elif visit["status"] == "Waiting list":
            st.warning(visit["message"])
        else:
            st.success(visit["message"])
        if visit:
            table(visit["steps"])
    st.markdown("**All visits**")
    visits = hospital.db.read("""
        SELECT p.name AS Name, IFNULL(v.priority, '') AS Priority, IFNULL(v.department, '') AS Department,
               IFNULL(s.doctor, '') AS Doctor, IFNULL(s.time, '') AS Time, v.pays AS "Pays (LKR)", v.status AS Status
        FROM visits v JOIN patients p ON p.id = v.patient
        LEFT JOIN bookings b ON b.visit = v.id LEFT JOIN slots s ON s.id = b.slot ORDER BY v.id DESC""")
    if visits:
        table(visits)
    else:
        st.caption("No visits yet.")

with lab:
    lab_tab("p10", "Seven agents register four patients one after another. Rules replace the language model.", [
        ("The notebook as it was given made 0 appointments and sent 0 messages, but the report still said that the "
        "registration was complete. The agent stopped because of its iteration limit."),
        "After I fixed one text helper, all four patients got an appointment and a message.",
        "No person checks an emergency, and all records are lost when the program ends.",
    ])

with results:
    data = load_results("p10")
    if data:
        runs = data["rush"]
        st.write(f"**Rush test:** {runs[0]['Patients']} patients register at the same moment for "
                 f"{runs[0]['Slots for adults']} slots. I repeated it {len(runs)} times.")
        a, b, c, d = st.columns(4)
        a.metric("Booked", runs[0]["Booked"], border=True)
        b.metric("Waiting list", runs[0]["Waiting list"], border=True)
        c.metric("Double bookings", sum(r["Double bookings"] for r in runs), border=True, help="Sum of all the runs")
        d.metric("Lost patients", sum(r["Lost patients"] for r in runs), border=True, help="Sum of all the runs")
        table([{"Run": i + 1, **r} for i, r in enumerate(runs)])
        if st.button("Run the rush test now"):
            table([rush_test()])
        st.markdown("**Five example patients**")
        table(data["patients"])
    with st.expander("Audit log of your visits"):
        log = hospital.db.read("SELECT visit AS Visit, agent AS Agent, action AS Action, reason AS Reason FROM audit")
        if log:
            table(log)
        else:
            st.write("Empty. Register a patient first.")

with works:
    diagram("""flowchart LR
    I[Intake] --> T[Triage] --> R[Routing]
    I --> P[Insurance] --> R
    R -->|emergency| N([Nurse decides])
    R -->|other| S[Scheduling]
    N --> S
    S <-->|one transaction| D[(Database)]
    S --> M[Messaging]""", "Intake, then triage and insurance together, routing, nurse, scheduling and messaging")
    st.markdown("""
- **Intake:** checks the details and finds returning patients.
- **Triage and insurance:** work at the same time, because they do not need each other.
- **Routing:** emergency first, then children, then the words in the symptoms.
- **Nurse:** the graph stops and waits. A person confirms the emergency or changes it.
- **Scheduling:** finds a free slot and takes it in one database transaction.
- **Messaging:** prepares the text. Nothing is really sent.
- **The safety rule is in the database:** the slot is the primary key of the bookings table, so a second booking for
  the same slot is impossible, even if an agent makes a mistake.

**Limits:** the word rules do not understand every sentence, so this is not for real patients. The records stay
only while the page is open.
""")