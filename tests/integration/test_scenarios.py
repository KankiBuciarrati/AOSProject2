"""Tests d'intégration des scénarios publiés par le catalogue."""

import unittest

from deadlock_simulator.scenarios.catalog import run_deadlock, run_safe


class ScenarioIntegrationTests(unittest.TestCase):
    def test_safe_scenario_completes_workers_successfully(self) -> None:
        code, results = run_safe(timeout=3.0, check_interval=0.05)

        self.assertEqual(code, 0)
        self.assertEqual(results, {"P1": 0, "P2": 0})

    def test_deadlock_scenario_selects_a_victim_and_finishes(self) -> None:
        code, results = run_deadlock(timeout=3.0, check_interval=0.05)

        self.assertEqual(code, 0)
        self.assertEqual(sorted(results.values()), [0, 4])


if __name__ == "__main__":
    unittest.main()
