"""Practical 3: friends choose a movie, and the bookings live in an ontology.

Agents (from the Cinema Organizer case study in lectures 2 and 3):
  Subscriber  invites the friends and collects their answers
  Friend      accepts or refuses, and rates each movie from 0 to 5
  Organizer   chooses the best movie that nobody rated 0, and asks for seats
  Cinema      the only agent that reads and changes the ontology (wrapper agent)

Try it:  python -m practicals.p03_booking
"""
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote

import mesa
from rdflib import RDF, RDFS, Graph, Literal, Namespace
from rdflib.namespace import OWL

LAB_FILE = Path(__file__).resolve().parent.parent / "ontologies" / "booking.owl"
BK = Namespace("http://example.org/booking.owl#")       # the same namespace as in the lab

SHOWS = {"Interstellar": "18:30", "Coco": "16:00", "Gaadi": "19:00", "Mission Impossible": "20:15"}
ROWS, SEATS_IN_ROW = "ABCDE", 8                         # 40 seats for each show
BEST_ROWS = "CDBEA"                                     # the middle rows are used first


def uri(kind, *names):
    """A safe address for a thing, for example Show_Mission%20Impossible."""
    return BK[kind + "_" + "_".join(quote(str(name)) for name in names)]


# ---------- 1. The ontology ----------

def build_ontology():
    """Start with the lab file and add shows, seats, customers and bookings."""
    g = Graph()
    g.parse(LAB_FILE, format="xml")
    g.bind("bk", BK)
    for name in ["Show", "Customer", "Booking", "Rating"]:
        g.add((BK[name], RDF.type, OWL.Class))
    g.add((BK.MiddleSeat, RDFS.subClassOf, BK.Seat))    # a middle seat is also a seat
    g.add((BK.SideSeat, RDFS.subClassOf, BK.Seat))

    for movie, time in SHOWS.items():
        show = uri("Show", movie)
        g.add((show, RDF.type, BK.Show))
        g.add((show, BK.movie, Literal(movie)))
        g.add((show, BK.startsAt, Literal(time)))
        for row in ROWS:
            for number in range(1, SEATS_IN_ROW + 1):
                seat = uri("Seat", movie, row, number)
                g.add((seat, RDF.type, BK.MiddleSeat if row in "CD" else BK.SideSeat))
                g.add((seat, BK.seatOf, show))
                g.add((seat, BK.row, Literal(row)))
                g.add((seat, BK.number, Literal(number)))
                g.add((seat, BK.isAvailable, Literal(True)))
    return g


QUESTIONS = {
    "How many seats are free for each show?": """
SELECT ?movie ?time (COUNT(?seat) AS ?free) WHERE {
  ?show a bk:Show ; bk:movie ?movie ; bk:startsAt ?time .
  ?seat bk:seatOf ?show ; bk:isAvailable true .
} GROUP BY ?movie ?time ORDER BY ?time""",
    "Who booked which seat?": """
SELECT ?name ?movie ?row ?number WHERE {
  ?booking a bk:Booking ; bk:bookedBy ?customer ; bk:hasSeat ?seat .
  ?customer bk:name ?name .
  ?seat bk:row ?row ; bk:number ?number ; bk:seatOf ?show .
  ?show bk:movie ?movie .
} ORDER BY ?movie ?row ?number""",
    "Which middle seats are still free?": """
SELECT ?movie ?row ?number WHERE {
  ?seat a bk:MiddleSeat ; bk:isAvailable true ; bk:row ?row ; bk:number ?number ; bk:seatOf ?show .
  ?show bk:movie ?movie .
} ORDER BY ?movie ?row ?number""",
    "What is the average rating of each movie?": """
SELECT ?movie (AVG(?score) AS ?average) (COUNT(?score) AS ?votes) WHERE {
  ?rating a bk:Rating ; bk:ratingOf ?show ; bk:score ?score .
  ?show bk:movie ?movie .
} GROUP BY ?movie ORDER BY DESC(?average)""",
}


def ask(graph, question):
    """Run a SPARQL question and return a list of dictionaries."""
    answer = graph.query(question, initNs={"bk": BK})
    return [{str(v): row[v].toPython() for v in answer.vars if row[v] is not None} for row in answer]


# ---------- 2. The messages and the agents ----------

@dataclass
class Message:
    sender: str
    receiver: str
    kind: str                   # CFP, PROPOSE, REFUSE, REQUEST or INFORM
    text: str                   # for people
    data: dict = field(default_factory=dict)    # for the agents


class TalkingAgent(mesa.Agent):
    """An agent with a name that can send messages."""

    def __init__(self, model, name):
        super().__init__(name, model)
        self.name = name

    def send(self, receiver, kind, text, **data):
        self.model.post(Message(self.name, receiver, kind, text, data))


class Friend(TalkingAgent):
    def __init__(self, model, name, ratings, coming):
        super().__init__(model, name)
        self.ratings, self.coming = ratings, coming

    def receive(self, message):
        if message.kind == "CFP" and self.coming:
            text = ", ".join(f"{movie} {score}" for movie, score in self.ratings.items())
            self.send(message.sender, "PROPOSE", text, ratings=self.ratings)
        elif message.kind == "CFP":
            self.send(message.sender, "REFUSE", "I cannot come")


class Subscriber(Friend):
    """The friend who starts the evening. It waits until everybody has answered."""

    def start(self, friends):
        self.waiting = set(friends)
        self.answers = {self.name: self.ratings}
        for friend in friends:
            self.send(friend, "CFP", "Cinema tonight? Rate the movies from 0 to 5")
        self.finish_if_ready()

    def receive(self, message):
        if message.kind in ("PROPOSE", "REFUSE"):
            self.waiting.discard(message.sender)
            if message.kind == "PROPOSE":
                self.answers[message.sender] = message.data["ratings"]
            self.finish_if_ready()

    def finish_if_ready(self):
        if not self.waiting:
            self.send("Organizer", "INFORM", f"{len(self.answers)} people are coming", answers=self.answers)


