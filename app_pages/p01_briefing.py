"""Page for practical 1: briefing team."""
import streamlit as st

from app_pages.common import (
    bar_chart,
    diagram,
    lab_tab,
    load_results,
    start_page,
    table,
)
from practicals.local_model import live_model
from practicals.p01_briefing import (
    MODEL,
    RECORDED,
    REPORTS,
    build_graph,
    check_finding,
    decide,
    start,
)

try_it, lab, results, works = start_page(
    1, "Briefing team",
    "A leader must decide fast from a report. Every statement must come from the report, and a person must decide.",
    "p01_briefing")

with try_it:
    if not RECORDED.exists():
        st.info("There is no recording yet. Run: python -m practicals.p01_briefing record")
        st.stop()
    a, b = st.columns([3, 2], vertical_alignment="bottom")
    name = a.selectbox("Report", list(REPORTS))
    model = live_model(MODEL)
    live = model and b.toggle(f"Run {model} now", help="Off: you see the answers that I recorded on my computer.")
    report = REPORTS[name]
    with st.expander("Read the report"):
        st.markdown("\n".join(f"{i + 1}. {line}" for i, line in enumerate(report["lines"])))
    if st.button("Start the team", type="primary"):
        with st.spinner("The agents are working"):
            writer = model if live else None
            try:
                graph = build_graph(name, writer)
                state = start(graph)
            except RuntimeError as problem:         # for example, the free limit is used up
                st.warning(f"{problem} You see the recorded answers.")
                writer, graph = None, build_graph(name)
                state = start(graph)
            st.session_state.team = {"report": name, "graph": graph, "state": state, "writer": writer}
    team = st.session_state.get("team")
    if team and team["report"] == name:
        state = team["state"]
        st.caption(f"{team['writer']} answered now." if team["writer"] else f"These answers were recorded from {MODEL} on my computer.")
        a, b, c = st.columns(3)
        a.metric("Accepted findings", len(state["findings"]) - len(state["rejected"]), border=True)
        b.metric("Rejected findings", len(state["rejected"]), border=True)
        c.metric("Risk level", state["risk"]["level"], border=True)
        st.markdown("**Findings that the fact checker accepted**")
        table([{"Line": f["line"], "Words from the report": f["quote"], "Analyst": f["agent"]} for f in state["accepted"]])
        for f in state["rejected"]:
            st.error(f"Rejected ({f['agent']}): \"{f['quote']}\". {f['reason']}")

        if "brief" not in state:
            st.warning("**The team waits for you.** There is no brief until a person decides.")
            for column, (i, option) in zip(st.columns(3), enumerate(state["options"], 1)):
                with column.container(border=True, height="stretch"):
                    st.markdown(f"**{i}. {option['name']}**\n\n{option['goal']}\n\n**Risk:** {option['risk']}")
            st.write(f"The governance officer says that option {state['review']['safest_option']} is the safest.")
            with st.form("decision"):
                a, b, c = st.columns([2, 2, 3])
                choice = a.selectbox("Your decision", [1, 2, 3, 0],
                                     format_func=lambda i: f"Approve option {i}" if i else "Reject all")
                person = b.text_input("Your name")
                reason = c.text_input("Your reason")
                if st.form_submit_button("Decide", type="primary"):
                    if person.strip() and reason.strip():
                        team["state"] = decide(team["graph"], choice, person, reason)
                        st.rerun()
                    st.error("Write your name and your reason.")
        else:
            st.success("A person decided, so the brief was written.")
            with st.container(border=True):
                st.markdown(state["brief"])
            st.download_button("Download the brief", state["brief"], "brief.md")

    with st.expander("Try to cheat the fact checker"):
        a, b = st.columns([1, 4])
        line = a.number_input("Line", 1, len(report["lines"]), 2)
        quote = b.text_input("Words from this line", "a fortified enemy position")
        meaning = st.text_input("What it means", "20 vehicles are ready to attack.")
        problem = check_finding({"line": line, "quote": quote, "meaning": meaning}, report["lines"])
        if problem:
            st.error("Rejected. " + problem)
        else:
            st.success("Accepted.")

with lab:
    lab_tab("p01", "Seven agents read a defence report and write a brief for a commander. Nobody checks them.", [
        "The brief says \"Confidence 82%\", but no agent and no report gives this number.",
        "The planner writes about a \"fortified enemy presence\". These words are not in the report.",
        "The governance agent asks for a review by a person, but the program continues without it.",
        "The brief stops in the middle of a sentence, because the answer was too long.",
    ])

with results:
    data = load_results("p01")
    if data:
        first = data["reports"]["Defence report (lab)"]
        a, b = st.columns(2)
        a.metric("Lab version: numbers that are not in the report", len(data["lab_new_numbers"]), border=True)
        b.metric("My version: numbers that are not in the report", len(first["new_numbers"]), border=True)
        st.write("The same report and the same model. I counted the numbers in all the answers of the lab version, "
                 "and in the final brief of my version.")
        table([{"Report": n, "Findings": r["found"], "Accepted": r["accepted"], "Rejected": r["rejected"],
                "Lines nobody used": r["unused"], "New numbers in the brief": len(r["new_numbers"]),
                "Model time (s)": r["seconds"]} for n, r in data["reports"].items()])
        st.write("Numbers of the lab version: " + ", ".join(data["lab_new_numbers"]))
    if team := st.session_state.get("team"):
        bar_chart([{"Agent": t["Agent"], "Seconds": t["Seconds"]} for t in team["state"]["times"]], "Agent", "Seconds",
                  "Seconds for each agent (the first agent also loads the model)")

with works:
    diagram("""flowchart LR
    R[Report] --> A[Field analyst] & B[Signals analyst] & C[Logistics analyst]
    A & B & C --> F[Fact checker: code]
    F --> K[Risk officer] --> P[Planner] --> G[Governance officer] --> H([Person decides])
    H --> W[Brief: code]""", "Three analysts, a fact checker, risk, planner, governance, a person, and then the brief")
    st.markdown("""
- **Three analysts:** work at the same time. Each one must copy the exact words of a line in the report.
- **Fact checker:** plain code. It rejects wrong lines, changed words and new numbers.
- **Risk officer, planner, governance officer:** get only the accepted findings.
- **Person:** the graph stops here and waits. This is `interrupt` in LangGraph.
- **Brief:** code puts it together, so it is never cut off. It also lists the lines that no analyst used.

**Limits:** the fact checker checks words and numbers. It cannot check if an explanation is wise. The flood report is an
invented example. The app only supports a decision and starts no action.
""")