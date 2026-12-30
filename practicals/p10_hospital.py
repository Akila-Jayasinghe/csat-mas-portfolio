"""Practical 10: hospital registration that is safe when many patients arrive together.

Agents (steps of a LangGraph graph):
  intake -> triage and insurance (at the same time) -> routing -> nurse (only for an emergency)
         -> scheduling -> messaging

Try it:   python -m practicals.p10_hospital
Measure:  python -m practicals.p10_hospital measure
"""
import json
import operator
import re
import sqlite3
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Annotated, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

FEE = 2500                                                          # LKR for one visit
POLICIES = {"INS-7788": ("StarHealth", 80), "INS-2211": ("SafeCare", 60)}       # the insurance pays this %
DOCTORS = {"General Medicine": ["Dr. Iyer", "Dr. Khan"], "Cardiology": ["Dr. Mehta"],
           "Orthopedics": ["Dr. Singh"], "Pediatrics": ["Dr. Nair"]}
TIMES = ["Mon 09:00", "Mon 10:00", "Tue 09:00", "Wed 11:00"]        # already in the right order


# ---------- 1. The database: the safety rules live here ----------

TABLES = """
CREATE TABLE patients (id INTEGER PRIMARY KEY, name TEXT NOT NULL, age INTEGER NOT NULL, phone TEXT NOT NULL,
                       UNIQUE (name, phone));
CREATE TABLE visits   (id INTEGER PRIMARY KEY, patient INTEGER NOT NULL REFERENCES patients, symptoms TEXT,
                       priority TEXT, department TEXT, pays INTEGER, status TEXT);
CREATE TABLE slots    (id INTEGER PRIMARY KEY, department TEXT, doctor TEXT, time TEXT);
CREATE TABLE bookings (slot INTEGER PRIMARY KEY REFERENCES slots,           -- one booking for each slot
                       visit INTEGER NOT NULL UNIQUE REFERENCES visits);    -- one slot for each visit
CREATE TABLE messages (id INTEGER PRIMARY KEY, visit INTEGER, phone TEXT, text TEXT);
CREATE TABLE audit    (id INTEGER PRIMARY KEY, visit INTEGER, agent TEXT, action TEXT, reason TEXT);
"""


class Database:
    def __init__(self):
        self.lock = threading.RLock()                               # only one thread at a time
        self.connection = sqlite3.connect(":memory:", check_same_thread=False)
        self.connection.row_factory = sqlite3.Row
        self.connection.executescript(TABLES)
        for department, doctors in DOCTORS.items():
            for time in TIMES:
                for doctor in doctors:
                    self.write("INSERT INTO slots (department, doctor, time) VALUES (?, ?, ?)", department, doctor, time)

    def write(self, sql, *values):
        with self.lock, self.connection:                            # "with connection" is one transaction
            return self.connection.execute(sql, values).lastrowid

    def read(self, sql, *values):
        with self.lock:
            return [dict(row) for row in self.connection.execute(sql, values)]

    def book(self, visit, department):
        """Find the first free slot and take it, in ONE transaction. Return the slot or None."""
        with self.lock, self.connection:
            free = self.connection.execute(
                "SELECT * FROM slots WHERE department = ? AND id NOT IN (SELECT slot FROM bookings) ORDER BY id",
                (department,)).fetchone()
            if free is None:
                return None
            self.connection.execute("INSERT INTO bookings (slot, visit) VALUES (?, ?)", (free["id"], visit))
            return dict(free)


# ---------- 2. Rules for the symptoms ----------

EMERGENCY = ["chest pain", "trouble breathing", "not breathing", "unconscious", "severe bleeding", "stroke", "seizure"]
HIGH = ["high fever", "broken", "fracture", "severe pain", "deep cut", "vomiting"]
DEPARTMENT_WORDS = {"Cardiology": ["chest", "heart", "palpitation"],
                    "Orthopedics": ["broken", "fracture", "bone", "knee", "ankle", "sprain", "back pain"]}


def mentions(text, words):
    """Return the first word that the patient really has. "No chest pain" does not count."""
    for word in words:
        for match in re.finditer(rf"\b{word}", text.lower()):
            before = text.lower()[:match.start()]
            if not re.search(r"\b(no|not|without|denies)\s+(\w+\s+)?$", before):
                return word
    return None


def find_department(age, symptoms):
    if age < 12:
        return "Pediatrics", "the patient is a child"
    for department, words in DEPARTMENT_WORDS.items():
        if word := mentions(symptoms, words):
            return department, f"the text says '{word}'"
    return "General Medicine", "no special department fits"


