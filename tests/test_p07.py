"""Practical 7: checks for the supply chain."""
import pytest

from practicals.p07_supply import (
    PRODUCTS,
    LabRule,
    OrderUpTo,
    ReorderPoint,
    SupplyChain,
    train,
)


@pytest.mark.parametrize("rule", [LabRule(), OrderUpTo(14), ReorderPoint(8, 16)], ids=lambda r: r.name)
def test_goods_are_never_created_or_lost(rule):
    chain = SupplyChain(rule, delivery_days=3).run(150)
    shop, distributor = chain.retailer, chain.distributor
    sold = sum(shop.demand) - shop.owed
    on_the_way = sum(m.quantity for m in chain.travelling if m.kind == "delivery")
    assert 8 + 20 + chain.made == sold + shop.stock + distributor.stock + on_the_way


def test_a_delivery_needs_the_right_number_of_days():
    chain = SupplyChain(OrderUpTo(14), delivery_days=3).run(50)
    assert all(m.arrives == m.day + 3 for m in chain.log if m.kind == "delivery")


def test_the_learning_agent_beats_the_rule_of_the_lab():
    agent, _ = train(PRODUCTS["Rice packs"], rounds=200)
    learned = SupplyChain(agent, seed=5).run().report()["Profit per day"]
    assert learned > SupplyChain(LabRule(), seed=5).run().report()["Profit per day"]