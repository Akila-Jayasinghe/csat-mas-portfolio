"""Page for practical 9: triage assistant."""
from datetime import datetime
from zoneinfo import ZoneInfo

import streamlit as st

from app_pages.common import diagram, lab_tab, load_results, start_page, table
from practicals.local_model import live_model
from practicals.p09_triage import (
    AWAKE,
    MODEL,
    NAMES,
    PATIENTS,
    check_patient,
    check_text,
    guidance,
    news2,
    recorded,
    safe_text,
    show,
    write_summary,
)

try_it, lab, results, works = start_page(
    9, "Triage assistant",
    "Nurses must find the sickest patient first. The score must be exact, and a doctor must sign.", "p09_triage")

with try_it:
    st.warning("Teaching demonstration. Do not use it for real patients.")
    name = st.selectbox("Example patient", list(PATIENTS))
    example = PATIENTS[name]
    left, right = st.columns([2, 3])
    with left:
        a, b = st.columns(2)
        p = {
            "problem": left.text_input("Main problem", example["problem"], key=name + "problem"),
            "breathing": a.number_input("Breaths per minute", 0, 80, example["breathing"], key=name + "b"),
            "oxygen": b.number_input("Oxygen saturation (%)", 40, 100, example["oxygen"], key=name + "o"),
            "systolic": a.number_input("Systolic pressure", 40, 300, example["systolic"], key=name + "s"),
            "pulse": b.number_input("Pulse", 0, 250, example["pulse"], key=name + "p"),
            "temperature": a.number_input("Temperature (°C)", 25.0, 45.0, example["temperature"], 0.1, key=name + "t"),
            "age": b.number_input("Age", 0, 120, example["age"], key=name + "a"),
            "awake": left.selectbox("Consciousness", AWAKE, AWAKE.index(example["awake"]), key=name + "c"),
            "on_oxygen": left.toggle("Gets oxygen", example["on_oxygen"], key=name + "g"),
            "infection": left.toggle("Infection is possible", example["infection"], key=name + "i"),
            "pregnant": left.toggle("Pregnant", example["pregnant"], key=name + "r"),
            "scale_2": left.toggle("Oxygen target 88 to 92% (scale 2)", example["scale_2"], key=name + "2"),
        }
    problems = check_patient(p)
    with right:
        for problem in problems:
            st.error(problem)
        if not problems:
            score = news2(p)
            a, b = st.columns(2)
            a.metric("NEWS2 score", score["total"], border=True)
            b.metric("Level", score["level"], border=True)
            table([{"Measure": NAMES[n], "Value": show(p, n), "Points": s} for n, s in score["parts"].items()])

            model = live_model(MODEL)
            if model and st.button(f"Let {model} write now", help="Do not type data of a real person."):
                with st.spinner("The model is writing"):
                    try:
                        st.session_state.written = {"patient": p, "text": write_summary(p, score, model)[0], "model": model}
                    except RuntimeError as problem:         # for example, the free limit is used up
                        st.warning(str(problem))
            text, source, reasons = None, "", []
            written = st.session_state.get("written")
            if written and written["patient"] == p:         # keep the text until the values change
                text, source = written["text"], f"Written now by {written['model']}, checked by code"
            elif p == example and name in recorded():
                text, source = recorded()[name]["text"], "Recorded from the model, checked by code"
            if text:
                reasons = check_text(text, p, score)
            st.markdown("**Summary for the doctor**")
            if text and not reasons:
                st.info(text)
                st.caption(source)
            else:
                text = safe_text(p, score)
                st.info(text)
                st.caption("Written by code." + (" The text of the model was refused: " + " ".join(reasons) if reasons else ""))
            st.markdown("**Guidance**\n" + "\n".join(f"- {note}" for note in guidance(p, score)))
    if not problems:
        with st.form("doctor"):
            st.markdown("**The report is not final until a doctor signs.**")
            a, b, c = st.columns([2, 2, 3])
            doctor = a.text_input("Name of the doctor")
            decision = b.selectbox("Decision", ["Agree", "Make it more urgent", "Make it less urgent"])
            reason = c.text_input("Reason")
            if st.form_submit_button("Sign", type="primary"):
                if not doctor.strip() or (decision != "Agree" and not reason.strip()):
                    st.error("Write your name. If you change the level, also write a reason.")
                else:
                    time = datetime.now(ZoneInfo("Asia/Colombo")).strftime("%d %B %Y, %H:%M")
                    lines = [f"{NAMES[n]}: {show(p, n)} ({s} points)" for n, s in score["parts"].items()]
                    st.session_state.report_for = name
                    st.session_state.report = "\n".join(
                        ["TRIAGE REPORT (teaching demonstration)", f"Main problem: {p['problem']}", *lines,
                         f"NEWS2 score: {score['total']}, level: {score['level']}", f"Summary: {text}",
                         f"Decision: {decision}. Reason: {reason or 'none'}", f"Signed by {doctor}, {time}"])
        if st.session_state.get("report_for") == name:
            st.success("Signed.")
            st.code(st.session_state.report, language=None)
            st.download_button("Download the report", st.session_state.report, "triage_report.txt")

with lab:
    lab_tab("p09", "One agent reads the vital signs, searches the web, writes a summary and saves a report.", [
        "The agent searched the web for the word \"None\" and got pages that have nothing to do with the patient.",
        "It read the vital signs 10 times, but it never saved a report.",
        "At the end it only repeated the numbers. Nothing calculates how urgent the patient is.",
        "No doctor checks the answer.",
    ])

with results:
    data = load_results("p09")
    if data:
        a, b = st.columns(2)
        a.metric("Score of the code is the same as the expected score", f"{data['same']} of {data['patients']}", border=True)
        b.metric("Texts of the model that the checker refused", f"{data['refused']} of {data['summaries']}", border=True)
        st.write("The expected scores come from the official NEWS2 chart.")
        table(data["rows"])
        st.markdown(f"**What the model ({data['model']}) wrote**")
        for t in data["texts"]:
            with st.expander(f"{t['Patient']}: {'refused' if t['Refused because'] else 'accepted'}"):
                st.write(t["Text"])
                for reason in t["Refused because"]:
                    st.markdown(f"- :red[{reason}]")

with works:
    diagram("""flowchart LR
    V[Vital signs] --> C{Valid?}
    C -->|no| X[Refuse]
    C -->|yes| S[NEWS2 score]
    S --> L[Language model writes]
    L --> K{Text is correct?}
    K -->|yes| D([Doctor signs])
    K -->|no| T[Safe text by code] --> D""", "Code checks the patient and the score, the model writes, code checks the text, a doctor signs")
    st.markdown("""
- **Check:** refuses impossible values, children under 16 and pregnant patients, because the score is not valid.
- **Score:** plain code follows the NEWS2 chart. The language model never calculates.
- **Guidance:** short notes that are stored in the app. There is no web search.
- **Summary:** the language model writes three sentences.
- **Checker:** code refuses the text if it adds a number, names a disease or drug, gives a wrong score, or forgets a
  serious sign. Then the safe text is used.
- **Doctor:** signs, or changes the level with a reason.

**Limits:** the checker finds only the mistakes that I thought of. This is not a medical device.

**Source of the score:** Royal College of Physicians. *National Early Warning Score (NEWS) 2.* London: RCP, 2017.
[Read about NEWS2](https://www.rcp.ac.uk/improving-care/resources/national-early-warning-score-news-2/)
""")