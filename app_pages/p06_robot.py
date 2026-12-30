"""Page for practical 6: warehouse robot."""
import pandas as pd
import streamlit as st

from app_pages.common import (
    bar_chart,
    diagram,
    lab_tab,
    line_chart,
    load_results,
    start_page,
    table,
)
from practicals.p06_robot import ARROWS, LAB, MAPS, Warehouse, train

try_it, lab, results, works = start_page(
    6, "Warehouse robot",
    "A robot must learn the shortest way to the goal by trial and error, on a map that you can change.", "p06_robot")


@st.cache_data(show_spinner=False)
def learn(rows, method, trips, seed):
    bar = st.progress(0.0, "The robot is learning")
    result = train(list(rows), trips, seed, progress=lambda part: bar.progress(part, "The robot is learning"),
                   **(LAB if method == "Lab method" else {}))
    bar.empty()
    return result


def draw(world, result):
    """The map as a picture. Orange cells are the route. Arrows show the best known move."""
    boxes, size = [], 50
    for r in range(world.height):
        for c in range(world.width):
            kind = world.rows[r][c]
            fill = {"#": "#5b6675", "S": "#cce3fd", "G": "#7bdcb5"}.get(kind, "#eef2f7")
            if kind == "." and (r, c) in result["route"]:
                fill = "#ffd0a8"
            text = {"#": "", "G": "G"}.get(kind, ARROWS[result["q"][r, c].argmax()])
            boxes.append(f'<rect x="{c * size + 2}" y="{r * size + 2}" width="{size - 4}" height="{size - 4}" rx="6" '
                         f'fill="{fill}"/><text x="{c * size + 25}" y="{r * size + 32}" text-anchor="middle" '
                         f'font-size="20" font-family="sans-serif" fill="#1b2430">{text}</text>')
    st.image(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {world.width * size} {world.height * size}" '
             f'width="{world.width * size}" height="{world.height * size}">{"".join(boxes)}</svg>')


with try_it:
    left, right = st.columns(2)
    with left:
        name = st.selectbox("Map", list(MAPS), index=1)
        width = len(MAPS[name][0])
        st.caption("Click a cell to change it: **S** start, **G** goal, **#** shelf, **.** floor.")
        grid = st.data_editor(
            pd.DataFrame([list(row) for row in MAPS[name]], columns=[str(i + 1) for i in range(width)]),
            hide_index=True, key=name, width="stretch",
            column_config={str(i + 1): st.column_config.SelectboxColumn(options=[".", "#", "S", "G"], required=True)
                           for i in range(width)})
        method = st.segmented_control("Learning method", ["Full DQN", "Lab method"], default="Full DQN", required=True)
        a, b = st.columns(2)
        trips = a.slider("Training trips", 100, 600, 400, 50)
        seed = b.number_input("Random number", 0, 99, 0)
    rows = ["".join(row) for row in grid.to_numpy()]
    text = "".join(rows)
    result = None
    with right:
        if text.count("S") != 1 or text.count("G") != 1:
            st.error("The map needs exactly one S and one G.")
        elif Warehouse(rows).shortest() is None:
            st.error("The goal cannot be reached. Remove a shelf.")
        else:
            world = Warehouse(rows)
            result = learn(tuple(rows), method, trips, seed)
            a, b, c = st.columns(3)
            a.metric("Robot (steps)", result["steps"] if result["reached"] else "Failed", border=True)
            b.metric("Shortest", world.shortest(), border=True, help="Found with breadth-first search.")
            c.metric("From cells", f"{result['from_cells']:.0f}%", border=True,
                     help="From how many floor cells does the robot find the goal?")
            draw(world, result)
            st.caption("Orange is the route. Each arrow is the best move that the robot knows for this cell.")
    if result:
        average = pd.Series(result["rewards"]).rolling(20, min_periods=1).mean()
        line_chart({"Trip": range(1, len(average) + 1), "Reward": average}, "Trip", ["Reward"],
                   "Reward of each training trip (average of 20 trips)", "Training trip", "Reward")

with lab:
    lab_tab("p06", "A Keras network learns to cross a 5 x 5 grid with three obstacles.", [
        "It works. After 500 episodes the agent reaches the goal in 8 steps, which is the shortest route.",
        "The replay memory is created, but it is never used. At the end it had 0 items.",
        "There is no target network, and the future reward is still added after the goal or a crash.",
        "Every trip starts in the same corner, so the agent does not learn the other cells well.",
        "Training is very slow, because the big library is called for every single step.",
    ])

with results:
    data = load_results("p06")
    if data:
        pick = st.segmented_control("Map measured", list(MAPS), default="Aisles (8 x 8)", required=True)
        rows = data["maps"][pick]["rows"]
        st.write(f"I trained each version {data['trainings']} times with {data['trips']} trips. The shortest route has "
                 f"{data['maps'][pick]['shortest']} steps. Each version adds one part to the version above it.")
        left, right = st.columns(2)
        with left:
            bar_chart(rows, "Version", "Found the shortest route",
                      f"Trainings that found the shortest route (of {data['trainings']})")
        with right:
            bar_chart(rows, "Version", "Goal reached from (% of cells)", "Cells from which the robot finds the goal (%)")
        table(rows)

with works:
    diagram("""flowchart LR
    W[Warehouse] -->|cell and reward| M[(Replay memory)]
    M -->|32 mixed moves| N[Network]
    T[Target network] -->|stable targets| N
    N -->|copy, every 100 moves| T
    N -->|best move| W""", "The warehouse fills the memory, the network learns from it and chooses the next move")
    st.markdown("""
- **State:** the cell of the robot. **Action:** up, down, left or right.
- **Reward:** +10 for the goal, -10 for a shelf and -1 for each move, the same as in the lab.
- **Q-value:** how much total reward the robot expects after a move.
- **Replay memory:** old moves are used again in mixed order, so one trip does not delete what was learned before.
- **Target network:** a slower copy of the network, so the target does not move all the time.
- **Random start:** training trips begin in any floor cell, so the robot learns the whole map.

**Limits:** the robot learns one map at a time. For a small known map, breadth-first search is faster. Learning is
useful when nobody knows the map before.
""")