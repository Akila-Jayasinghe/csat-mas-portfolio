"""Practical 9: triage in which code calculates the score, and a doctor signs.

Steps:
  check_patient -> news2 -> guidance -> write_summary (language model) -> check_text (code) -> doctor signs

The score is NEWS2: Royal College of Physicians, National Early Warning Score (NEWS) 2, London, 2017.
Teaching demonstration. Do not use it for real patients.

Try it:   python -m practicals.p09_triage
Record:   python -m practicals.p09_triage record       (Ollama must run)
Measure:  python -m practicals.p09_triage measure
"""
import json
import re
import sys
from pathlib import Path

from practicals.local_model import ask

MODEL = "llama3.2"
RECORDED = Path(__file__).resolve().parent.parent / "results" / "recorded" / "p09.json"

# ---------- 1. The NEWS2 chart: up to this value -> points ----------

CHART = {
    "breathing": [(8, 3), (11, 1), (20, 0), (24, 2), (999, 3)],                 # breaths per minute
    "oxygen": [(91, 3), (93, 2), (95, 1), (100, 0)],                            # oxygen in the blood, %
    "systolic": [(90, 3), (100, 2), (110, 1), (219, 0), (999, 3)],              # upper blood pressure
    "pulse": [(40, 3), (50, 1), (90, 0), (110, 1), (130, 2), (999, 3)],         # beats per minute
    "temperature": [(35.0, 3), (36.0, 1), (38.0, 0), (39.0, 1), (99, 2)],       # degrees Celsius
}
LIMITS = {"breathing": (0, 80), "oxygen": (40, 100), "systolic": (40, 300), "pulse": (0, 250),
          "temperature": (25, 45), "age": (0, 120)}
NAMES = {"breathing": "Breathing rate", "oxygen": "Oxygen saturation", "on_oxygen": "Air or oxygen",
         "systolic": "Systolic blood pressure", "pulse": "Pulse", "awake": "Consciousness", "temperature": "Temperature"}
AWAKE = ["Alert", "New confusion", "Reacts to voice", "Reacts to pain", "No reaction"]
ACTIONS = {         # level -> (what to do, how often to check)
    "Low": ("A nurse decides if more care is needed.", "every 4 to 6 hours"),
    "Low-medium": ("A clinician reviews the patient urgently.", "at least every hour"),
    "Medium": ("A clinician or acute team assesses the patient urgently.", "at least every hour"),
    "High": ("A critical care team assesses the patient now.", "all the time"),
}


def check_patient(p):
    """Return a list of problems. The score is used only if the list is empty."""
    problems = [f"{name}: {p[name]} is impossible. Measure again."
                for name, (low, high) in LIMITS.items() if not low <= p[name] <= high]
    if p["age"] < 16:
        problems.append("NEWS2 is not valid for patients under 16.")
    if p["pregnant"]:
        problems.append("NEWS2 is not valid in pregnancy.")
    return problems


def points(name, value):
    return next(score for up_to, score in CHART[name] if value <= up_to)


def oxygen_scale_2(value, on_oxygen):
    """For some lung patients, when a doctor has set a target of 88 to 92%."""
    for up_to, score in [(83, 3), (85, 2), (87, 1), (92, 0)]:
        if value <= up_to:
            return score
    if not on_oxygen:
        return 0
    return 1 if value <= 94 else 2 if value <= 96 else 3


def news2(p):
    """Calculate the score. No language model is used here."""
    parts = {name: points(name, p[name]) for name in CHART}
    if p["scale_2"]:
        parts["oxygen"] = oxygen_scale_2(p["oxygen"], p["on_oxygen"])
    parts["on_oxygen"] = 2 if p["on_oxygen"] else 0
    parts["awake"] = 0 if p["awake"] == "Alert" else 3
    total = sum(parts.values())
    serious = [name for name, score in parts.items() if score == 3]
    level = "High" if total >= 7 else "Medium" if total >= 5 else "Low-medium" if serious else "Low"
    return {"total": total, "parts": {name: parts[name] for name in NAMES}, "serious": serious, "level": level}


def show(p, name):
    if name == "on_oxygen":
        return "Oxygen" if p["on_oxygen"] else "Air"
    return str(p[name])


