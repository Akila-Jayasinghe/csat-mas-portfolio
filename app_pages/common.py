"""Small helpers that every practical page uses."""
import json
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
REPO = "https://github.com/Akila-Jayasinghe/csat-mas-portfolio"


def start_page(number, title, purpose, module):
    """Write the page header and return the four tabs."""
    st.caption(f"Practical {number}")
    st.title(title)
    st.write(purpose)
    st.link_button("View the code on GitHub", f"{REPO}/blob/main/practicals/{module}.py")
    return st.tabs(["Try it", "Lab version", "Results", "How it works"])


def lab_tab(folder, aim, findings):
    """The Lab version tab: what the lab does, what I found, and my screenshots."""
    st.write(aim)
    st.markdown("**What I found when I ran it**")
    st.markdown("\n".join(f"- {text}" for text in findings))
    for file, caption in [("lab_output.png", "Output of the lab version"), ("lab_code.png", "Code of the lab version")]:
        picture = ROOT / "screenshots" / folder / file
        if picture.exists():
            st.image(str(picture), caption=caption)


def load_results(name):
    """Read results/<name>.json, or stop the tab with a message if it is missing."""
    file = ROOT / "results" / f"{name}.json"
    if not file.exists():
        st.info("No results yet. Run the measure command for this practical first.")
        return None
    return json.loads(file.read_text(encoding="utf-8"))


def table(rows):
    """Show a list of dictionaries, or a DataFrame, as a table."""
    height = "content" if len(rows) <= 15 else "auto"       # long tables get a scroll bar
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", height=height)


def diagram(code, description):
    """Draw a Mermaid diagram. The description is for people who cannot see it."""
    st.mermaid_chart(code, alt=description)


def bar_chart(data, label, value, title):
    """Horizontal bars with the number written at the end of each bar."""
    data = pd.DataFrame(data)[[label, value]].iloc[::-1].round(1)
    st.markdown(f"**{title}**")
    st.echarts_chart({
        "dataset": {"source": data},
        "tooltip": {},
        "grid": {"left": 10, "right": 60, "top": 10, "bottom": 20, "containLabel": True},
        "xAxis": {"type": "value"},
        "yAxis": {"type": "category"},
        "series": [{"type": "bar", "barMaxWidth": 24, "encode": {"x": value, "y": label},
                    "label": {"show": True, "position": "right"}}],
    }, alt=title, height=60 + 50 * len(data))


def line_chart(data, x, lines, title, x_title="", y_title=""):
    """One or more lines over time."""
    data = pd.DataFrame(data)[[x, *lines]].round(3)
    st.markdown(f"**{title}**")
    st.echarts_chart({
        "dataset": {"source": data},
        "tooltip": {"trigger": "axis"},
        "legend": {"top": 0, "show": len(lines) > 1},
        "grid": {"left": 40, "right": 20, "top": 45, "bottom": 40, "containLabel": True},
        "xAxis": {"type": "category", "name": x_title, "nameLocation": "middle", "nameGap": 28},
        "yAxis": {"type": "value", "name": y_title, "scale": True},
        "series": [{"type": "line", "name": name, "showSymbol": False, "encode": {"x": x, "y": name}}
                   for name in lines],
    }, alt=title, height=320)