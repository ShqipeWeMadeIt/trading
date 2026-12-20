import csv
import gzip
import json
import tempfile
import unittest
import zipfile
from datetime import date
from pathlib import Path

from trading_lab.baseline import read_csv
from trading_lab.ingest import ingest, sha256


class IngestTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.out = self.root / 'out'

    def run_ingest(self, rows, fmt='histdata-tick', zipped=False):
        if zipped:
            raw = self.root / 'raw.zip'
            with zipfile.ZipFile(raw, 'w') as archive:
                archive.writestr('ticks.csv', rows)
        else:
            raw = self.root / 'raw.csv'
            raw.write_text(rows)
        return ingest([raw], self.out, source_format=fmt, source='synthetic', rights_note='invented fixture',
                      start=date(2026, 7, 6), end=date(2026, 7, 8))

    def test_histdata_fixed_est_summer_and_midpoint(self):
        r = self.run_ingest('20260706 020000000,100,102,0\n20260706 020100000,102,104,0\n20260706 021459999,98,100,0\n20260706 021500000,103,105,0\n', zipped=True)
        bars = read_csv(self.out / 'mid_m15.csv')
        self.assertEqual(bars[0].timestamp.isoformat(), '2026-07-06T07:00:00+00:00')
        self.assertEqual((bars[0].open, bars[0].high, bars[0].low, bars[0].close), (101, 103, 99, 99))
        self.assertEqual(r['tick_count'], 4)
        self.assertEqual(r['bar_count'], 2)
        self.assertEqual(r['spread_price_units']['mean'], 2)
        self.assertEqual(r['absent_weekdays'], ['2026-07-07'])
        self.assertEqual(r['outputs']['mid_m15.csv'], sha256(self.out / 'mid_m15.csv'))
        with gzip.open(self.out / 'ticks.csv.gz', 'rt') as f:
            self.assertEqual(len(list(csv.DictReader(f))), 4)
        self.assertEqual(json.loads((self.out / 'manifest.json').read_text())['inputs'][0]['sha256'], sha256(self.root / 'raw.zip'))

    def test_duplicates_and_outside(self):
        r = self.run_ingest('20260705 180000000,100,101,0\n20260706 020000000,100,101,0\n20260706 020000000,100,101,0\n20260706 020000000,100,102,0\n20260707 190000000,100,101,0\n')
        self.assertEqual(r['tick_count'], 2)
        self.assertEqual(r['outside_interval_ticks'], 2)
        self.assertEqual(r['consecutive_exact_duplicates_removed'], 1)

    def test_invalid_prices_and_no_partial_output(self):
        with self.assertRaises(ValueError):
            self.run_ingest('20260706 020000000,100,101,0\n20260706 020100000,102,101,0\n')
        self.assertFalse(self.out.exists())

    def test_unsorted_rejected(self):
        with self.assertRaises(ValueError):
            self.run_ingest('20260706 020100000,100,101,0\n20260706 020000000,100,101,0\n')

    def test_explicit_utc_required(self):
        with self.assertRaises(ValueError):
            self.run_ingest('timestamp,bid,ask\n2026-07-06T07:00:00,100,101\n', fmt='utc-tick')
        r = self.run_ingest('timestamp,bid,ask\n2026-07-06T07:00:00Z,100,101\n', fmt='utc-tick')
        self.assertEqual(r['tick_count'], 1)

    def test_invalid_calendar_timestamp_and_expected_hash(self):
        with self.assertRaises(ValueError):
            self.run_ingest('20260230 020000000,100,101,0\n')
        raw = self.root / 'mismatch.csv'
        raw.write_text('20260706 020000000,100,101,0\n')
        with self.assertRaises(ValueError):
            ingest([raw], self.out, source_format='histdata-tick', source='synthetic',
                   rights_note='invented fixture', start=date(2026, 7, 6), end=date(2026, 7, 8),
                   expected_sha256={raw: '0' * 64})
        self.assertFalse(self.out.exists())

    def test_existing_output_refused(self):
        self.out.mkdir()
        with self.assertRaises(FileExistsError):
            self.run_ingest('20260706 020000000,100,101,0\n')

    def test_no_ticks_in_interval_refused(self):
        with self.assertRaises(ValueError):
            self.run_ingest('20260705 010000000,100,101,0\n')


if __name__ == '__main__':
    unittest.main()
