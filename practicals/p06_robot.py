"""Practical 6: a warehouse robot that learns its route with a complete DQN.

Parts:
  Warehouse   the map with start, goal, shelves and rewards
  Network     a small neural network, written in NumPy so that training is fast
  train       the DQN: replay memory, target network, stop at the end, random start cells

Try it:   python -m practicals.p06_robot
Measure:  python -m practicals.p06_robot measure      (about 2 minutes)
"""
import json
import sys
from collections import deque
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

MOVES = [(-1, 0), (1, 0), (0, -1), (0, 1)]          # up, down, left, right
ARROWS = "↑↓←→"
MAPS = {                                            # S start, G goal, # shelf, . floor
    "Lab grid (5 x 5)": ["S....", ".#...", "..#..", "...#.", "....G"],
    "Aisles (8 x 8)": ["S.......", ".##.##..", ".##.##..", "........",
                       ".##.##..", ".##.##..", "........", ".......G"],
    "Narrow gap (8 x 8)": ["S..#....", "...#....", "...#....", "........",
                           "...#....", "...#....", "...#....", "...#...G"],
}


# ---------- 1. The map ----------

class Warehouse:
    def __init__(self, rows):
        self.rows, self.height, self.width = rows, len(rows), len(rows[0])
        cells = {(r, c): rows[r][c] for r in range(self.height) for c in range(self.width)}
        self.start = next(cell for cell, kind in cells.items() if kind == "S")
        self.goal = next(cell for cell, kind in cells.items() if kind == "G")
        self.floor = [cell for cell, kind in cells.items() if kind in "S."]

    def number(self, cell):
        """Give every cell its own number: 0, 1, 2, ..."""
        return cell[0] * self.width + cell[1]

    def move(self, cell, action):
        """Return the new cell, the reward, and whether the trip is over."""
        row = min(self.height - 1, max(0, cell[0] + MOVES[action][0]))
        col = min(self.width - 1, max(0, cell[1] + MOVES[action][1]))
        kind = self.rows[row][col]
        reward = {"G": 10, "#": -10}.get(kind, -1)
        return (row, col), reward, kind in "G#"

    def shortest(self):
        """Breadth-first search: the length of the best possible route, or None."""
        distance, queue = {self.start: 0}, deque([self.start])
        while queue:
            cell = queue.popleft()
            if cell == self.goal:
                return distance[cell]
            for action in range(4):
                new = self.move(cell, action)[0]
                if new not in distance and self.rows[new[0]][new[1]] != "#":
                    distance[new] = distance[cell] + 1
                    queue.append(new)
        return None


# ---------- 2. The neural network ----------

class Network:
    """The number of a cell goes in. Four Q-values come out, one for each move."""

    def __init__(self, cells, rng, hidden=64, rate=0.001):
        sizes = [cells, hidden, hidden, 4]
        self.weights = [rng.normal(0, 0.1 if i == 0 else (2 / a) ** 0.5, (a, b))
                        for i, (a, b) in enumerate(zip(sizes, sizes[1:]))]
        self.weights += [np.zeros(b) for b in sizes[1:]]            # the three bias vectors
        self.mean = [np.zeros_like(w) for w in self.weights]        # memory of the Adam method
        self.square = [np.zeros_like(w) for w in self.weights]
        self.updates, self.rate = 0, rate

    def layers(self, cells):
        w1, w2, w3, b1, b2, b3 = self.weights
        hidden1 = np.maximum(0, w1[cells] + b1)
        hidden2 = np.maximum(0, hidden1 @ w2 + b2)
        return hidden1, hidden2, hidden2 @ w3 + b3

    def q_values(self, cells):
        return self.layers(cells)[2]

    def learn(self, cells, actions, targets):
        """One training step: move the Q-values of the chosen actions towards the targets."""
        hidden1, hidden2, q = self.layers(cells)
        w1, w2, w3 = self.weights[:3]
        each = np.arange(len(cells))
        error = np.zeros_like(q)
        error[each, actions] = np.clip(q[each, actions] - targets, -5, 5) * 2 / len(cells)
        back2 = (error @ w3.T) * (hidden2 > 0)                      # send the error back through the network
        back1 = (back2 @ w2.T) * (hidden1 > 0)
        first = np.zeros_like(w1)
        np.add.at(first, cells, back1)
        gradients = [first, hidden1.T @ back2, hidden2.T @ error, back1.sum(0), back2.sum(0), error.sum(0)]
        self.updates += 1
        for w, g, m, s in zip(self.weights, gradients, self.mean, self.square):     # Adam
            m += 0.1 * (g - m)
            s += 0.001 * (g * g - s)
            w -= self.rate * (m / (1 - 0.9 ** self.updates)) / (np.sqrt(s / (1 - 0.999 ** self.updates)) + 1e-8)

    def copy_from(self, other):
        self.weights = [w.copy() for w in other.weights]


# ---------- 3. Training ----------

