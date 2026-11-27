"""Tests de construction du graphe d'attente processus vers processus."""

import unittest
from collections import deque

from deadlock_simulator.core.wait_for_graph import build_wait_for_graph


class WaitForGraphTests(unittest.TestCase):
    def test_waiter_points_to_current_resource_holder(self) -> None:
        allocations = {"P1": {"R1": 1}, "P3": {"R2": 1}}
        queues = {"R1": deque(["P2"]), "R2": deque()}

        self.assertEqual(build_wait_for_graph(allocations, queues), {"P2": {"P1"}})

    def test_self_dependency_is_omitted(self) -> None:
        allocations = {"P1": {"R1": 1}}
        queues = {"R1": deque(["P1"])}

        self.assertEqual(build_wait_for_graph(allocations, queues), {})


if __name__ == "__main__":
    unittest.main()
