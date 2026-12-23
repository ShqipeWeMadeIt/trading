import tempfile
import unittest
from datetime import date
from pathlib import Path

from trading_lab.compare_sources import compare, stats
from trading_lab.ingest import ingest


class CompareSourceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.primary = self.root / 'primary'
        self.reference = self.root / 'reference'
        self.start, self.end = date(2020, 1, 1), date(2020, 2, 1)

    def dataset(self, root, source, data):
        raw = self.root / (root.name + '.csv')
        raw.write_text('timestamp,bid,ask\n' + data, encoding='utf-8')
        ingest([raw], root / 'xauusd-2020-01', source_format='utc-tick', source=source,
               rights_note='synthetic fixture', start=self.start, end=self.end)

    def test_overlap_difference_and_flags(self):
        self.dataset(self.primary, 'synthetic A',
                     '2020-01-02T07:00:00Z,99,101\n2020-01-02T07:15:00Z,99,101\n')
        self.dataset(self.reference, 'synthetic B',
                     '2020-01-02T07:00:00Z,99.1,101.1\n2020-01-02T07:30:00Z,99,101\n')
        r = compare(self.primary, self.reference, self.start, self.end)
        m = r['months'][0]
        self.assertEqual(m['status'], 'compared')
        self.assertEqual(m['overlapping_bars'], 1)
        self.assertEqual(m['primary_only_bars'], 1)
        self.assertEqual(m['reference_only_bars'], 1)
        self.assertAlmostEqual(m['timestamp_union_overlap_fraction'], 1/3)
        self.assertAlmostEqual(m['absolute_ohlc_difference_bps']['close']['max'], 10)
        self.assertEqual(r['flagged_bars'], 1)
        self.assertFalse(r['performance_evaluation_approved'])
        self.assertFalse(r['independent_source_certified'])

    def test_identical_source_hash_rejected(self):
        data = '2020-01-02T07:00:00Z,99,101\n'
        self.dataset(self.primary, 'synthetic A', data)
        self.dataset(self.reference, 'synthetic B', data)
        self.assertEqual(compare(self.primary,self.reference,self.start,self.end)['months'][0]['status'], 'not_independent')

    def test_identical_decoded_ticks_with_different_raw_and_compression(self):
        self.dataset(self.primary, 'synthetic A', '2020-01-02T07:00:00Z,99,101\n')
        raw = self.root / 'other.csv'
        raw.write_text('timestamp,bid,ask\n2020-01-02T07:00:00+00:00,99.0,101.0\n')
        ingest([raw], self.reference/'xauusd-2020-01', source_format='utc-tick', source='synthetic B',
               rights_note='synthetic fixture', start=self.start, end=self.end, gzip_level=3)
        r=compare(self.primary,self.reference,self.start,self.end)
        self.assertEqual(r['months'][0]['status'], 'not_independent')
        self.assertIn('decoded', r['months'][0]['reason'])

    def test_legacy_mt5_reference_without_clock_metadata_rejected(self):
        self.dataset(self.primary, 'synthetic A', '2020-01-02T07:00:00Z,99,101\n')
        self.dataset(self.reference, 'MT5 demo terminal', '2020-01-02T07:00:00Z,100,101\n')
        result = compare(self.primary, self.reference, self.start, self.end)
        self.assertEqual(result['compared_months'], 0)
        self.assertIn('alignment', result['months'][0]['reason'])

    def test_same_root_rejected(self):
        with self.assertRaises(ValueError):
            compare(self.primary,self.primary,self.start,self.end)

    def test_missing_reference_is_unavailable_not_passed(self):
        self.dataset(self.primary, 'synthetic A', '2020-01-02T07:00:00Z,99,101\n')
        r = compare(self.primary,self.reference,self.start,self.end)
        self.assertEqual(r['months'][0]['status'], 'unavailable')
        self.assertEqual(r['compared_months'], 0)

    def test_invalid_reference_file_rejected(self):
        self.dataset(self.primary, 'synthetic A', '2020-01-02T07:00:00Z,99,101\n')
        self.dataset(self.reference, 'synthetic B', '2020-01-02T07:00:00Z,100,102\n')
        (self.reference/'xauusd-2020-01'/'mid_m15.csv').write_text('tampered')
        r = compare(self.primary,self.reference,self.start,self.end)
        self.assertEqual(r['months'][0]['reference_status'], 'invalid')
        self.assertEqual(r['compared_months'], 0)

    def test_no_overlap_and_threshold_validation(self):
        self.dataset(self.primary, 'synthetic A', '2020-01-02T07:00:00Z,99,101\n')
        self.dataset(self.reference, 'synthetic B', '2020-01-02T08:00:00Z,100,102\n')
        r = compare(self.primary,self.reference,self.start,self.end)
        self.assertEqual(r['months'][0]['status'], 'no_overlapping_bars')
        self.assertIsNone(r['months'][0]['absolute_ohlc_difference_bps']['close']['max'])
        with self.assertRaises(ValueError):
            compare(self.primary,self.reference,self.start,self.end,flag_bps=0)

    def test_nearest_rank(self):
        self.assertEqual(stats(list(range(1,101))), {'median':50.5,'p95_nearest_rank':95,'max':100})


if __name__ == '__main__':
    unittest.main()