def guidance(p, score):
    """Short notes that I stored, in my own words, from the RCP report. There is no web search."""
    action, often = ACTIONS[score["level"]]
    if score["total"] == 0:
        often = "at least every 12 hours"
    notes = [action, f"Check the vital signs {often}."]
    if score["level"] == "Low-medium":
        notes.append("One measure has 3 points. This alone needs an urgent review.")
    if p["infection"] and score["total"] >= 5:
        notes.append("Infection is possible and the score is 5 or more, so think of sepsis.")
    notes.append("If a nurse or doctor is worried, their opinion is more important than the score.")
    return notes


# ---------- 2. The language model writes, and code checks ----------

def safe_text(p, score):
    """The backup text. Code writes it, so it is always correct."""
    high = ["gets oxygen" if name == "on_oxygen" else f"{NAMES[name].lower()} {show(p, name).lower()}"
            for name, s in score["parts"].items() if s]
    return (f"The NEWS2 score is {score['total']}, and the level is {score['level'].lower()}. "
            f"Not normal: {', '.join(high) or 'nothing'}. " + " ".join(guidance(p, score)[:2]))


def make_prompt(p, score):
    lines = "\n".join(f"- {NAMES[name]}: {show(p, name)} ({s} points)" for name, s in score["parts"].items())
    return (f"Write a handover of 3 short sentences for a doctor.\nMain problem: {p['problem']}\n{lines}\n"
            f"NEWS2 total: {score['total']}\nLevel: {score['level']}\nNext step: {' '.join(guidance(p, score)[:2])}\n\n"
            "Use only these facts. Name every measure that has 3 points. "
            "Do not name a disease or a drug. Do not write a number that is not in the list.")


def write_summary(p, score, model=MODEL):
    schema = {"type": "object", "properties": {"summary": {"type": "string", "maxLength": 700}}, "required": ["summary"]}
    answer, seconds = ask(model, make_prompt(p, score), schema)
    return " ".join(answer["summary"].split()), seconds


FORBIDDEN = ["sepsis", "pneumonia", "covid", "influenza", "heart attack", "stroke", "asthma", "copd", "antibiotic",
             "paracetamol", "aspirin", "diagnosis", "diagnosed"]
SIGN_WORDS = {"breathing": "breath|respirat", "oxygen": "oxygen|spo2|saturation", "on_oxygen": "oxygen",
              "systolic": "blood pressure|systolic", "pulse": "pulse|heart rate", "awake": "conscious|confus|alert|react",
              "temperature": "temperature|fever"}
# Finds "gets oxygen" or "is on oxygen", but not "oxygen saturation is 90".
GETS_OXYGEN = (r"\b(on|gets?|getting|receiv\w+|given|needs?|requir\w+|with|is|of|supplement\w+)( \w+){0,2} oxygen"
               r"(?! (sat|level))|oxygen (therapy|support|mask)")


def check_text(text, p, score):
    """Return the reasons to refuse the text. An empty list means that the text can be shown."""
    low, reasons = text.lower(), []
    allowed = set(re.findall(r"\d+(?:\.\d+)?", make_prompt(p, score)))
    for number in re.findall(r"\d+(?:\.\d+)?", text):
        if number not in allowed:
            reasons.append(f"The number {number} is not in the patient data.")
    for word in FORBIDDEN:
        if re.search(rf"\b{word}", low) and word not in p["problem"].lower():
            reasons.append(f"It names '{word}'. This is the decision of a doctor.")
    said = re.search(r"score\D{0,20}(\d+)", low)
    if said and int(said[1]) != score["total"]:
        reasons.append(f"It says that the score is {said[1]}, but it is {score['total']}.")
    for name in score["serious"]:
        if not re.search(SIGN_WORDS[name], low):
            reasons.append(f"It does not name a serious sign: {NAMES[name].lower()}.")
    if "3 points" in low and not score["serious"]:
        reasons.append("It says that a measure has 3 points, but no measure has 3 points.")
    if p["pulse"] <= 50 and re.search(r"pulse[^.,]{0,20}(elevated|high|rapid|fast)", low):
        reasons.append("It says that the pulse is high, but it is low.")
    if score["total"] and re.search(r"\b(signs|measures|values)\b[^.]{0,40}\b(normal|stable)\b", low):
        reasons.append("It says that the signs are normal, but the score is not 0.")
    if p["on_oxygen"] and not re.search(GETS_OXYGEN, low):
        reasons.append("It does not say that the patient gets oxygen.")
    some_low = p["breathing"] < 12 or p["oxygen"] < 96 or p["systolic"] < 111 or p["pulse"] < 51 or p["temperature"] < 36.1
    if some_low and re.search(r"\b(high|elevated) vital signs", low):
        reasons.append("It says that the vital signs are high, but some of them are low.")
    return reasons


