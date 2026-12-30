"""Practical 1: a briefing team with a fact checker, and a person who decides.

Agents (steps of a LangGraph graph):
  three analysts (at the same time) -> fact checker (code) -> risk -> planner -> governance -> person -> brief (code)

Try it:   python -m practicals.p01_briefing
Record:   python -m practicals.p01_briefing record      (Ollama must run, about 1 minute)
Measure:  python -m practicals.p01_briefing measure
"""
import json
import operator
import re
import sys
from pathlib import Path
from typing import Annotated, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from practicals.local_model import ask

MODEL = "gemma3:4b"
ROOT = Path(__file__).resolve().parent.parent
RECORDED = ROOT / "results" / "recorded" / "p01.json"

REPORTS = {
    "Defence report (lab)": {
        "lines": ["Time: 2026-06-15 14:30 UTC",
                  "Detected movement of 12 armored vehicles near Northern Sector Delta.",
                  "Satellite imagery indicates temporary encampment established within the last 24 hours.",
                  "Communications intercepts show encrypted radio traffic increased by 240%.",
                  "Weather conditions favorable for vehicle movement.",
                  "Nearby civilian settlements: 3 villages within 12km radius."],
        "analysts": {"Field analyst": "vehicles, camps, places and people",
                     "Signals analyst": "radio, communication and networks",
                     "Logistics analyst": "weather, transport, supplies and roads"},
    },
    "Flood in Sri Lanka": {                             # an invented report for a second use case
        "lines": ["Time: 2026-05-21 06:15 Colombo",
                  "The river gauge at Kaduwela shows 7.2 metres and rose 0.8 metres in the last 3 hours.",
                  "Rain is forecast to continue for the next 18 hours.",
                  "About 450 families live in the low area on the east bank.",
                  "The mobile network is down in 2 of 5 divisions.",
                  "The main bridge is closed to heavy vehicles.",
                  "4 rescue boats and 2 medical teams are ready at the district office.",
                  "The school on Hill Road can shelter 600 people."],
        "analysts": {"Field analyst": "water, rain and people at risk",
                     "Signals analyst": "phone network and warnings",
                     "Logistics analyst": "boats, roads, shelter and medical teams"},
    },
}


# ---------- 1. The fact checker: plain code, no language model ----------

def numbers(text):
    return re.findall(r"\d+(?:\.\d+)?", text.replace(",", ""))


def new_numbers(text, lines):
    """The numbers in a text that do not exist in the report. "Option 1" and "line 2" do not count."""
    text = re.sub(r"(?m)^[\s*#]*\d+[.)]\s", " ", text)
    text = re.sub(r"(?i)\b(action|option|line)\s+\d+", " ", text)
    known = numbers(" ".join(lines))
    return [n for n in numbers(text) if n not in known]


def simple(text):
    """Small letters, and only letters and digits, so that a comma or a capital letter does not matter."""
    return " ".join(re.findall(r"[a-z0-9.%]+", text.lower())).strip(" .")


def check_finding(finding, lines):
    """Return None if the finding is supported by the report. If not, return the reason."""
    number, quote = finding["line"], simple(finding["quote"])
    if not 1 <= number <= len(lines):
        return f"Line {number} does not exist."
    if len(quote.split()) < 3:
        return "The quote is too short."
    if quote not in simple(lines[number - 1]):
        return f"These words are not in line {number}."
    if extra := [n for n in numbers(finding["meaning"]) if n not in numbers(lines[number - 1])]:
        return f"The number {extra[0]} is not in line {number}."
    return None


def remove_new_numbers(answer, lines):
    """Delete every sentence that has a number that is not in the report. Works for texts, lists and dictionaries."""
    if isinstance(answer, dict):
        return {key: remove_new_numbers(value, lines) for key, value in answer.items()}
    if isinstance(answer, list):
        return [remove_new_numbers(value, lines) for value in answer]
    if isinstance(answer, str):
        sentences = re.split(r"(?<=[.!?])\s+", answer.replace("*", "").strip())
        kept = [s for s in sentences if not new_numbers(s, lines)]
        return " ".join(kept) or "(Removed: it had a number that is not in the report.)"
    return answer


# ---------- 2. What the model must return ----------

TEXT, NUMBER = {"type": "string", "maxLength": 300}, {"type": "integer"}


def form(**fields):
    return {"type": "object", "properties": fields, "required": list(fields)}


def list_of(item, least, most):
    return {"type": "array", "items": item, "minItems": least, "maxItems": most}


FINDINGS = form(findings=list_of(form(line=NUMBER, quote=TEXT, meaning=TEXT), 1, 3), missing=TEXT)
RISK = form(level={"type": "string", "enum": ["GREEN", "YELLOW", "ORANGE", "RED"]}, reason=TEXT)
OPTIONS = form(options=list_of(form(name=TEXT, goal=TEXT, benefit=TEXT, risk=TEXT), 3, 3))
REVIEW = form(civilians=TEXT, escalation=TEXT, ethics=TEXT, safest_option=NUMBER)


