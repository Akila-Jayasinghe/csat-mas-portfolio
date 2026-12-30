"""Practical 8: read the experiment files of my NetLogo models (Assignment 01, unchanged)."""
from pathlib import Path

import pandas as pd

FOLDER = Path(__file__).resolve().parent.parent / "netlogo"
VIRUS, TCELLS = "virus-infection", "tcell-lymphnode"
HOURS, HEALTHY = "Hours until the end", "Healthy cells (%)"
MET, BOTH = "T cells that met a dendritic cell", "T cells that met both antigens"
NAMES = {"ticks": HOURS, "pct-healthy": HEALTHY, "nDCmeet": "Total contacts", "count tcells with [met-DC?]": MET,
         "count tcells with [nmetA > 0 and nmetB > 0]": BOTH}

# name -> (model, number of the experiment folder, what was changed, what to show, what I found)
EXPERIMENTS = {
    "Virus 1: size of the dose": (VIRUS, 1, ["PFU"], HOURS,
        "A 100 times larger dose destroyed the culture only 4.4 times faster."),
    "Virus 2: T cells and dose": (VIRUS, 2, ["PFU", "T-cells"], HEALTHY,
        "T cells always stopped the infection. In general, more T cells and a smaller dose saved more cells."),
    "Virus 3: antiviral drug": (VIRUS, 3, ["antiviral-start", "antiviral-factor"], HEALTHY,
        "An early and strong treatment protected the most cells."),
    "Virus 4: new cells without T cells": (VIRUS, 4, ["regen-rate"], HEALTHY,
        "New cells alone did not help, because the infected cells close the way to the free space."),
    "Virus 5: new cells with T cells": (VIRUS, 5, ["T-cells", "regen-rate"], HEALTHY,
        "Only T cells and new cells together brought the culture back to 100%."),
    "T cells 1: four ways of moving": (TCELLS, 1, ["movement-mode"], MET,
        "The way of moving changes how many different T cells meet a dendritic cell."),
    "T cells 2: how much they turn": (TCELLS, 2, ["turn-sd"], MET,
        "A little turning (30 degrees) gave the best search."),
    "T cells 3: following the signal": (TCELLS, 3, ["chemo-bias"], BOTH,
        "With a strong signal, every T cell was trapped at the first dendritic cell, so none met both antigens."),
}


def runs(name):
    """All the runs of one experiment. The first 6 lines of a BehaviorSpace file are not data."""
    model, number, *_ = EXPERIMENTS[name]
    file = next((FOLDER / model / "Experiments" / f"Experiment {number:02}").glob("*table.csv"))
    return pd.read_csv(file, skiprows=6).rename(columns=NAMES)


def summary(name):
    """The mean and the standard deviation for each setting."""
    _, _, changed, shown, _ = EXPERIMENTS[name]
    data = runs(name).groupby(changed)[shown].agg(["mean", "std", "count"]).reset_index()
    data["Setting"] = [", ".join(v if isinstance(v, str) else f"{c} {v:g}" for c, v in zip(changed, values))
                       for values in data[changed].itertuples(index=False)]
    data = data.rename(columns={"mean": shown, "std": "SD", "count": "Runs"})
    return data[["Setting", shown, "SD", "Runs"]].round(1)


if __name__ == "__main__":
    for name in EXPERIMENTS:
        print(f"\n{name}\n{summary(name).to_string(index=False)}")
    print("\nAll runs:", sum(len(runs(name)) for name in EXPERIMENTS))