class Organizer(TalkingAgent):
    def receive(self, message):
        result = self.model.result
        if message.sender == "Cinema" and message.kind == "INFORM":
            result.update(ok=True, movie=self.movie, seats=message.data["seats"])
            for person, seat in result["seats"].items():
                self.send(person, "INFORM", f"{self.movie} at {SHOWS[self.movie]}, seat {seat}")
        elif message.sender == "Cinema":            # no seats side by side: try the next movie
            self.ask_for_next_movie()
        else:                                       # the answers from the subscriber
            answers = message.data["answers"]
            self.people = list(answers)
            average = {m: sum(a[m] for a in answers.values()) / len(answers) for m in SHOWS}
            allowed = [m for m in SHOWS if all(a[m] > 0 for a in answers.values())]    # 0 is a veto
            self.options = sorted(allowed, key=lambda m: -average[m])
            result.update(ok=False, average=average, people=self.people,
                          reason="No movie is left that everybody accepts and that has enough seats side by side.")
            self.model.agents_by_name["Cinema"].store_ratings(answers)
            self.ask_for_next_movie()

    def ask_for_next_movie(self):
        if self.options:
            self.movie = self.options.pop(0)
            self.send("Cinema", "REQUEST", f"{len(self.people)} seats side by side for {self.movie}",
                      movie=self.movie, people=self.people)


class Cinema(TalkingAgent):
    """The wrapper agent. The other agents never touch the ontology."""

    def receive(self, message):
        movie, people = message.data["movie"], message.data["people"]
        seats = self.find_seats(movie, len(people))
        if seats:
            booked = self.book(people, seats)
            self.send(message.sender, "INFORM", "Booked " + ", ".join(booked.values()), seats=booked)
        else:
            self.send(message.sender, "REFUSE", f"Not enough seats side by side for {movie}")

    def find_seats(self, movie, size):
        """Seats side by side in the best possible row, near the middle."""
        g = self.model.graph
        for row in BEST_ROWS:
            starts = range(1, SEATS_IN_ROW - size + 2)
            for first in sorted(starts, key=lambda n: abs(n + (size - 1) / 2 - (SEATS_IN_ROW + 1) / 2)):
                seats = [uri("Seat", movie, row, first + i) for i in range(size)]
                if all((seat, BK.isAvailable, Literal(True)) in g for seat in seats):
                    return seats
        return []

    def book(self, people, seats):
        """Write one booking for each person. set() replaces the old value, add() adds a new fact."""
        g, booked = self.model.graph, {}
        for person, seat in zip(people, seats):
            number = len(set(g.subjects(RDF.type, BK.Booking))) + 1
            booking, customer = uri("Booking", number), uri("Customer", person)
            g.set((seat, BK.isAvailable, Literal(False)))
            g.add((customer, RDF.type, BK.Customer))
            g.add((customer, BK.name, Literal(person)))
            g.add((booking, RDF.type, BK.Booking))
            g.add((booking, BK.bookedBy, customer))
            g.add((booking, BK.hasSeat, seat))
            booked[person] = f"{g.value(seat, BK.row)}{g.value(seat, BK.number)}"
        return booked

    def store_ratings(self, answers):
        g = self.model.graph
        for person, ratings in answers.items():
            for movie, score in ratings.items():
                rating = uri("Rating", person, movie)
                g.set((rating, RDF.type, BK.Rating))
                g.set((rating, BK.ratingOf, uri("Show", movie)))
                g.set((rating, BK.score, Literal(int(score))))


# ---------- 3. The model that delivers the messages ----------

class CinemaOrganizer(mesa.Model):
    def __init__(self, graph=None):
        super().__init__()
        self.graph = graph or build_ontology()
        self.log, self.result = [], {}

    def post(self, message):
        self.queue.append(message)
        self.log.append(message)

    def organize(self, ratings, coming=None):
        """ratings: {name: {movie: 0 to 5}}. The first person is the subscriber."""
        coming = coming or {}
        self.queue, self.log, self.result = [], [], {}
        first, *others = ratings
        subscriber = Subscriber(self, first, ratings[first], True)
        friends = [Friend(self, n, ratings[n], coming.get(n, True)) for n in others]
        self.agents_by_name = {a.name: a for a in
                               [subscriber, *friends, Organizer(self, "Organizer"), Cinema(self, "Cinema")]}
        subscriber.start(others)
        while self.queue:                           # deliver the messages one by one
            message = self.queue.pop(0)
            self.agents_by_name[message.receiver].receive(message)
        return self.result


EXAMPLE = {
    "Akila": dict(zip(SHOWS, (5, 3, 2, 4))),
    "Nimal": dict(zip(SHOWS, (4, 4, 3, 5))),
    "Sara": dict(zip(SHOWS, (0, 5, 4, 4))),
    "Ruwan": dict(zip(SHOWS, (5, 1, 1, 3))),
}

if __name__ == "__main__":
    model = CinemaOrganizer()
    result = model.organize(EXAMPLE, coming={"Ruwan": False})
    for m in model.log:
        print(f"{m.sender:>10} -> {m.receiver:10} {m.kind:8} {m.text}")
    print("\nAverage ratings:", {m: round(v, 2) for m, v in result["average"].items()})
    print("Movie:", result["movie"], "| Seats:", result["seats"])
    for question, code in QUESTIONS.items():
        rows = ask(model.graph, code)
        print(f"\n{question}  ({len(rows)} rows)")
        for row in rows[:4]:
            print("  ", row)