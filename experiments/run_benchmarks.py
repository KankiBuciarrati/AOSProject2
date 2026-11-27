from __future__ import annotations

import csv
from datetime import datetime, timezone
import json
import argparse
import platform
from pathlib import Path
import time

from deadlock_simulator.concurrency.runner import SimulationRunner, WorkerSpec
from deadlock_simulator.core.resource_manager import ResourceManager
from deadlock_simulator.logging_config import configure_logging


def run_benchmarks(run_id: str | None = None, results_dir: Path = Path("experiments/results")) -> tuple[Path, Path]:
    run_id = run_id or datetime.now(timezone.utc).strftime("simulation_%Y%m%dT%H%M%S_%fZ")
    configure_logging(f"logs/benchmarks_{run_id}.log")
    results_dir.mkdir(parents=True, exist_ok=True)

    params = {
        "process_counts": [2, 5, 10, 15, 20],
        "hold_delay_s": 0.4,
        "work_delay_s": 0.1,
        "check_interval_s": 0.15,
        "timeout_s": 15.0,
    }
    params.update({
        "run_id": run_id,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "python_version": platform.python_version(),
        "platform": platform.platform(),
    })
    params_path = results_dir / f"{run_id}_params.json"
    csv_path = results_dir / f"{run_id}_raw.csv"
    if params_path.exists() or csv_path.exists():
        raise FileExistsError(f"Identifiant d'exécution déjà utilisé: {run_id}")
    params_path.write_text(json.dumps(params, indent=2), encoding="utf-8")

    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([
            "run_id",
            "nb_processus",
            "temps_detection_dfs_ms",
            "temps_recuperation_ms",
            "temps_total_simulation_s",
            "nb_interblocages_detectes",
            "victimes_sacrifiees",
            "processus_termines_succes",
        ])

        for n in params["process_counts"]:
            resources = {f"R{i:02d}": 1 for i in range(1, n + 1)}
            res_names = list(resources.keys())
            rm = ResourceManager(resources)
            specs = [
                WorkerSpec(
                    f"P{i + 1:02d}",
                    [res_names[i], res_names[(i + 1) % n]],
                    hold_delay=params["hold_delay_s"],
                    work_delay=params["work_delay_s"],
                    timeout=params["timeout_s"],
                )
                for i in range(n)
            ]

            t0 = time.perf_counter()
            runner = SimulationRunner(rm, use_detector=True, check_interval=params["check_interval_s"])
            runner.run(specs)
            total_s = time.perf_counter() - t0

            victims = sum(1 for c in runner.results.values() if c == 4)
            success = sum(1 for c in runner.results.values() if c == 0)
            writer.writerow([
                run_id,
                n,
                f"{rm.last_detection_ms:.4f}",
                f"{rm.last_recovery_ms:.4f}",
                f"{total_s:.3f}",
                rm.deadlocks_detected,
                victims,
                success,
            ])

    print(f"Paramètres: {params_path}")
    print(f"Résultats bruts: {csv_path}")
    return csv_path, params_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Benchmark de simulations concurrentes avec récupération.")
    parser.add_argument("--run-id", help="Identifiant du lancement; généré automatiquement par défaut")
    parser.add_argument("--results-dir", type=Path, default=Path("experiments/results"))
    args = parser.parse_args()
    run_benchmarks(args.run_id, args.results_dir)
