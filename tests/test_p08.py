"""Practical 8: the experiment files are complete and give the numbers of my report."""
from practicals.p08_netlogo import EXPERIMENTS, MET, runs, summary


def test_there_are_390_runs():
    assert sum(len(runs(name)) for name in EXPERIMENTS) == 390


def test_the_numbers_are_the_same_as_in_my_report():
    assert summary("Virus 1: size of the dose").iloc[0, 1] == 623.6
    assert summary("T cells 2: how much they turn")[MET].max() == 56.3