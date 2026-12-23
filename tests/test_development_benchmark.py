"""Synthetic-only regressions for the development boundary and proposed statistics."""
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from trading_lab import development_benchmark as bench
from trading_lab.tick_execution import Tick


class DevelopmentBenchmarkTests(unittest.TestCase):
    def test_foreign_year_refused_before_read(self):
        with patch.object(bench, "read_ticks") as read:
            for year in (2016, 2021, 2024):
                with self.assertRaises(ValueError):
                    list(bench.year_ticks(Path("."), year))
            read.assert_not_called()

    def test_mislabeled_month_fails_before_yield(self):
        wrong = Tick(datetime(2021, 1, 1, tzinfo=UTC), 100, 101)
        with patch.object(bench, "read_ticks", return_value=[wrong]):
            with self.assertRaises(ValueError):
                next(bench.year_ticks(Path("."), 2020))

    def test_missing_partition_has_no_identity(self):
        with TemporaryDirectory() as folder:
            inv = bench.identity(Path(folder))
            self.assertEqual(len(inv["missing_months"]), 60)
            self.assertIsNone(inv["complete_partition_file_identity_sha256"])

    def test_bootstrap_keeps_folds_separate(self):
        self.assertEqual(bench.lower_bound([[1]*7, [-2]*5, [0]*9]), -3)

    def test_exit_day_and_zero_weekdays(self):
        report = {"trades": [{"exit_time": "2020-01-04T00:00:00+00:00", "net_pnl": -1.5}]}
        daily = bench.daily_net(report, 2020)
        self.assertEqual(daily["2020-01-03"], 0)
        self.assertEqual(sum(daily.values()), -1.5)
        self.assertEqual(daily["2020-01-04"], -1.5)
