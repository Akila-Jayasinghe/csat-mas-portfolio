"""Practical 4: checks for the allergy-safe kitchen."""
from practicals.p04_kitchen import (
    DISHES,
    LETTERS,
    MY_ANSWERS,
    KitchenModel,
    decisions,
    explain,
    is_proved,
    reason,
)

KNOWLEDGE = reason(DISHES)          # run the reasoner once for all the tests


def test_all_my_paper_answers_match():
    assert decisions(KNOWLEDGE) == [LETTERS[letter] for letter in MY_ANSWERS]


def test_a_dish_with_peanuts_is_never_sent_to_a_customer_with_a_nut_allergy():
    customer = KitchenModel([("Ishan", "Chicken satay", ["No nuts"])], KNOWLEDGE).run().customers[0]
    assert customer.decision == "Refuse"
    assert "Peanut" in explain(KNOWLEDGE["Chicken satay"], "No nuts")


def test_an_open_recipe_cannot_prove_vegetarian():
    lab_style = reason({"Margherita pizza": DISHES["Margherita pizza"]}, closed=False)
    assert not is_proved(lab_style["Margherita pizza"], "Vegetarian")
    assert is_proved(KNOWLEDGE["Margherita pizza"], "Vegetarian")