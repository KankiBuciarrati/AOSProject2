"""Aggregate repeated concurrent-simulation benchmark runs by worker count."""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
from pathlib import Path
import statistics


METRICS = (
    "temps_detection_dfs_ms",
    "temps_recuperation_ms",
    "temps_total_simulation_s",
)


def aggregate_benchmarks(results_dir: Path) -> Path:
    files = sorted(results_dir.glob("simulation_*_raw.csv"))
    if not files:
        raise FileNotFoundError(f"Aucun fichier simulation_*_raw.csv dans {results_dir}")

    grouped: dict[int, dict[str, list[float]]] = {}
    launches_by_workers: dict[int, set[str]] = {}
    for path in files:
        with path.open("r", encoding="utf-8", newline="") as source:
            for row in csv.DictReader(source):
                workers = int(row["nb_processus"])
                launches_by_workers.setdefault(workers, set()).add(row["run_id"])
                metrics = grouped.setdefault(workers, {metric: [] for metric in METRICS})
                for metric in METRICS:
                    metrics[metric].append(float(row[metric]))

    output = results_dir / (
        "simulation_aggregate_"
        + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
        + ".csv"
    )
    fields = ["nb_processus", "nb_mesures", "nb_lancements"]
    fields.extend(f"{metric}_{stat}" for metric in METRICS for stat in ("mean", "median", "min", "max"))
    with output.open("w", encoding="utf-8", newline="") as destination:
        writer = csv.DictWriter(destination, fieldnames=fields)
        writer.writeheader()
        for workers, metrics in sorted(grouped.items()):
            row: dict[str, int | float] = {
                "nb_processus": workers,
                "nb_mesures": len(metrics[METRICS[0]]),
                "nb_lancements": len(launches_by_workers[workers]),
            }
            for metric, values in metrics.items():
                row[f"{metric}_mean"] = statistics.fmean(values)
                row[f"{metric}_median"] = statistics.median(values)
                row[f"{metric}_min"] = min(values)
                row[f"{metric}_max"] = max(values)
            writer.writerow(row)
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description="Agrège plusieurs CSV bruts de benchmarks.")
    parser.add_argument("--results-dir", type=Path, default=Path("experiments/results"))
    args = parser.parse_args()
    print(f"Agrégation: {aggregate_benchmarks(args.results_dir)}")


if __name__ == "__main__":
    main()
