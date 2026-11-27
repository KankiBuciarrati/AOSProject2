"""Tests unitaires du détecteur DFS de cycles."""

from collections import deque
import unittest

from deadlock_simulator.core.detector import detect_cycle
from deadlock_simulator.core.detector import find_deadlocked_processes


class DetectorTests(unittest.TestCase):
    def test_acyclic_graph_has_no_cycle(self) -> None:
        cycle, elapsed_ms = detect_cycle({"P1": {"P2"}, "P2": {"P3"}, "P3": set()})

        self.assertIsNone(cycle)
        self.assertGreaterEqual(elapsed_ms, 0)

    def test_cycle_contains_expected_processes(self) -> None:
        cycle, _ = detect_cycle({"P1": {"P2"}, "P2": {"P3"}, "P3": {"P1"}})

        self.assertIsNotNone(cycle)
        self.assertEqual(set(cycle or []), {"P1", "P2", "P3"})

    def test_multi_instance_reduction_avoids_false_positive_cycle(self) -> None:
        available = {"R1": 0, "R2": 0}
        allocations = {
            "P1": {"R1": 1},
            "P2": {"R2": 1},
            "P3": {"R1": 1},
            "P4": {"R2": 1},
        }
        queues = {"R1": deque(["P2"]), "R2": deque(["P1"])}

        blocked, _ = find_deadlocked_processes(available, allocations, queues)

        self.assertEqual(blocked, [])

    def test_multi_instance_reduction_finds_unresolvable_waiters(self) -> None:
        available = {"R1": 0, "R2": 0}
        allocations = {"P1": {"R1": 2}, "P2": {"R2": 2}}
        queues = {"R1": deque(["P2"]), "R2": deque(["P1"])}

        blocked, _ = find_deadlocked_processes(available, allocations, queues)

        self.assertEqual(blocked, ["P1", "P2"])


if __name__ == "__main__":
    unittest.main()