# ---------- 3. The graph ----------

class Briefing(TypedDict, total=False):
    findings: Annotated[list, operator.add]         # three analysts write here at the same time
    missing: Annotated[list, operator.add]
    times: Annotated[list, operator.add]
    accepted: list
    rejected: list
    unused: list                                    # report lines that no accepted finding uses
    risk: dict
    options: list
    review: dict
    decision: dict
    brief: str


def build_graph(report_name, model=None, save_to=None):
    """model=None uses the recorded answers. save_to collects new answers for the recording."""
    lines = REPORTS[report_name]["lines"]
    analysts = REPORTS[report_name]["analysts"]
    numbered = "\n".join(f"[line {i + 1}] {line}" for i, line in enumerate(lines))
    recorded = {} if model else json.loads(RECORDED.read_text(encoding="utf-8"))[report_name]

    def call(agent, prompt, schema):
        if model:
            answer, seconds = ask(model, prompt, schema)
            if save_to is not None:
                save_to[agent] = {"answer": answer, "seconds": seconds}
        else:
            answer, seconds = recorded[agent]["answer"], recorded[agent]["seconds"]
        return answer, [{"Agent": agent, "Seconds": seconds}]

    def make_analyst(agent, area):
        def analyst(state):
            answer, times = call(agent, (
                f"Report:\n{numbered}\n\nYou are the {agent}. Your area is only: {area}. "
                "Other analysts do the other areas.\nChoose the 1 to 3 lines that are about your area. For each one, "
                "write its number in 'line', copy its exact words into 'quote', and explain it in one short sentence in 'meaning'. "
                "Use only facts from the report. In 'missing', write one sentence about information that is missing."), FINDINGS)
            return {"findings": [{**f, "agent": agent} for f in answer["findings"]],
                    "missing": remove_new_numbers([answer["missing"]], lines), "times": times}
        return analyst

    def fact_checker(state):
        accepted, rejected = {}, []
        for finding in sorted(state["findings"], key=lambda f: f["line"]):
            if reason := check_finding(finding, lines):
                rejected.append({**finding, "reason": reason})
            elif finding["line"] in accepted:           # two analysts found the same fact
                old = accepted[finding["line"]]
                if finding["agent"] not in old["agent"]:
                    old["agent"] += ", " + finding["agent"]
            else:
                accepted[finding["line"]] = dict(finding)
        unused = [f"Line {i + 1}: {line}" for i, line in enumerate(lines) if i + 1 not in accepted]
        return {"accepted": list(accepted.values()), "rejected": rejected, "unused": unused}

    def facts(state):
        return "\n".join(f"- {f['quote']}" for f in state["accepted"])

    def risk(state):
        answer, times = call("Risk officer", (
            f"Facts:\n{facts(state)}\n\nChoose the risk level GREEN, YELLOW, ORANGE or RED. "
            "Explain it in two short sentences. Use only these facts."), RISK)
        return {"risk": remove_new_numbers(answer, lines), "times": times}

    def planner(state):
        answer, times = call("Planner", (
            f"Risk level: {state['risk']['level']}\nFacts:\n{facts(state)}\n\n"
            "Give 3 different options to the person in charge: a careful one, a medium one and a strong one. "
            "Every option must protect civilians. Write one short sentence for the goal, for the benefit, and for the risk "
            "(what can go wrong with this option). Do not write new numbers."), OPTIONS)
        return {"options": remove_new_numbers(answer["options"], lines), "times": times}

    def governance(state):
        listed = "\n".join(f"{i + 1}. {o['name']}: {o['goal']} Risk: {o['risk']}" for i, o in enumerate(state["options"]))
        answer, times = call("Governance officer", (
            f"Facts:\n{facts(state)}\n\nOptions:\n{listed}\n\nWrite one short sentence about each: the effect on "
            "civilians, the danger that the situation gets worse, and ethics. Then give the number of the safest option."), REVIEW)
        answer["safest_option"] = min(3, max(1, answer["safest_option"]))
        return {"review": remove_new_numbers(answer, lines), "times": times}

    def person(state):
        return {"decision": interrupt("Which option do you approve?")}      # the graph stops here

    def write_brief(state):
        """Code writes the brief, only from accepted findings and the approved option."""
        decision = state["decision"]
        signed = f"**Decided by:** {decision['name']}. **Reason:** {decision['reason']}"
        if decision["option"] == 0:
            return {"brief": f"**No option was approved.**\n\n{signed}"}
        option = state["options"][decision["option"] - 1]
        return {"brief": "\n".join([
            f"**Risk level:** {state['risk']['level']}. {state['risk']['reason']}", "", "**What we know**",
            *[f"- \"{f['quote']}\" (line {f['line']}, {f['agent']})" for f in state["accepted"]], "",
            f"**Approved option: {option['name']}**", f"- Goal: {option['goal']}", f"- Benefit: {option['benefit']}",
            f"- Risk: {option['risk']}", "", "**Be careful**", f"- Civilians: {state['review']['civilians']}",
            f"- Escalation: {state['review']['escalation']}", f"- Ethics: {state['review']['ethics']}", "",
            "**What we do not know**", *[f"- {text}" for text in state["missing"]], "",
            "**Lines of the report that no analyst used**", *[f"- {line}" for line in state["unused"] or ["None"]], "", signed])}

    graph = StateGraph(Briefing)
    for agent, area in analysts.items():
        graph.add_node(agent, make_analyst(agent, area))
        graph.add_edge(START, agent)                                # all three start together
    for step in [fact_checker, risk, planner, governance, person, write_brief]:
        graph.add_node(step.__name__ + "_step", step)
    graph.add_edge(list(analysts), "fact_checker_step")             # wait for all three
    graph.add_edge("fact_checker_step", "risk_step")
    graph.add_edge("risk_step", "planner_step")
    graph.add_edge("planner_step", "governance_step")
    graph.add_edge("governance_step", "person_step")
    graph.add_edge("person_step", "write_brief_step")
    graph.add_edge("write_brief_step", END)
    return graph.compile(checkpointer=MemorySaver())


