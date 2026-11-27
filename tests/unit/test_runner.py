"""Tests du runner de threads, des erreurs et de l'arrêt coopératif."""

import threading
import time
import unittest
from unittest.mock import patch

from deadlock_simulator.concurrency.runner import SimulationRunner, WorkerSpec
from deadlock_simulator.core.recovery import verify_release
from deadlock_simulator.core.resource_manager import ResourceManager


class RunnerTests(unittest.TestCase):
    def test_invalid_resource_is_recorded_as_worker_error(self) -> None:
        manager = ResourceManager({"R1": 1})
        runner = SimulationRunner(manager, use_detector=False)

        code = runner.run([WorkerSpec("P1", ["R_missing"], hold_delay=0, work_delay=0)])

        self.assertEqual(code, 0)
        self.assertEqual(runner.results, {"P1": 2})
        self.assertTrue(verify_release("P1", manager.allocations))

    def test_worker_spec_rejects_invalid_delay_and_timeout(self) -> None:
        with self.assertRaises(ValueError):
            WorkerSpec("P1", ["R1"], hold_delay=-0.1)
        with self.assertRaises(ValueError):
            WorkerSpec("P1", ["R1"], timeout=float("nan"))

    def test_unexpected_worker_error_is_reported(self) -> None:
        manager = ResourceManager({"R1": 1})
        runner = SimulationRunner(manager, use_detector=False)
        with patch.object(manager, "request", side_effect=OSError("simulated worker failure")):
            result = runner.run([WorkerSpec("P1", ["R1"], hold_delay=0, work_delay=0)])

        self.assertEqual(result, 1)
        self.assertEqual(runner.results, {"P1": 1})
        self.assertTrue(verify_release("P1", manager.allocations))

    def test_wait_timeout_is_recorded_for_worker(self) -> None:
        manager = ResourceManager({"R1": 1})
        runner = SimulationRunner(manager, use_detector=False)
        code = runner.run([
            WorkerSpec("P1", ["R1"], hold_delay=0.1, work_delay=0, timeout=1),
            WorkerSpec("P2", ["R1"], hold_delay=0, work_delay=0, timeout=0.02),
        ])

        self.assertEqual(code, 0)
        self.assertEqual(sorted(runner.results.values()), [0, 3])
        self.assertFalse(manager.wait_queues["R1"])
        self.assertEqual(manager.available["R1"], 1)

    def test_worker_thread_start_failure_stops_and_joins_started_workers(self) -> None:
        manager = ResourceManager({"R1": 1})
        runner = SimulationRunner(manager, use_detector=False)
        real_start = threading.Thread.start

        def fail_second_worker(thread: threading.Thread, *args: object, **kwargs: object) -> None:
            if thread.name == "P2":
                raise RuntimeError("simulated thread start failure")
            real_start(thread, *args, **kwargs)

        with patch.object(threading.Thread, "start", fail_second_worker):
            result = runner.run([
                WorkerSpec("P1", ["R1"], hold_delay=10, work_delay=0),
                WorkerSpec("P2", [], hold_delay=0, work_delay=0),
            ])

        self.assertEqual(result, 1)
        self.assertEqual(manager.available, {"R1": 1})
        self.assertEqual(manager.allocations, {})
        self.assertEqual(runner.results.get("P1"), 130)

    def test_detector_thread_start_failure_returns_error(self) -> None:
        manager = ResourceManager({"R1": 1})
        runner = SimulationRunner(manager, use_detector=True)
        with patch.object(threading.Thread, "start", side_effect=RuntimeError("simulated start failure")):
            result = runner.run([WorkerSpec("P1", [], hold_delay=0, work_delay=0)])

        self.assertEqual(result, 1)
        self.assertEqual(runner.results, {})

    def test_keyboard_interrupt_requests_shutdown_and_waits_for_cleanup(self) -> None:
        manager = ResourceManager({"R1": 1})
        runner = SimulationRunner(manager, use_detector=False)
        real_join = threading.Thread.join
        interrupted = False

        def interrupt_main_join(thread: threading.Thread, *args: object, **kwargs: object) -> None:
            nonlocal interrupted
            if thread.name == "P1" and threading.current_thread() is threading.main_thread() and not interrupted:
                deadline = time.monotonic() + 1.0
                while not manager.allocations.get("P1") and time.monotonic() < deadline:
                    time.sleep(0.005)
                interrupted = True
                raise KeyboardInterrupt
            real_join(thread, *args, **kwargs)

        with patch.object(threading.Thread, "join", interrupt_main_join):
            result = runner.run([WorkerSpec("P1", ["R1"], hold_delay=10, work_delay=0)])

        self.assertEqual(result, 130)
        self.assertEqual(runner.results, {"P1": 130})
        self.assertEqual(manager.available, {"R1": 1})
        self.assertEqual(manager.allocations, {})


if __name__ == "__main__":
    unittest.main()