# ---------- 3. The agents ----------

class Visit(TypedDict, total=False):
    name: str
    age: int
    phone: str
    symptoms: str
    insurance: str
    errors: list
    visit: int
    priority: str
    pays: int
    department: str
    status: str
    message: str
    steps: Annotated[list, operator.add]            # every agent adds its own lines


def build_graph(db):
    def note(visit, agent, action, reason):
        """Write a line in the audit log, and show it on the page."""
        db.write("INSERT INTO audit (visit, agent, action, reason) VALUES (?, ?, ?, ?)", visit, agent, action, reason)
        return [{"Agent": agent, "Action": action, "Reason": reason}]

    def intake(s):
        phone, name = re.sub(r"[ -]", "", s["phone"]), " ".join(s["name"].split()).title()
        errors = []
        if not name:
            errors.append("The name is missing.")
        if not 0 <= s["age"] <= 120:
            errors.append("The age must be 0 to 120.")
        if not re.fullmatch(r"\+?\d{7,15}", phone):
            errors.append("The phone number is not valid.")
        if len(s["symptoms"].strip()) < 3:
            errors.append("The symptoms are missing.")
        if errors:
            return {"errors": errors, "status": "Rejected", "steps": note(None, "Intake", "Rejected", " ".join(errors))}
        known = db.read("SELECT id FROM patients WHERE name = ? AND phone = ?", name, phone)
        patient = known[0]["id"] if known else db.write(
            "INSERT INTO patients (name, age, phone) VALUES (?, ?, ?)", name, s["age"], phone)
        visit = db.write("INSERT INTO visits (patient, symptoms, status) VALUES (?, ?, 'Open')", patient, s["symptoms"])
        action = "Found a returning patient" if known else "Registered a new patient"
        return {"errors": [], "name": name, "phone": phone, "visit": visit,
                "steps": note(visit, "Intake", action, "checked the name and phone")}

    def triage(s):
        if word := mentions(s["symptoms"], EMERGENCY):
            priority, reason = "EMERGENCY", f"the text says '{word}'"
        elif word := mentions(s["symptoms"], HIGH):
            priority, reason = "HIGH", f"the text says '{word}'"
        else:
            priority, reason = "ROUTINE", "no urgent sign in the text"
        return {"priority": priority, "steps": note(s["visit"], "Triage", priority, reason)}

    def insurance(s):
        company, covered = POLICIES.get(s["insurance"].strip().upper(), ("No insurance", 0))
        pays = FEE * (100 - covered) // 100
        return {"pays": pays, "steps": note(s["visit"], "Insurance", f"Patient pays LKR {pays:,}",
                                            f"{company} pays {covered}%")}

    def routing(s):
        if s["priority"] == "EMERGENCY":
            department, reason = "Emergency", "the priority is EMERGENCY"
        else:
            department, reason = find_department(s["age"], s["symptoms"])
        return {"department": department, "steps": note(s["visit"], "Routing", department, reason)}

    def nurse(s):
        # The graph stops here and waits until a person answers.
        answer = interrupt({"question": "Is this really an emergency?", "symptoms": s["symptoms"]})
        if answer["confirm"]:
            return {"steps": note(s["visit"], answer["nurse"], "Confirmed the emergency", answer["reason"])}
        department, _ = find_department(s["age"], s["symptoms"])
        return {"priority": "HIGH", "department": department,
                "steps": note(s["visit"], answer["nurse"], f"Changed to HIGH, {department}", answer["reason"])}

    def scheduling(s):
        if s["priority"] == "EMERGENCY":
            status, detail = "Seen at once", "Go to the Emergency department now."
        elif slot := db.book(s["visit"], s["department"]):
            status, detail = "Booked", f"{slot['doctor']}, {slot['time']}"
        else:
            status, detail = "Waiting list", "No free slot in this department."
        db.write("UPDATE visits SET priority = ?, department = ?, pays = ?, status = ? WHERE id = ?",
                 s["priority"], s["department"], s["pays"], status, s["visit"])
        return {"status": status, "message": detail, "steps": note(s["visit"], "Scheduling", status, detail)}

    def messaging(s):
        text = {"Seen at once": f"Hello {s['name']}, please go to the Emergency department now.",
                "Booked": f"Hello {s['name']}, your {s['department']} visit is with {s['message']}. "
                          f"You pay LKR {s['pays']:,}.",
                "Waiting list": f"Hello {s['name']}, {s['department']} is full. You are on the waiting list, "
                                "and we will call you."}[s["status"]]
        db.write("INSERT INTO messages (visit, phone, text) VALUES (?, ?, ?)", s["visit"], s["phone"], text)
        return {"message": text, "steps": note(s["visit"], "Messaging", "Prepared the message", "nothing is really sent")}

    graph = StateGraph(Visit)
    for agent in [intake, triage, insurance, routing, nurse, scheduling, messaging]:
        graph.add_node(agent.__name__, agent)
    graph.add_edge(START, "intake")
    graph.add_conditional_edges("intake", lambda s: END if s["errors"] else ["triage", "insurance"],
                                ["triage", "insurance", END])
    graph.add_edge(["triage", "insurance"], "routing")              # wait for both
    graph.add_conditional_edges("routing", lambda s: "nurse" if s["priority"] == "EMERGENCY" else "scheduling",
                                ["nurse", "scheduling"])
    graph.add_edge("nurse", "scheduling")
    graph.add_edge("scheduling", "messaging")
    graph.add_edge("messaging", END)
    return graph.compile(checkpointer=MemorySaver())                # remembers a patient who waits for the nurse


