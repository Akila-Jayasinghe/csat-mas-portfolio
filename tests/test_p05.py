"""Practical 5: checks for the hidden mood agent."""
import numpy as np
import pytest

from practicals.p05_mood import (
    CUSTOMER,
    EXAMPLES,
    ServiceDesk,
    beliefs,
    guess_one_event,
)


@pytest.mark.parametrize("tables", EXAMPLES.values(), ids=EXAMPLES.keys())
def test_every_table_row_adds_up_to_1(tables):
    for name in ["start", "transition", "emission"]:
        assert np.allclose(tables[name].sum(axis=-1), 1)


def test_the_belief_always_adds_up_to_1():
    assert np.allclose(beliefs(CUSTOMER, [0, 1, 1, 2, 0]).sum(axis=1), 1)


def test_the_first_step_is_the_same_as_bayes_rule_by_hand():
    # Purchase: Happy 0.5 x 0.7 = 0.35, Neutral 0.3 x 0.3 = 0.09, Unhappy 0.2 x 0.1 = 0.02, sum 0.46
    assert np.allclose(beliefs(CUSTOMER, [0])[0], [0.35 / 0.46, 0.09 / 0.46, 0.02 / 0.46])


def test_history_can_change_the_answer():
    # One silence alone looks neutral or happy. After two complaints it looks different.
    alone, after_complaints = beliefs(CUSTOMER, [2])[-1], beliefs(CUSTOMER, [1, 1, 2])[-1]
    assert after_complaints[2] > alone[2]
    assert guess_one_event(CUSTOMER, [1, 1, 2])[-1] == guess_one_event(CUSTOMER, [2])[0]


def test_the_service_agent_reduces_the_unhappy_time():
    without = np.mean([ServiceDesk(active=False, seed=s).run().risk_time() for s in range(10)])
    with_agent = np.mean([ServiceDesk(active=True, seed=s).run().risk_time() for s in range(10)])
    assert with_agent < without