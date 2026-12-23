"""Invented review records and synthetic calendar exceptions only."""
import copy
from datetime import date
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from trading_lab import development_benchmark as bench
from trading_lab.ingest import sha256
from trading_lab.readiness import validate_reviews


class FrozenEvidenceTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.calendar = {date(2019, 1, 1): "partial"}
        self.inventory = {"incomplete_observed_sessions": {"2019-01-01": ["07:15"]},
                          "complete_partition_file_identity_sha256": "d"*64}
        self.context = dict(authorization="development-benchmark-v1", revision="a"*40,
                            development_sha256="d"*64, calendar_sha256="c"*64)
        self.freeze = dict(self.context, readiness_sha256={})
        self.records = {
            "coverage": {"exceptions": {"2019-01-01": dict(calendar_status="partial",
                         missing_starts_utc=["07:15"], status="accepted", rationale="synthetic case")}},
            "source": {"independent_bid_ask_reconciled": True,
                       "reference_provenance": dict(source="invented feed", provider="synthetic", clock_alignment_status="verified",
                                                    cross_source_alignment_allowed=True)},
            "costs": {"execution": bench.execution_assumptions()},
        }
        for gate, record in self.records.items():
            support = self.folder / f"{gate}.evidence"
            support.write_bytes(b"invented evidence")
            record.update(context=dict(self.context), status="approved", gate=gate, support_sha256=sha256(support))
            self.pin(gate, record)

    def pin(self, gate, record):
        path = self.folder / f"{gate}.json"
        path.write_text(json.dumps(record))
        self.freeze["readiness_sha256"][gate] = sha256(path)

    def check(self):
        return validate_reviews(self.folder, self.freeze, self.inventory, self.calendar,
                                bench.execution_assumptions())

    def test_valid_and_tampered_bytes(self):
        self.assertEqual(self.check(), self.freeze["readiness_sha256"])
        (self.folder / "coverage.json").write_text("{}")
        with self.assertRaises(ValueError):
            self.check()

    def test_missing_and_substituted_support(self):
        p = self.folder / "source.evidence"
        p.unlink()
        with self.assertRaises(FileNotFoundError):
            self.check()
        p.write_bytes(b"different evidence")
        with self.assertRaises(ValueError):
            self.check()

    def test_rehashed_but_invalid_decisions(self):
        cases = [
            ("costs", {"context": dict(self.context, revision="b"*40)}),
            ("source", {"status": "pending"}),
            ("coverage", {"exceptions": {}}),
            ("source", {"independent_bid_ask_reconciled": False}),
            ("source", {"reference_provenance": {"source": "MT5", "clock_alignment_status": "verified",
                                                 "cross_source_alignment_allowed": True}}),
        ]
        for gate, change in cases:
            with self.subTest(change=change):
                self.pin(gate, dict(self.records[gate], **change))
                with self.assertRaises(ValueError):
                    self.check()
                self.pin(gate, self.records[gate])

    def test_actual_missing_slots_status_and_costs_are_checked(self):
        self.inventory["incomplete_observed_sessions"]["2019-01-01"] = ["08:00"]
        with self.assertRaises(ValueError):
            self.check()
        self.inventory["incomplete_observed_sessions"]["2019-01-01"] = ["07:15"]
        self.calendar[date(2019, 1, 1)] = "closed"
        with self.assertRaises(ValueError):
            self.check()
        self.calendar[date(2019, 1, 1)] = "partial"
        changed = copy.deepcopy(self.records["costs"])
        changed["execution"]["scenarios"]["stress"]["slippage"] = 0
        self.pin("costs", changed)
        with self.assertRaises(ValueError):
            self.check()

    def test_legacy_freeze_never_reaches_simulator(self):
        with patch.object(bench.subprocess, "check_output", side_effect=[self.context["revision"], ""]), \
             patch.object(bench, "identity", return_value=self.inventory), \
             patch.object(bench, "sha256", return_value=self.context["calendar_sha256"]), \
             patch.object(bench, "load_calendar", return_value=self.calendar), \
             patch.object(bench, "simulate_ticks") as simulator:
            with self.assertRaises(ValueError):
                bench.run(self.folder, self.folder/"calendar.csv", self.context, self.folder)
            simulator.assert_not_called()
