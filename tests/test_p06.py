"""Practical 6: checks for the warehouse robot."""
from practicals.p06_robot import MAPS, Warehouse, train


def test_rewards_are_the_same_as_in_the_lab():
    world = Warehouse(MAPS["Lab grid (5 x 5)"])
    assert world.move((0, 0), 3) == ((0, 1), -1, False)         # a normal move costs 1
    assert world.move((0, 1), 1) == ((1, 1), -10, True)         # a shelf ends the trip
    assert world.move((4, 3), 3) == ((4, 4), 10, True)          # the goal ends the trip
    assert world.move((0, 0), 0) == ((0, 0), -1, False)         # a wall: the robot stays


def test_the_shortest_route_of_the_lab_grid_has_8_steps():
    assert Warehouse(MAPS["Lab grid (5 x 5)"]).shortest() == 8


def test_a_goal_that_cannot_be_reached_is_found():
    assert Warehouse(["S#G"]).shortest() is None


def test_the_robot_learns_the_shortest_route():
    result = train(MAPS["Lab grid (5 x 5)"], seed=0)
    assert result["reached"] and result["steps"] == 8