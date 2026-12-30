"""Practical 9: checks for the triage assistant."""
import pytest

from practicals.p09_triage import (
    MY_SCORES,
    PATIENTS,
    check_patient,
    check_text,
    news2,
    points,
    safe_text,
    score_or_refuse,
)

LAB = PATIENTS["1. Lab patient"]


@pytest.mark.parametrize("name, mine", list(zip(PATIENTS, MY_SCORES)), ids=list(PATIENTS))
def test_the_code_gives_the_expected_score(name, mine):
    assert score_or_refuse(PATIENTS[name]) == mine


@pytest.mark.parametrize("name, value, expected", [
    ("breathing", 8, 3), ("breathing", 9, 1), ("breathing", 20, 0), ("breathing", 21, 2), ("breathing", 25, 3),
    ("oxygen", 91, 3), ("oxygen", 92, 2), ("oxygen", 96, 0), ("systolic", 90, 3), ("systolic", 111, 0),
    ("systolic", 220, 3), ("pulse", 40, 3), ("pulse", 91, 1), ("pulse", 131, 3), ("temperature", 35.0, 3),
    ("temperature", 38.1, 1), ("temperature", 39.1, 2)])
def test_the_borders_of_the_chart(name, value, expected):
    assert points(name, value) == expected


def test_a_child_and_a_wrong_measurement_are_refused():
    assert check_patient(PATIENTS["7. Child"])
    assert check_patient({**LAB, "oxygen": 193})


def test_the_checker_refuses_bad_texts():
    score = news2(LAB)
    assert check_text("The score is 9.", LAB, score)                        # wrong score and a new number
    assert check_text("The patient has pneumonia.", LAB, score)             # a disease
    assert check_text("All vital signs are normal.", LAB, score)            # not true


def test_the_checker_finds_a_missing_serious_sign():
    p = PATIENTS["4. Slow pulse"]
    assert "pulse" in " ".join(check_text("The patient is dizzy. The level is low-medium.", p, news2(p)))


def test_the_checker_finds_missing_oxygen_and_wrong_high():
    p = PATIENTS["6. Lung patient (scale 2)"]
    score = news2(p)
    assert check_text("The breathing rate is 22 and the oxygen saturation is 90.", p, score)     # gets oxygen is missing
    assert check_text("The patient gets oxygen and has high vital signs.", p, score)              # 90% is low, not high
    assert check_text("The patient gets oxygen. The breathing rate is 22.", p, score) == []       # a correct text


def test_the_safe_text_always_passes():
    for p in PATIENTS.values():
        if not check_patient(p):
            assert check_text(safe_text(p, news2(p)), p, news2(p)) == []