"""Tests des callbacks GUI sans créer de fenêtre native."""

import unittest
import os
from pathlib import Path
import tempfile
from unittest.mock import MagicMock, patch

from deadlock_simulator.core.resource_manager import ResourceManager
from deadlock_simulator.gui import BasicDeadlockGUI, _latest_benchmark_csv


class GUITests(unittest.TestCase):
    def test_gui_initialization_does_not_patch_resource_manager_globally(self) -> None:
        original_init = ResourceManager.__init__
        root = MagicMock()
        with (
            patch.object(BasicDeadlockGUI, "_build_ui"),
            patch.object(BasicDeadlockGUI, "_setup_logging"),
            patch.object(BasicDeadlockGUI, "_poll_state"),
        ):
            BasicDeadlockGUI(root)

        self.assertIs(ResourceManager.__init__, original_init)
        root.protocol.assert_called_once()

    def test_manager_is_stopped_if_stop_was_requested_before_capture(self) -> None:
        gui = object.__new__(BasicDeadlockGUI)
        gui._stop_requested = True
        gui._close_requested = False
        manager = MagicMock()

        gui._set_active_manager(manager)

        self.assertIs(gui.active_rm, manager)
        manager.trigger_shutdown.assert_called_once_with()

    def test_latest_run_csv_is_preferred_to_legacy_results(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            results_dir = Path(temp_dir)
            old = results_dir / "simulation_old_raw.csv"
            new = results_dir / "simulation_new_raw.csv"
            legacy = results_dir / "experimental_data.csv"
            for path in (old, new, legacy):
                path.write_text("header\n", encoding="utf-8")
            os.utime(old, (100, 100))
            os.utime(new, (200, 200))
            os.utime(legacy, (300, 300))

            self.assertEqual(_latest_benchmark_csv(results_dir), new)

    def test_no_benchmark_csv_returns_none(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            self.assertIsNone(_latest_benchmark_csv(Path(temp_dir)))

    def test_legacy_csv_is_used_when_there_are_no_run_files(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            legacy = Path(temp_dir) / "experimental_data.csv"
            legacy.write_text("header\n", encoding="utf-8")

            self.assertEqual(_latest_benchmark_csv(legacy.parent), legacy)


if __name__ == "__main__":
    unittest.main()