class Hospital:
    def __init__(self):
        self.db = Database()
        self.graph = build_graph(self.db)

    def result(self, key):
        state = self.graph.get_state({"configurable": {"thread_id": key}})
        return {**state.values, "key": key, "waits_for_nurse": bool(state.next)}

    def register(self, key, name, age, phone, symptoms, insurance=""):
        start = {"name": name, "age": age, "phone": phone, "symptoms": symptoms, "insurance": insurance, "steps": []}
        self.graph.invoke(start, {"configurable": {"thread_id": key}})
        return self.result(key)

    def nurse_answers(self, key, confirm, nurse, reason=""):
        answer = Command(resume={"confirm": confirm, "nurse": nurse, "reason": reason})
        self.graph.invoke(answer, {"configurable": {"thread_id": key}})
        return self.result(key)


# ---------- 4. Measure ----------

PATIENTS = [                                                        # the first four are from the lab
    ("Ravi Menon", 58, "555-0101", "crushing chest pain and trouble breathing", "INS-7788"),
    ("Priya Sharma", 30, "555-0202", "high fever and cough for three days", "INS-2211"),
    ("Arav Kumar", 8, "555-0303", "knee pain after falling in the playground", ""),
    ("Meera Iyer", 45, "555-0404", "general checkup", ""),
    ("Nadeesha Perera", 34, "077 123 4567", "no chest pain, only a bad cough", "INS-2211"),
]


def rush_test(patients=40):
    """Many adults register at the same moment."""
    hospital = Hospital()
    symptoms = ["cough", "headache", "ankle sprain", "palpitation", "fever", "back pain", "checkup", "stomach pain"]

    def one(i):
        return hospital.register(str(i), f"Patient {i}", 20 + i, f"07700000{i:02}", symptoms[i % 8])["status"]

    with ThreadPoolExecutor(max_workers=16) as pool:                # 16 patients at the same time
        statuses = list(pool.map(one, range(patients)))
    slots = [row["slot"] for row in hospital.db.read("SELECT slot FROM bookings")]
    messages = hospital.db.read("SELECT DISTINCT visit FROM messages")
    return {"Patients": patients, "Slots for adults": 16, "Booked": statuses.count("Booked"),
            "Waiting list": statuses.count("Waiting list"), "Double bookings": len(slots) - len(set(slots)),
            "Lost patients": patients - len(messages)}


def measure():
    runs = [rush_test() for _ in range(5)]
    for run in runs:
        print(run)
    hospital, rows = Hospital(), []
    for i, patient in enumerate(PATIENTS):
        r = hospital.register(str(i), *patient)
        rows.append({"Patient": r["name"], "Symptoms": patient[3], "Priority": r["priority"],
                     "Department": r["department"], "Result": "Waits for the nurse" if r["waits_for_nurse"] else r["status"]})
        print(" | ".join(rows[-1].values()))
    Path("results/p10.json").write_text(json.dumps({"rush": runs, "patients": rows}, indent=2), encoding="utf-8")
    print("\nSaved to results/p10.json")


def demo():
    hospital = Hospital()
    for i, patient in enumerate(PATIENTS):
        r = hospital.register(str(i), *patient)
        if r["waits_for_nurse"]:
            print(f"{r['name']}: the graph stops and waits for the nurse ...")
            r = hospital.nurse_answers(str(i), True, "Nurse Silva", "clear signs")
        print(f"{r['name']:16} {r['priority']:9} -> {r['message']}")


if __name__ == "__main__":
    measure() if "measure" in sys.argv else demo()