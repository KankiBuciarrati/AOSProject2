"""Banker's safety test and tentative resource-request evaluation."""

from __future__ import annotations


Vector = dict[str, int]
Matrix = dict[str, Vector]


def _validate_state(available: Vector, allocation: Matrix, maximum: Matrix) -> list[str]:
    resources = sorted(available)
    if set(allocation) != set(maximum):
        raise ValueError("Allocation and Max must define the same processes.")
    if any(not isinstance(r, str) or not r for r in resources):
        raise ValueError("Resource IDs must be non-empty strings.")
    for resource, count in available.items():
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            raise ValueError(f"Available[{resource}] must be a non-negative integer.")
    for pid in allocation:
        for vector_name, vector in (("Allocation", allocation[pid]), ("Max", maximum[pid])):
            if set(vector) - set(resources):
                raise ValueError(f"{vector_name}[{pid}] contains an unknown resource.")
            for resource in resources:
                count = vector.get(resource, 0)
                if isinstance(count, bool) or not isinstance(count, int) or count < 0:
                    raise ValueError(f"{vector_name}[{pid}][{resource}] must be non-negative.")
        if any(allocation[pid].get(r, 0) > maximum[pid].get(r, 0) for r in resources):
            raise ValueError(f"Allocation[{pid}] cannot exceed Max[{pid}].")
    return resources


def find_safe_sequence(
    available: Vector,
    allocation: Matrix,
    maximum: Matrix,
) -> list[str] | None:
    """Return a safe process order, or None when no safe order exists."""
    resources = _validate_state(available, allocation, maximum)
    work = dict(available)
    # The Banker's safety test starts every process unfinished, including
    # processes with no current allocation: their remaining Need still matters.
    finish = {pid: False for pid in allocation}
    sequence: list[str] = []

    while True:
        candidate = next(
            (
                pid for pid in sorted(allocation)
                if not finish[pid]
                and all(
                    maximum[pid].get(resource, 0) - allocation[pid].get(resource, 0)
                    <= work[resource]
                    for resource in resources
                )
            ),
            None,
        )
        if candidate is None:
            break
        for resource in resources:
            work[resource] += allocation[candidate].get(resource, 0)
        finish[candidate] = True
        sequence.append(candidate)

    return sequence if all(finish.values()) else None


def evaluate_request(
    pid: str,
    request: Vector,
    available: Vector,
    allocation: Matrix,
    maximum: Matrix,
) -> tuple[bool, list[str] | None, str]:
    """Check a request without changing caller-owned vectors or matrices."""
    resources = _validate_state(available, allocation, maximum)
    if pid not in allocation:
        raise ValueError(f"Unknown process: {pid}")
    if set(request) - set(resources):
        raise ValueError("Request contains an unknown resource.")
    for resource in resources:
        count = request.get(resource, 0)
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            raise ValueError(f"Request[{resource}] must be a non-negative integer.")
        need = maximum[pid].get(resource, 0) - allocation[pid].get(resource, 0)
        if count > need:
            return False, None, f"La demande dépasse le besoin restant de {pid}."
        if count > available[resource]:
            return False, None, f"Ressources insuffisantes pour {resource}."

    tentative_available = dict(available)
    tentative_allocation = {process: dict(vector) for process, vector in allocation.items()}
    for resource in resources:
        count = request.get(resource, 0)
        tentative_available[resource] -= count
        tentative_allocation[pid][resource] = tentative_allocation[pid].get(resource, 0) + count

    sequence = find_safe_sequence(tentative_available, tentative_allocation, maximum)
    if sequence is None:
        return False, None, "La demande rendrait l’état non sûr; allocation refusée."
    return True, sequence, "État sûr; demande accordée."


def banker_demo() -> dict[str, object]:
    """Provide a reproducible safe/unsafe request example for the dashboard."""
    available = {"A": 3, "B": 3, "C": 2}
    allocation: Matrix = {
        "P0": {"A": 0, "B": 1, "C": 0},
        "P1": {"A": 2, "B": 0, "C": 0},
        "P2": {"A": 3, "B": 0, "C": 2},
        "P3": {"A": 2, "B": 1, "C": 1},
        "P4": {"A": 0, "B": 0, "C": 2},
    }
    maximum: Matrix = {
        "P0": {"A": 7, "B": 5, "C": 3},
        "P1": {"A": 3, "B": 2, "C": 2},
        "P2": {"A": 9, "B": 0, "C": 2},
        "P3": {"A": 2, "B": 2, "C": 2},
        "P4": {"A": 4, "B": 3, "C": 3},
    }
    safe_request = {"A": 1, "B": 0, "C": 2}
    unsafe_request = {"A": 3, "B": 3, "C": 0}
    safe_accepted, safe_sequence, safe_reason = evaluate_request(
        "P1", safe_request, available, allocation, maximum
    )
    unsafe_accepted, unsafe_sequence, unsafe_reason = evaluate_request(
        "P4", unsafe_request, available, allocation, maximum
    )
    return {
        "resources": ["A", "B", "C"],
        "available": available,
        "allocation": allocation,
        "maximum": maximum,
        "need": {
            pid: {r: maximum[pid][r] - allocation[pid][r] for r in available}
            for pid in allocation
        },
        "initial_safe_sequence": find_safe_sequence(available, allocation, maximum),
        "examples": [
            {"process": "P1", "request": safe_request, "accepted": safe_accepted,
             "sequence": safe_sequence, "reason": safe_reason},
            {"process": "P4", "request": unsafe_request, "accepted": unsafe_accepted,
             "sequence": unsafe_sequence, "reason": unsafe_reason},
        ],
    }
