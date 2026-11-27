from __future__ import annotations

from collections import deque
import time


def detect_cycle(wfg: dict[str, set[str]]) -> tuple[list[str] | None, float]:
    """
    Run 3-color DFS on the Wait-For Graph.
    Returns (cycle_nodes_or_None, elapsed_ms).
    """
    t0 = time.perf_counter()
    # 0 = unvisited, 1 = visiting (on current stack), 2 = fully explored
    state: dict[str, int] = {}
    path: list[str] = []

    def dfs(node: str) -> list[str] | None:
        state[node] = 1
        path.append(node)
        for neighbor in sorted(wfg.get(node, ())):
            n_state = state.get(neighbor, 0)
            if n_state == 1:
                idx = path.index(neighbor)
                return path[idx:]
            if n_state == 0:
                cycle = dfs(neighbor)
                if cycle is not None:
                    return cycle
        path.pop()
        state[node] = 2
        return None

    for start in sorted(wfg.keys()):
        if state.get(start, 0) == 0:
            found = dfs(start)
            if found is not None:
                return found, (time.perf_counter() - t0) * 1000.0

    return None, (time.perf_counter() - t0) * 1000.0


def find_deadlocked_processes(
    available: dict[str, int],
    allocations: dict[str, dict[str, int]],
    wait_queues: dict[str, deque[str]],
    aborted: set[str] | None = None,
) -> tuple[list[str], float]:
    """Detect blocked processes when resources may have multiple instances.

    The reduction treats a non-waiting process as able to finish and release
    its allocations. A waiting process can finish when its FIFO queue head can
    obtain its one pending instance from the simulated available vector. It
    then releases its current allocations, matching the detector's usual
    assumption that a process completes after its outstanding request clears.
    """
    started = time.perf_counter()
    aborted = aborted or set()
    work = dict(available)
    queues = {
        res_id: deque(pid for pid in queue if pid not in aborted)
        for res_id, queue in wait_queues.items()
    }
    waiting_for: dict[str, str] = {}
    for res_id, queue in queues.items():
        for pid in queue:
            previous = waiting_for.get(pid)
            if previous is not None:
                raise ValueError(f"Process '{pid}' appears in multiple resource wait queues.")
            waiting_for[pid] = res_id

    all_processes = set(allocations) | set(waiting_for)
    for pid in (all_processes - set(waiting_for)) | aborted:
        for res_id, count in allocations.get(pid, {}).items():
            work[res_id] = work.get(res_id, 0) + count

    while True:
        progressed = False
        for res_id in sorted(queues):
            queue = queues[res_id]
            if not queue or work.get(res_id, 0) <= 0:
                continue

            pid = queue.popleft()
            waiting_for.pop(pid, None)
            for held_res_id, count in allocations.get(pid, {}).items():
                work[held_res_id] = work.get(held_res_id, 0) + count
            progressed = True

        if not progressed:
            break

    # Only blocked queue heads constrain progress; later entries become
    # candidates once their predecessors acquire or are aborted.
    blocked = sorted(queue[0] for queue in queues.values() if queue)
    return blocked, (time.perf_counter() - started) * 1000.0