LAB = {"replay": False, "target_network": False, "stop_at_end": False, "random_start": False}
VERSIONS = {                                        # each version adds one part to the version above
    "Lab method": LAB,
    "+ stop at the end": {**LAB, "stop_at_end": True},
    "+ replay memory": {**LAB, "stop_at_end": True, "replay": True},
    "+ target network": {**LAB, "stop_at_end": True, "replay": True, "target_network": True},
    "+ random start (final)": {},
}


def route(world, network, start=None):
    """Follow the best known move from each cell, for at most 100 steps."""
    cell = start or world.start
    path = [cell]
    for _ in range(100):
        action = network.q_values([world.number(cell)])[0].argmax()
        cell, _, over = world.move(cell, action)
        path.append(cell)
        if over:
            break
    return path


def train(rows, trips=400, seed=0, replay=True, target_network=True, stop_at_end=True, random_start=True,
          progress=None):
    """Train one robot. Return its route, Q-values, rewards and results."""
    world, rng = Warehouse(rows), np.random.default_rng(seed)
    size = world.height * world.width
    network, target = Network(size, rng), Network(size, rng)
    target.copy_from(network)
    memory, rewards, moves, epsilon = deque(maxlen=5000), [], 0, 1.0
    for trip in range(trips):
        cell = world.floor[rng.integers(len(world.floor))] if random_start else world.start
        total = 0
        for _ in range(100):
            number = world.number(cell)
            if rng.random() < epsilon:
                action = int(rng.integers(4))                               # explore: a random move
            else:
                action = int(network.q_values([number])[0].argmax())        # use what it knows
            new, reward, over = world.move(cell, action)
            memory.append((number, action, reward, world.number(new), over))

            if replay:                              # learn from 32 old moves in mixed order
                batch = [memory[i] for i in rng.integers(len(memory), size=32)] if len(memory) >= 32 else []
            else:                                   # the lab learns only from the last move
                batch = [memory[-1]]
            if batch:
                cells, actions, reward_list, new_cells, overs = map(np.array, zip(*batch))
                future = (target if target_network else network).q_values(new_cells).max(axis=1)
                if stop_at_end:
                    future = future * (1 - overs)   # after the goal or a crash there is no future
                network.learn(cells, actions, reward_list + 0.99 * future)
            moves += 1
            if moves % 100 == 0:
                target.copy_from(network)
            cell, total = new, total + reward
            if over:
                break
        epsilon = max(0.05, epsilon * 0.985)
        rewards.append(total)
        if progress:
            progress((trip + 1) / trips)

    path = route(world, network)
    return {"route": path, "steps": len(path) - 1, "reached": path[-1] == world.goal, "rewards": rewards,
            "best": path[-1] == world.goal and len(path) - 1 == world.shortest(),
            "from_cells": 100 * np.mean([route(world, network, c)[-1] == world.goal for c in world.floor]),
            "q": network.q_values(np.arange(size)).reshape(world.height, world.width, 4)}


# ---------- 4. Measure ----------

def one_run(job):
    map_name, version, seed = job
    result = train(MAPS[map_name], seed=seed, **VERSIONS[version])
    return map_name, version, bool(result["best"]), float(result["from_cells"])


def measure(seeds=10):
    jobs = [(m, v, s) for m in MAPS for v in VERSIONS for s in range(seeds)]
    print(f"Training {len(jobs)} robots. This takes about 2 minutes.", flush=True)
    with ProcessPoolExecutor(max_workers=6) as pool:            # train 6 robots at the same time
        runs = list(pool.map(one_run, jobs))
    result = {"trainings": seeds, "trips": 400, "maps": {}}
    for m in MAPS:  # noqa: PLC0206
        rows = []
        for v in VERSIONS:
            mine = [r for r in runs if r[0] == m and r[1] == v]
            rows.append({"Version": v, "Found the shortest route": sum(r[2] for r in mine),
                         "Goal reached from (% of cells)": round(float(np.mean([r[3] for r in mine])), 1)})
        result["maps"][m] = {"shortest": Warehouse(MAPS[m]).shortest(), "rows": rows}
        print(f"\n{m}, shortest route: {result['maps'][m]['shortest']} steps")
        for row in rows:
            print("  ", row)
    Path("results/p06.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print("\nSaved to results/p06.json")


def demo():
    rows = MAPS["Aisles (8 x 8)"]
    world, result = Warehouse(rows), train(rows)
    for r, line in enumerate(rows):
        print("  " + " ".join(kind if kind in "SG#" else ARROWS[result["q"][r, c].argmax()] if (r, c) in result["route"]
                              else "." for c, kind in enumerate(line)))
    print(f"Route of the robot: {result['steps']} steps, goal reached: {result['reached']}")
    print(f"Shortest route: {world.shortest()} steps")
    print(f"The robot finds the goal from {result['from_cells']:.0f} % of the cells")


if __name__ == "__main__":
    measure() if "measure" in sys.argv else demo()