"""Tests du mécanisme explicite de suivi des gestionnaires par scénario."""

import unittest
from unittest.mock import MagicMock, patch

from deadlock_simulator.scenarios import catalog


class ScenarioCallbackTests(unittest.TestCase):
    def test_each_scenario_reports_its_resource_manager(self) -> None:
        scenarios = [
            catalog.run_safe,
            catalog.run_deadlock,
            catalog.run_philosophers,
            catalog.run_prevention,
            catalog.run_errors,
        ]
        for scenario in scenarios:
            with self.subTest(scenario=scenario.__name__):
                manager = MagicMock()
                notify = MagicMock()
                runner = MagicMock()
                runner.run.return_value = 0
                runner.results = {"P1": 0}

                with (
                    patch.object(catalog, "ResourceManager", return_value=manager),
                    patch.object(catalog, "SimulationRunner", return_value=runner),
                ):
                    result = scenario(on_manager_created=notify)

                notify.assert_called_once_with(manager)
                self.assertEqual(result, (0, {"P1": 0}))


if __name__ == "__main__":
    unittest.main()
