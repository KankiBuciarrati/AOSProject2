"""Tests du gestionnaire de ressources et de ses invariants."""

import unittest

from deadlock_simulator.core.resource_manager import ResourceManager
from deadlock_simulator.domain.models import Resource, ResourceNotFoundError


class ResourceManagerTests(unittest.TestCase):
    def test_capacity_and_release_are_preserved(self) -> None:
        manager = ResourceManager({"R1": 2})
        manager.request("P1", "R1")
        manager.request("P2", "R1")

        self.assertEqual(manager.available["R1"], 0)
        manager.release("P1", "R1")
        manager.release("P2", "R1")
        self.assertEqual(manager.available["R1"], manager.capacity["R1"])

    def test_unknown_resource_is_reported(self) -> None:
        manager = ResourceManager({"R1": 1})
        with self.assertRaises(ResourceNotFoundError):
            manager.request("P1", "missing")

    def test_invalid_timeout_and_double_release_are_rejected(self) -> None:
        manager = ResourceManager({"R1": 1})
        with self.assertRaises(ValueError):
            manager.request("P1", "R1", timeout=0)
        with self.assertRaises(ValueError):
            manager.release("P1", "R1")

    def test_non_finite_timeout_is_rejected(self) -> None:
        manager = ResourceManager({"R1": 1})
        for timeout in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(timeout=timeout), self.assertRaises(ValueError):
                manager.request("P1", "R1", timeout=timeout)

    def test_capacity_must_be_a_positive_integer(self) -> None:
        for capacity in (0, -1, 1.5, True):
            with self.subTest(capacity=capacity), self.assertRaises(ValueError):
                ResourceManager({"R1": capacity})
        with self.assertRaises(ValueError):
            Resource("R1", capacity=1.5)

    def test_duplicate_resource_ids_and_process_registration_are_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "unique"):
            ResourceManager([Resource("R1"), Resource("R1")])

        manager = ResourceManager({"R1": 1})
        manager.register_process("P1")
        with self.assertRaisesRegex(ValueError, "already registered"):
            manager.register_process("P1")


if __name__ == "__main__":
    unittest.main()