# ---------- 3. Test patients ----------

def patient(problem, breathing, oxygen, on_oxygen, systolic, pulse, awake, temperature, age,
            pregnant=False, scale_2=False, infection=False):
    return {"problem": problem, "breathing": breathing, "oxygen": oxygen, "on_oxygen": on_oxygen, "systolic": systolic, "pulse": pulse,
                "awake": awake, "temperature": temperature, "age": age, "pregnant": pregnant, "scale_2": scale_2, "infection": infection}


PATIENTS = {
    "1. Lab patient": patient("Fever and shortness of breath", 24, 93, False, 145, 110, "Alert", 38.5, 45, infection=True),
    "2. Healthy adult": patient("Routine check", 16, 98, False, 122, 72, "Alert", 36.8, 30),
    "3. Very ill": patient("Confused and breathless", 28, 90, True, 88, 134, "New confusion", 39.4, 70, infection=True),
    "4. Slow pulse": patient("Dizzy", 16, 97, False, 118, 38, "Alert", 36.5, 62),
    "5. Mild fever": patient("Sore throat", 18, 97, False, 128, 94, "Alert", 38.2, 25, infection=True),
    "6. Lung patient (scale 2)": patient("More breathless than usual", 22, 90, True, 135, 88, "Alert", 36.9, 68, scale_2=True),
    "7. Child": patient("Fever", 24, 93, False, 145, 110, "Alert", 38.5, 9),
}
# The expected scores, taken from the official NEWS2 chart.
# Write a number, or "refuse" if NEWS2 is not valid for this patient.
MY_SCORES = [6, 0, 19, 3, 2, 4, "refuse"]


def score_or_refuse(p):
    return "refuse" if check_patient(p) else news2(p)["total"]


def recorded():
    """The answers of the model that I saved on my computer. The website uses them."""
    return json.loads(RECORDED.read_text(encoding="utf-8")) if RECORDED.exists() else {}


def record():
    answers = {}
    for name, p in PATIENTS.items():
        if not check_patient(p):
            text, seconds = write_summary(p, news2(p))
            answers[name] = {"text": text, "seconds": seconds, "model": MODEL}
            print(f"{name} ({seconds} s): {text}\n")
    RECORDED.parent.mkdir(parents=True, exist_ok=True)
    RECORDED.write_text(json.dumps(answers, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Saved to results/recorded/p09.json")


def measure():
    if None in MY_SCORES:
        sys.exit("First write the 7 expected scores in MY_SCORES.")
    if not recorded():
        sys.exit("First run: python -m practicals.p09_triage record")
    rows, texts = [], []
    for (name, p), mine in zip(PATIENTS.items(), MY_SCORES):
        rows.append({"Patient": name, "Expected score": str(mine), "Score of the code": str(score_or_refuse(p))})
        if name in recorded():
            text = recorded()[name]["text"]
            texts.append({"Patient": name, "Text": text, "Refused because": check_text(text, p, news2(p))})
    result = {"patients": len(rows), "same": sum(r["Expected score"] == r["Score of the code"] for r in rows), "rows": rows,
              "summaries": len(texts), "refused": sum(bool(t["Refused because"]) for t in texts), "texts": texts,
              "model": MODEL}
    for row in rows:
        print(row)
    print(f"\nSame score: {result['same']} of {result['patients']}")
    for t in texts:
        print(f"{t['Patient']}: {'REFUSED. ' + ' '.join(t['Refused because']) if t['Refused because'] else 'accepted'}")
    print(f"Refused texts: {result['refused']} of {result['summaries']}")
    Path("results/p09.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Saved to results/p09.json")


def demo():
    p = PATIENTS["1. Lab patient"]
    score = news2(p)
    for name, s in score["parts"].items():
        print(f"  {NAMES[name]:24} {show(p, name):>14} {s} points")
    print(f"  Total {score['total']}, level {score['level']}\n")
    print("Safe text:", safe_text(p, score))
    print("\nA bad text is refused:")
    for reason in check_text("The patient has pneumonia and a score of 9.", p, score):
        print("  -", reason)


if __name__ == "__main__":
    record() if "record" in sys.argv else measure() if "measure" in sys.argv else demo()