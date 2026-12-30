"""Practical 10: checks for the hospital registration."""
import sqlite3

import pytest  # type: ignore

from practicals.p10_hospital import EMERGENCY, PATIENTS, Hospital, mentions, rush_test


def test_the_rush_has_no_double_booking_and_loses_nobody():
    result = rush_test()
    assert result["Double bookings"] == 0 and result["Lost patients"] == 0
    assert result["Booked"] == 16 and result["Waiting list"] == 24


def test_the_database_itself_refuses_a_second_booking():
    db = Hospital().db
    db.write("INSERT INTO bookings (slot, visit) VALUES (1, 1)")
    with pytest.raises(sqlite3.IntegrityError):
        db.write("INSERT INTO bookings (slot, visit) VALUES (1, 2)")


def test_an_emergency_waits_for_the_nurse():
    hospital = Hospital()
    waiting = hospital.register("a", *PATIENTS[0])
    assert waiting["waits_for_nurse"] and "message" not in waiting
    done = hospital.nurse_answers("a", True, "Nurse Silva")
    assert done["status"] == "Seen at once"


def test_the_nurse_can_change_an_emergency():
    hospital = Hospital()
    hospital.register("a", *PATIENTS[0])
    done = hospital.nurse_answers("a", False, "Nurse Silva", "old problem")
    assert done["priority"] == "HIGH" and done["status"] == "Booked"


def test_no_chest_pain_is_not_chest_pain():
    assert mentions("no chest pain, only a bad cough", EMERGENCY) is None
    assert mentions("no fever but chest pain", EMERGENCY) == "chest pain"


def test_wrong_details_are_rejected():
    result = Hospital().register("a", "", 130, "12", "")
    assert result["status"] == "Rejected" and len(result["errors"]) == 4


def test_a_returning_patient_is_found():
    hospital = Hospital()
    hospital.register("a", *PATIENTS[3])
    assert hospital.register("b", *PATIENTS[3])["steps"][0]["Action"] == "Found a returning patient"