SETTINGS = {"configurable": {"thread_id": "briefing"}}


def start(graph):
    """Run the graph until it waits for the person."""
    graph.invoke({"findings": [], "missing": [], "times": []}, SETTINGS)
    return graph.get_state(SETTINGS).values


def decide(graph, option, name, reason):
    """option 1, 2 or 3, or 0 to reject all. Then the graph continues."""
    return graph.invoke(Command(resume={"option": option, "name": name, "reason": reason}), SETTINGS)


# ---------- 4. Record and measure ----------

def record():
    answers = {}
    for name in REPORTS:
        answers[name] = {}
        state = start(build_graph(name, MODEL, save_to=answers[name]))
        print(f"{name}: {len(state['accepted'])} accepted, {len(state['rejected'])} rejected, "
              f"{sum(t['Seconds'] for t in state['times']):.0f} seconds of model time")
    RECORDED.parent.mkdir(parents=True, exist_ok=True)
    RECORDED.write_text(json.dumps(answers, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Saved to results/recorded/p01.json")


def lab_text():
    """The answers of all the lab agents, from the saved output of my notebook."""
    notebook = json.loads((ROOT / "lab_runs" / "01_Defence_Briefing.ipynb").read_text(encoding="utf-8"))
    for cell in notebook["cells"]:
        if "=== ISR ===" in "".join(cell["source"]) and cell.get("outputs"):
            return "".join("".join(output.get("text", "")) for output in cell["outputs"])
    sys.exit("The notebook lab_runs/01_Defence_Briefing.ipynb has no saved output.")


def measure():
    result = {"model": MODEL, "reports": {}}
    for name, report in REPORTS.items():
        graph = build_graph(name)
        state = start(graph)
        brief = decide(graph, state["review"]["safest_option"], "Test person", "Test")["brief"]
        result["reports"][name] = {
            "found": len(state["findings"]), "rejected": len(state["rejected"]),
            "accepted": len(state["findings"]) - len(state["rejected"]), "facts": len(state["accepted"]),
            "unused": len(state["unused"]),
            "new_numbers": new_numbers(brief, report["lines"]),
            "seconds": round(sum(t["Seconds"] for t in state["times"]), 1)}
        print(name, result["reports"][name])
    result["lab_new_numbers"] = new_numbers(lab_text(), REPORTS["Defence report (lab)"]["lines"])
    print("Numbers in the lab answers that are not in the report:", result["lab_new_numbers"])
    (ROOT / "results" / "p01.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print("Saved to results/p01.json")


def demo():
    lines = REPORTS["Defence report (lab)"]["lines"]
    tests = [("A true finding", 2, "movement of 12 armored vehicles", "12 vehicles are moving."),
             ("A made-up quote", 2, "movement of 12 heavy tanks", "Tanks are moving."),
             ("A made-up number", 2, "movement of 12 armored vehicles", "20 vehicles are moving."),
             ("A wrong line", 3, "movement of 12 armored vehicles", "12 vehicles are moving.")]
    for name, line, quote, meaning in tests:
        reason = check_finding({"line": line, "quote": quote, "meaning": meaning}, lines)
        print(f"{name:18} {'REJECTED. ' + reason if reason else 'accepted'}")


if __name__ == "__main__":
    record() if "record" in sys.argv else measure() if "measure" in sys.argv else demo()