"""Tests du repli console lorsque le fichier de journal est indisponible."""

import logging
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from deadlock_simulator.logging_config import configure_logging


class LoggingConfigTests(unittest.TestCase):
    def test_unavailable_log_path_keeps_console_logging_active(self) -> None:
        logger = logging.getLogger("deadlock_simulator")
        previous_handlers = logger.handlers[:]
        previous_level = logger.level
        previous_propagate = logger.propagate

        def restore_logger() -> None:
            for handler in logger.handlers[:]:
                logger.removeHandler(handler)
                handler.close()
            for handler in previous_handlers:
                logger.addHandler(handler)
            logger.setLevel(previous_level)
            logger.propagate = previous_propagate

        self.addCleanup(restore_logger)
        with tempfile.TemporaryDirectory() as temp_dir:
            blocker = Path(temp_dir) / "file_not_directory"
            blocker.write_text("occupied", encoding="utf-8")
            invalid_log_path = blocker / "simulation.log"

            with patch.object(logger, "error") as log_error:
                configured = configure_logging(invalid_log_path)

            self.assertTrue(any(type(handler) is logging.StreamHandler for handler in configured.handlers))
            self.assertTrue(log_error.called)


if __name__ == "__main__":
    unittest.main()
