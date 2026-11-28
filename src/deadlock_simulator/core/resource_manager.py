from __future__ import annotations

from collections import deque
import logging
import math
import threading
import time

from ..domain.models import (
    DeadlockVictimError,
    Process,
    ProcessState,
    Resource,
    ResourceNotFoundError,
    SimulationEvent,
)
from .detector import detect_cycle, find_deadlocked_processes
from .prevention import TotalOrderPolicy
from .recovery import select_victim, verify_release
from .wait_for_graph import build_wait_for_graph

logger = logging.getLogger("deadlock_simulator")


class ResourceManager:
    def __init__(
        self,
        resources: dict[str, int] | list[Resource],
        enforce_total_order: bool = False,
    ) -> None:
        if isinstance(resources, list):
            resource_ids = [resource.res_id for resource in resources]
            if any(not isinstance(res_id, str) or not res_id.strip() for res_id in resource_ids):
                raise ValueError("Resource IDs must be non-empty strings.")
            if len(resource_ids) != len(set(resource_ids)):
                raise ValueError("Resource IDs must be unique.")
            cap_map = {r.res_id: r.capacity for r in resources}
        else:
            cap_map = dict(resources)

        if not cap_map:
            raise ValueError("Resources must be non-empty with capacity >= 1.")
        if any(not isinstance(res_id, str) or not res_id.strip() for res_id in cap_map):
            raise ValueError("Resource IDs must be non-empty strings.")
        if any(
            isinstance(capacity, bool)
            or not isinstance(capacity, int)
            or capacity < 1
            for capacity in cap_map.values()
        ):
            raise ValueError("Resources must have integer capacity >= 1.")

        self.lock = threading.Lock()
        self.capacity: dict[str, int] = cap_map
        self.available: dict[str, int] = dict(cap_map)
        self.allocations: dict[str, dict[str, int]] = {}
        self.wait_queues: dict[str, deque[str]] = {r: deque() for r in cap_map}
        self.conditions: dict[str, threading.Condition] = {
            r: threading.Condition(self.lock) for r in cap_map
        }

        self.processes: dict[str, Process] = {}
        self.aborted: set[str] = set()
        self.events: list[SimulationEvent] = []
        self.shutdown_event = threading.Event()

        self.enforce_total_order = enforce_total_order
        self.order_policy = TotalOrderPolicy(list(cap_map.keys()))

        self.deadlocks_detected = 0
        self.last_detection_ms = 0.0
        self.last_recovery_ms = 0.0
        self.last_deadlock_snapshot: dict[str, object] | None = None
        self._recovery_started_at: dict[str, float] = {}

    def register_process(self, pid: str) -> None:
        with self.lock:
            if not isinstance(pid, str) or not pid.strip():
                raise ValueError("Process ID must be a non-empty string.")
            if pid in self.processes:
                raise ValueError(f"Process '{pid}' is already registered.")
            self.processes[pid] = Process(pid=pid, state=ProcessState.RUNNING)

    def mark_terminated(self, pid: str, exit_code: int) -> bool:
        with self.lock:
            if pid in self.processes:
                self.processes[pid].state = ProcessState.ZOMBIE
                self.processes[pid].exit_code = exit_code
            clean = verify_release(pid, self.allocations)
            recovery_started = self._recovery_started_at.pop(pid, None)
            if recovery_started is not None:
                self.last_recovery_ms = (time.perf_counter() - recovery_started) * 1000.0
            if not clean:
                logger.error(f"Task: Verification | {pid} terminated while still holding resources | Code: 1")
            return clean

    def request(self, pid: str, res_id: str, timeout: float = 5.0) -> None:
        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or not math.isfinite(timeout)
            or timeout <= 0
        ):
            raise ValueError(f"Timeout must be finite and positive, got {timeout}.")
        if not isinstance(pid, str) or not pid.strip():
            raise ValueError("Process ID must be a non-empty string.")
        if not isinstance(res_id, str) or not res_id.strip():
            raise ValueError("Resource ID must be a non-empty string.")

        with self.lock:
            if res_id not in self.capacity:
                raise ResourceNotFoundError(f"Resource '{res_id}' does not exist.")
            if pid in self.aborted:
                raise DeadlockVictimError(f"{pid} was selected as a deadlock victim.")

            if self.enforce_total_order:
                self.order_policy.validate_request(pid, res_id, self.allocations.get(pid, {}))

            logger.info(f"Task: Request | Start | {pid} requests {res_id}")
            self.events.append(SimulationEvent("request", pid, res_id))

            queue = self.wait_queues[res_id]
            queue.append(pid)
            deadline = time.monotonic() + timeout

            try:
                while not (self.available[res_id] > 0 and queue[0] == pid):
                    if pid in self.aborted:
                        raise DeadlockVictimError(f"{pid} aborted by deadlock recovery.")
                    if self.shutdown_event.is_set():
                        raise InterruptedError(f"Shutdown requested while {pid} waited for {res_id}.")

                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError(f"Timeout ({timeout}s) for {pid} waiting on {res_id}.")

                    if pid in self.processes:
                        self.processes[pid].state = ProcessState.SLEEPING
                    logger.warning(f"Task: Wait | {pid} state=S waiting for {res_id} (queue={list(queue)})")
                    self.conditions[res_id].wait(timeout=remaining)

                if pid in self.aborted:
                    raise DeadlockVictimError(f"{pid} aborted by deadlock recovery.")

                queue.popleft()
                self.available[res_id] -= 1
                self.allocations.setdefault(pid, {})
                self.allocations[pid][res_id] = self.allocations[pid].get(res_id, 0) + 1
                if pid in self.processes:
                    self.processes[pid].state = ProcessState.RUNNING

                self.events.append(SimulationEvent("allocate", pid, res_id))
                logger.info(
                    f"Task: Allocation | End | {pid} acquired {res_id} "
                    f"(available={self.available[res_id]}/{self.capacity[res_id]}) | Code: 0"
                )

                if self.available[res_id] > 0 and queue:
                    self.conditions[res_id].notify_all()
            except BaseException:
                if pid in queue:
                    queue.remove(pid)
                self.conditions[res_id].notify_all()
                raise

    def release(self, pid: str, res_id: str) -> None:
        with self.lock:
            held = self.allocations.get(pid, {}).get(res_id, 0)
            if held <= 0:
                raise ValueError(f"{pid} cannot release '{res_id}': not currently held.")

            self.allocations[pid][res_id] -= 1
            if self.allocations[pid][res_id] == 0:
                del self.allocations[pid][res_id]
            if not self.allocations[pid]:
                del self.allocations[pid]

            self.available[res_id] += 1
            self.events.append(SimulationEvent("release", pid, res_id))
            logger.info(
                f"Task: Release | End | {pid} released {res_id} "
                f"(available={self.available[res_id]}/{self.capacity[res_id]}) | Code: 0"
            )
            self.conditions[res_id].notify_all()

    def detect_and_recover(self) -> list[str] | None:
        with self.lock:
            if all(capacity == 1 for capacity in self.capacity.values()):
                wfg = build_wait_for_graph(self.allocations, self.wait_queues)
                deadlocked, elapsed_ms = detect_cycle(wfg)
                if deadlocked is None:
                    return None
                situation = "Cycle: " + " -> ".join(deadlocked + [deadlocked[0]])
            else:
                deadlocked, elapsed_ms = find_deadlocked_processes(
                    self.available,
                    self.allocations,
                    self.wait_queues,
                    self.aborted,
                )
                if not deadlocked:
                    return None
                situation = f"Blocked set: {', '.join(deadlocked)}"

            self.deadlocks_detected += 1
            self.last_detection_ms = elapsed_ms
            logger.critical(
                f"Task: DFSDetection | DEADLOCK DETECTED in {elapsed_ms:.4f} ms | {situation}"
            )

            victim = select_victim(deadlocked, self.allocations)
            self.aborted.add(victim)
            self._recovery_started_at[victim] = time.perf_counter()
            # Preserve the exact graph that caused this recovery. The dashboard
            # polls more slowly than the detector, so it may never observe the
            # short-lived waiting state directly.
            self.last_deadlock_snapshot = {
                "processes": [
                    {"id": pid, "state": process.state.value, "exit_code": process.exit_code,
                     "aborted": pid in self.aborted}
                    for pid, process in sorted(self.processes.items())
                ],
                "resources": [
                    {"id": rid, "capacity": self.capacity[rid], "available": available}
                    for rid, available in sorted(self.available.items())
                ],
                "allocations": [
                    {"process": pid, "resource": rid, "count": count}
                    for pid, holdings in self.allocations.items()
                    for rid, count in holdings.items()
                ],
                "waits": [
                    {"resource": rid, "queue": list(queue)}
                    for rid, queue in self.wait_queues.items() if queue
                ],
            }
            # Remove the victim from any wait queue immediately. The worker
            # still owns its allocated resources until its finally block runs,
            # but it must no longer participate as a waiter in later scans.
            for queue in self.wait_queues.values():
                if victim in queue:
                    queue.remove(victim)
            self.events.append(SimulationEvent("abort", victim, detail=situation))
            logger.critical(
                f"Task: Recovery | Victim selected: {victim} | Policy: Abort & Release | Code: 4"
            )

            for cond in self.conditions.values():
                cond.notify_all()

            return deadlocked

    def trigger_shutdown(self) -> None:
        self.shutdown_event.set()
        with self.lock:
            for cond in self.conditions.values():
                cond.notify_all()
