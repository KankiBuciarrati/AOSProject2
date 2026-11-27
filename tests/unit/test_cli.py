"""Tests des entrées invalides et des échecs de scénario dans le CLI."""

import unittest
from unittest.mock import MagicMock, patch

from deadlock_simulator import cli


class CLITests(unittest.TestCase):
    def test_non_finite_timeout_is_rejected(self) -> None:
        with patch.object(cli, "configure_logging", return_value=MagicMock()):
            result = cli.main(["--timeout", "nan"])

        self.assertEqual(result, 2)

    def test_non_finite_detector_interval_is_rejected(self) -> None:
        with patch.object(cli, "configure_logging", return_value=MagicMock()):
            result = cli.main(["--check-interval", "inf"])

        self.assertEqual(result, 2)

    def test_unknown_scenario_is_rejected(self) -> None:
        with patch.object(cli, "configure_logging", return_value=MagicMock()):
            result = cli.main(["--scenario", "unknown"])

        self.assertEqual(result, 2)

    def test_unexpected_scenario_failure_returns_error_code(self) -> None:
        def fail(**kwargs: object) -> tuple[int, dict[str, int]]:
            raise OSError("simulated scenario failure")

        with (
            patch.object(cli, "configure_logging", return_value=MagicMock()),
            patch.dict(cli.SCENARIOS, {"broken": fail}),
        ):
            result = cli.main(["--scenario", "broken"])

        self.assertEqual(result, 1)

    def test_cli_uses_scenario_default_timeout_when_option_is_omitted(self) -> None:
        captured: dict[str, object] = {}

        def capture(**kwargs: object) -> tuple[int, dict[str, int]]:
            captured.update(kwargs)
            return 0, {}

        with (
            patch.object(cli, "configure_logging", return_value=MagicMock()),
            patch.dict(cli.SCENARIOS, {"capture": capture}),
        ):
            result = cli.main(["--scenario", "capture"])

        self.assertEqual(result, 0)
        self.assertEqual(captured, {"check_interval": 0.25})


if __name__ == "__main__":
    unittest.main()
