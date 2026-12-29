"""Practical 2: checks for the seat planner."""
import pytest

from practicals.p02_cinema import METHODS, BoxOffice, Cinema


@pytest.mark.parametrize("method", METHODS)
def test_no_seat_has_two_owners(method):
    for seed in range(20):
        cinema = Cinema(method, groups=60, seed=seed).run()
        assert cinema.report()["Double bookings"] == 0


def test_every_group_gets_all_its_seats_or_none():
    cinema = Cinema("together", groups=60, seed=3).run()
    assert all(len(g.seats) in (0, g.size) for g in cinema.schedule.agents)


def test_groups_sit_together_when_there_is_room():
    assert Cinema("together", groups=8, seed=3).run().report()["Groups split (%)"] == 0


def test_box_office_refuses_the_whole_request_if_one_seat_is_taken():
    office = Cinema(groups=0).office
    assert office.reserve(1, [(0, 0)])
    assert not office.reserve(2, [(0, 0), (0, 1)])
    assert office.owner[0, 1] == 0          # the free seat was not touched