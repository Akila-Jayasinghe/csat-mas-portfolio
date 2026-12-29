"""Practical 3: checks for the cinema organizer."""
from practicals.p03_booking import QUESTIONS, SHOWS, CinemaOrganizer, ask


def ratings(**people):
    """ratings(A=(5, 4, 1, 1)) gives {"A": {"Interstellar": 5, "Coco": 4, ...}}"""
    return {name: dict(zip(SHOWS, scores)) for name, scores in people.items()}


def test_a_movie_rated_zero_is_never_chosen():
    result = CinemaOrganizer().organize(ratings(A=(5, 1, 1, 4), B=(0, 1, 2, 3)))
    assert result["movie"] == "Mission Impossible"


def test_the_seats_are_side_by_side():
    seats = list(CinemaOrganizer().organize(ratings(A=(5, 1, 1, 1), B=(5, 1, 1, 1), C=(5, 1, 1, 1)))["seats"].values())
    numbers = sorted(int(seat[1:]) for seat in seats)
    assert len({seat[0] for seat in seats}) == 1
    assert numbers == [numbers[0], numbers[0] + 1, numbers[0] + 2]


def test_a_person_who_refuses_gets_no_seat():
    result = CinemaOrganizer().organize(ratings(A=(5, 1, 1, 1), B=(0, 0, 0, 0)), coming={"B": False})
    assert result["movie"] == "Interstellar" and list(result["seats"]) == ["A"]


def test_the_next_movie_is_used_when_the_first_is_full():
    model = CinemaOrganizer()
    group = ratings(**{f"P{i}": (5, 4, 1, 1) for i in range(8)})     # 8 people fill one row
    movies = [model.organize(group)["movie"] for _ in range(6)]
    assert movies == ["Interstellar"] * 5 + ["Coco"]
    booked = ask(model.graph, QUESTIONS["Who booked which seat?"])
    assert len(booked) == 48 == len({(b["movie"], b["row"], b["number"]) for b in booked})


def test_nobody_agrees():
    result = CinemaOrganizer().organize(ratings(A=(0, 0, 0, 0)))
    assert not result["ok"] and "seats" not in result