from __future__ import annotations

import logging
from collections.abc import Callable

from ..concurrency.runner import SimulationRunner, WorkerSpec
from ..core.resource_manager import ResourceManager

logger = logging.getLogger("deadlock_simulator")
ManagerCallback = Callable[[ResourceManager], None]


def run_safe(
    timeout: float = 8.0,
    check_interval: float = 0.25,
    on_manager_created: ManagerCallback | None = None,
) -> tuple[int, dict[str, int]]:
    logger.info("=== SCENARIO: SAFE (NO DEADLOCK) ===")
    rm = ResourceManager({"R1": 1, "R2": 1, "R3": 1})
    if on_manager_created is not None:
        on_manager_created(rm)
    specs = [
        WorkerSpec("P1", ["R1", "R2"], hold_delay=0.5, timeout=timeout),
        WorkerSpec("P2", ["R2", "R3"], hold_delay=0.5, timeout=timeout),
    ]
    runner = SimulationRunner(rm, use_detector=True, check_interval=check_interval)
    code = runner.run(specs)
    return code, runner.results


def run_deadlock(
    timeout: float = 8.0,
    check_interval: float = 0.25,
    on_manager_created: ManagerCallback | None = None,
) -> tuple[int, dict[str, int]]:
    logger.info("=== SCENARIO: DEADLOCK (2 PROCESSES + DFS RECOVERY) ===")
    rm = ResourceManager({"R1": 1, "R2": 1})
    if on_manager_created is not None:
        on_manager_created(rm)
    specs = [
        WorkerSpec("P1", ["R1", "R2"], hold_delay=0.8, timeout=timeout),
        WorkerSpec("P2", ["R2", "R1"], hold_delay=0.8, timeout=timeout),
    ]
    runner = SimulationRunner(rm, use_detector=True, check_interval=check_interval)
    code = runner.run(specs)
    return code, runner.results


def run_philosophers(
    n: int = 5,
    timeout: float = 10.0,
    check_interval: float = 0.25,
    on_manager_created: ManagerCallback | None = None,
) -> tuple[int, dict[str, int]]:
    logger.info(f"=== SCENARIO: DINING PHILOSOPHERS ({n} THREADS, DEADLOCK + RECOVERY) ===")
    forks = {f"Fork_{i}": 1 for i in range(1, n + 1)}
    fork_names = list(forks.keys())
    rm = ResourceManager(forks)
    if on_manager_created is not None:
        on_manager_created(rm)
    specs = [
        WorkerSpec(
            f"Philosopher_{i + 1}",
            [fork_names[i], fork_names[(i + 1) % n]],
            hold_delay=0.8,
            timeout=timeout,
        )
        for i in range(n)
    ]
    runner = SimulationRunner(rm, use_detector=True, check_interval=check_interval)
    code = runner.run(specs)
    return code, runner.results


def run_prevention(
    n: int = 5,
    timeout: float = 10.0,
    check_interval: float = 0.25,
    on_manager_created: ManagerCallback | None = None,
) -> tuple[int, dict[str, int]]:
    logger.info(f"=== SCENARIO: TOTAL ORDER PREVENTION ({n} PHILOSOPHERS, 0 DEADLOCKS) ===")
    forks = {f"Fork_{i}": 1 for i in range(1, n + 1)}
    fork_names = list(forks.keys())
    rm = ResourceManager(forks, enforce_total_order=True)
    if on_manager_created is not None:
        on_manager_created(rm)
    specs = [
        WorkerSpec(
            f"Philosopher_{i + 1}",
            [fork_names[i], fork_names[(i + 1) % n]],
            hold_delay=0.4,
            timeout=timeout,
        )
        for i in range(n)
    ]
    runner = SimulationRunner(rm, use_detector=True, check_interval=check_interval, use_total_order=True)
    code = runner.run(specs)
    logger.info(f"Task: PreventionSummary | Deadlocks detected: {rm.deadlocks_detected} | Code: {code}")
    return code, runner.results


def run_errors(
    timeout: float = 1.0,
    check_interval: float = 0.25,
    on_manager_created: ManagerCallback | None = None,
) -> tuple[int, dict[str, int]]:
    logger.info("=== SCENARIO: CONTROLLED ERRORS (MISSING RESOURCE + TIMEOUT) ===")
    rm = ResourceManager({"R1": 1})
    if on_manager_created is not None:
        on_manager_created(rm)
    specs = [
        WorkerSpec("P_MissingRes", ["R99"], hold_delay=0.2, timeout=timeout),
        WorkerSpec("P_SlowHolder", ["R1"], hold_delay=2.5, work_delay=0.2, timeout=5.0),
        WorkerSpec("P_Timeout", ["R1"], hold_delay=0.2, timeout=timeout),
    ]
    runner = SimulationRunner(rm, use_detector=False, check_interval=check_interval)
    code = runner.run(specs)
    return code, runner.results


def run_multi_instance(
    timeout: float = 8.0,
    check_interval: float = 0.25,
    on_manager_created: ManagerCallback | None = None,
) -> tuple[int, dict[str, int]]:
    """Show a harmless apparent cycle, then recover a real multi-instance deadlock."""
    logger.info("=== SCENARIO: MULTI-INSTANCE (APPARENT CYCLE + REAL DEADLOCK) ===")
    rm = ResourceManager({"R1": 2, "R2": 2})
    if on_manager_created is not None:
        on_manager_created(rm)

    logger.info(
        "Task: MultiInstance | Phase 1 | Deux détenteurs supplémentaires vont libérer "
        "les instances : le cycle apparent ne doit pas être signalé comme interblocage."
    )
    phase_one = SimulationRunner(rm, use_detector=True, check_interval=check_interval)
    code_one = phase_one.run([
        WorkerSpec("P1", ["R1", "R2"], hold_delay=0.35, work_delay=0.1, timeout=timeout),
        WorkerSpec("P2", ["R2", "R1"], hold_delay=0.35, work_delay=0.1, timeout=timeout),
        WorkerSpec("P3", ["R1"], hold_delay=1.6, work_delay=0.1, timeout=timeout),
        WorkerSpec("P4", ["R2"], hold_delay=1.6, work_delay=0.1, timeout=timeout),
    ])
    detected_after_apparent_cycle = rm.deadlocks_detected
    logger.info(
        "Task: MultiInstance | Phase 1 terminée | Interblocages détectés: "
        f"{detected_after_apparent_cycle} (attendu : 0)."
    )

    logger.info(
        "Task: MultiInstance | Phase 2 | Chaque processus prend les deux instances "
        "d'une ressource puis attend l'autre : un vrai interblocage doit être récupéré."
    )
    phase_two = SimulationRunner(rm, use_detector=True, check_interval=check_interval)
    code_two = phase_two.run([
        # Give both workers time to hold their two initial instances before
        # either can request the other resource; this keeps the intended
        # deadlock reproducible under ordinary thread scheduling.
        WorkerSpec("P5", ["R1", "R1", "R2"], hold_delay=0.8, work_delay=0.1, timeout=timeout),
        WorkerSpec("P6", ["R2", "R2", "R1"], hold_delay=0.8, work_delay=0.1, timeout=timeout),
    ])
    results = {**phase_one.results, **phase_two.results}
    return (code_one or code_two), results


SCENARIOS = {
    "safe": run_safe,
    "deadlock": run_deadlock,
    "philosophers": run_philosophers,
    "prevention": run_prevention,
    "errors": run_errors,
    "multi_instance": run_multi_instance,
}
