"""Tests for aggregating repeated simulation benchmark CSVs."""

import csv
from pathlib import Path
import tempfile
import unittest

from experiments.aggregate_benchmarks import aggregate_benchmarks


class BenchmarkAggregationTests(unittest.TestCase):
    def test_aggregates_metrics_by_worker_count_without_changing_raw_files(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            results_dir = Path(temp_dir)
            header = (
                "run_id,nb_processus,temps_detection_dfs_ms,temps_recuperation_ms,"
                "temps_total_simulation_s,nb_interblocages_detectes,victimes_sacrifiees,"
                "processus_termines_succes\n"
            )
            first = results_dir / "simulation_first_raw.csv"
            second = results_dir / "simulation_second_raw.csv"
            first.write_text(header + "first,2,2,4,1,1,1,1\n", encoding="utf-8")
            second.write_text(header + "second,2,4,6,3,1,1,1\n", encoding="utf-8")

            output = aggregate_benchmarks(results_dir)

            with output.open("r", encoding="utf-8", newline="") as result_file:
                row = next(csv.DictReader(result_file))
            self.assertEqual(row["nb_mesures"], "2")
            self.assertEqual(row["nb_lancements"], "2")
            self.assertEqual(float(row["temps_detection_dfs_ms_mean"]), 3.0)
            self.assertEqual(float(row["temps_total_simulation_s_median"]), 2.0)
            self.assertTrue(first.exists())
            self.assertTrue(second.exists())

    def test_raises_when_no_raw_runs_exist(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            with self.assertRaises(FileNotFoundError):
                aggregate_benchmarks(Path(temp_dir))


if __name__ == "__main__":
    unittest.main()
