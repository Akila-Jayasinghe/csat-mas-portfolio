"""Practical 1: checks for the briefing team."""
from practicals.p01_briefing import (
    REPORTS,
    build_graph,
    check_finding,
    decide,
    new_numbers,
    remove_new_numbers,
    start,
)

LINES = REPORTS["Defence report (lab)"]["lines"]


def finding(line, quote, meaning="It is important."):
    return {"line": line, "quote": quote, "meaning": meaning}


def test_a_true_finding_is_accepted():
    assert check_finding(finding(2, "Movement of 12 armored vehicles", "12 vehicles are moving."), LINES) is None


def test_a_made_up_quote_is_rejected():
    assert check_finding(finding(3, "a fortified enemy position"), LINES)


def test_a_made_up_number_is_rejected():
    assert check_finding(finding(2, "movement of 12 armored vehicles", "20 vehicles are moving."), LINES)


def test_a_wrong_line_is_rejected():
    assert check_finding(finding(9, "movement of 12 armored vehicles"), LINES)
    assert check_finding(finding(4, "movement of 12 armored vehicles"), LINES)


def test_sentences_with_new_numbers_are_removed():
    assert remove_new_numbers("12 vehicles move. We are 82% sure.", LINES) == "12 vehicles move."


def test_there_is_no_brief_before_a_person_approves():
    graph = build_graph("Defence report (lab)")             # needs the recording from step 2.1D
    state = start(graph)
    assert "brief" not in state and len(state["options"]) == 3
    brief = decide(graph, 1, "Akila", "The safest one")["brief"]
    assert "Akila" in brief and new_numbers(brief, LINES) == []


def test_a_person_can_reject_every_option():
    graph = build_graph("Flood in Sri Lanka")
    start(graph)
    assert "No option was approved" in decide(graph, 0, "Akila", "We need more information")["brief"]