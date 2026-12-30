"""Page for practical 8: my NetLogo models from Assignment 01."""
import streamlit as st

from app_pages.common import REPO, bar_chart, table
from practicals.p08_netlogo import EXPERIMENTS, FOLDER, runs, summary

VIDEOS = "https://drive.google.com/drive/folders/1lIL_FCuVs31TegAs_nSsZJXDt8Mknrdv?usp=sharing"

st.caption("Practical 8")
st.title("NetLogo models")
st.write("This was my Assignment 01, and it is included without changes. Many small agents follow simple rules, "
         "and a pattern appears in the whole system. NetLogo cannot run on this website, so this page shows the "
         "results of my experiments.")
a, b, c = st.columns(3)
a.link_button("Watch the videos", VIDEOS, width="stretch")
b.link_button("Open the models on GitHub", f"{REPO}/tree/main/netlogo", width="stretch")
report = next(FOLDER.glob("Submission*.pdf"), None)
if report:
    c.download_button("Download the report", report.read_bytes(), "NetLogo report.pdf", width="stretch")

left, right = st.columns(2)
with left.container(border=True, height="stretch"):
    st.markdown("**Virus infection (2D)**\n\nA virus spreads in a cell culture. T cells, a drug and new cells change the result.")
with right.container(border=True, height="stretch"):
    st.markdown("**T cells in a lymph node (3D)**\n\nT cells search for dendritic cells with four ways of moving.")

st.subheader("Experiments")
st.write(f"I ran 8 experiments with {sum(len(runs(name)) for name in EXPERIMENTS)} runs.")
name = st.selectbox("Experiment", list(EXPERIMENTS))
data = summary(name)
shown, finding = EXPERIMENTS[name][3:]
st.success(finding)
bar_chart(data, "Setting", shown, f"{shown} (mean of the runs)")
table(data)