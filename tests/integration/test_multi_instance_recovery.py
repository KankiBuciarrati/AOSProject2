"""Concurrent integration coverage for multi-instance deadlock recovery."""

import threading
import time
import unittest

from deadlock_simulator.core.resource_manager import ResourceManager
from deadlock_simulator.domain.models import DeadlockVictimError


class MultiInstanceRecoveryIntegrationTests(unittest.TestCase):
    def test_concurrent_deadlock_selects_victim_and_releases_all_instances(self) -> None:
        manager = ResourceManager({"R1": 2, "R2": 2})
        rendezvous = threading.Barrier(2)
        outcomes: dict[str, int] = {}
        outcome_lock = threading.Lock()

        def worker(pid: str, held_resource: str, requested_resource: str) -> None:
            held: list[str] = []
            exit_code = 0
            try:
                manager.register_process(pid)
                manager.request(pid, held_resource, timeout=3)
                held.append(held_resource)
                manager.request(pid, held_resource, timeout=3)
                held.append(held_resource)
                rendezvous.wait(timeout=2)
                manager.request(pid, requested_resource, timeout=3)
                held.append(requested_resource)
            except DeadlockVictimError:
                exit_code = 4
            except Exception:
                exit_code = 1
            finally:
                while held:
                    manager.release(pid, held.pop())
                manager.mark_terminated(pid, exit_code)
                with outcome_lock:
                    outcomes[pid] = exit_code

        workers = [
            threading.Thread(target=worker, args=("P1", "R1", "R2")),
            threading.Thread(target=worker, args=("P2", "R2", "R1")),
        ]
        for thread in workers:
            thread.start()

        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            with manager.lock:
                both_waiting = all(manager.wait_queues[res] for res in ("R1", "R2"))
            if both_waiting:
                break
            time.sleep(0.005)
        else:
            manager.trigger_shutdown()
            self.fail("Workers did not reach both resource wait queues in time.")

        blocked = manager.detect_and_recover()
        for thread in workers:
            thread.join(timeout=3)
        if any(thread.is_alive() for thread in workers):
            manager.trigger_shutdown()
            self.fail("Workers did not finish after deadlock recovery.")

        self.assertEqual(len(blocked or []), 2)
        self.assertEqual(sorted(outcomes.values()), [0, 4])
        self.assertEqual(manager.available, manager.capacity)
        self.assertEqual(manager.allocations, {})
        self.assertEqual(manager.deadlocks_detected, 1)


if __name__ == "__main__":
    unittest.main()
