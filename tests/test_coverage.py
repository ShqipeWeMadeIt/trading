import csv
import tempfile
import unittest
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

from trading_lab.coverage import audit, load_calendar, months, weekdays
from trading_lab.ingest import ingest


class CoverageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.start, self.end = date(2020, 1, 1), date(2020, 2, 1)

    def dataset(self, *, all_days=False):
        source = self.root / 'raw.csv'
        days = weekdays(self.start, self.end) if all_days else [date(2020, 1, 2)]
        with source.open('w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['timestamp', 'bid', 'ask'])
            for day in days:
                for i in range(33):
                    ts = datetime.combine(day, time(7), timezone.utc) + i * timedelta(minutes=15)
                    writer.writerow([ts.isoformat(), 100, 101])
        out = self.root / 'xauusd-2020-01'
        ingest([source], out, source_format='utc-tick', source='synthetic',
               rights_note='invented fixture', start=self.start, end=self.end)
        return out

    def calendar(self, exclude=None):
        path = self.root / 'calendar.csv'
        with path.open('w', newline='') as f:
            w = csv.writer(f)
            w.writerow(['date', 'status', 'source'])
            for d in weekdays(self.start, self.end):
                if d != exclude:
                    w.writerow([d.isoformat(), 'full', 'synthetic calendar'])
        return path

    def test_year_boundary_months(self):
        self.assertEqual(list(months(date(2019, 12, 1), date(2020, 2, 1))),
                         [date(2019, 12, 1), date(2020, 1, 1)])
        with self.assertRaises(ValueError):
            list(months(date(2020, 1, 2), self.end))

    def test_missing_month_and_absent_weekdays(self):
        self.dataset()
        report = audit(self.root, self.start, date(2020, 3, 1))
        self.assertEqual(report['verified_months'], 1)
        self.assertEqual(report['missing_months'], ['2020-02'])
        self.assertEqual(report['months'][0]['complete_expected_sessions'], 1)
        self.assertIn('2020-01-01', report['months'][0]['absent_weekdays'])
        self.assertFalse(report['ready_for_independent_review'])

    def test_tampered_file_rejected(self):
        out = self.dataset()
        with (out / 'ticks.csv.gz').open('ab') as file:
            file.write(b'TAMPERED')
        report = audit(self.root, self.start, self.end)
        self.assertEqual(report['invalid_months'], ['2020-01'])
        self.assertFalse(report['all_month_files_verified'])

    def test_matching_hash_alone_does_not_authorize_performance(self):
        self.dataset(all_days=True)
        report = audit(self.root, self.start, self.end)
        self.assertTrue(report['all_expected_session_bars_present'])
        self.assertFalse(report['ready_for_independent_review'])
        report = audit(self.root, self.start, self.end, self.calendar())
        self.assertTrue(report['ready_for_independent_review'])
        self.assertFalse(report['performance_evaluation_approved'])

    def test_missing_bar_times_for_present_month(self):
        self.dataset()
        report = audit(self.root, self.start, self.end)
        row = report['months'][0]
        self.assertIn('2020-01-01', row['missing_expected_bar_times_utc'])
        self.assertEqual(len(row['missing_expected_bar_times_utc']['2020-01-01']), 33)
        self.assertEqual(row['missing_expected_bar_times_utc']['2020-01-01'][0], '07:00')
        self.assertNotIn('2020-01-02', row['missing_expected_bar_times_utc'])

    def test_histdata_requires_preceding_archive_provenance(self):
        raw = self.root / 'histdata-xauusd-2020-01.zip'
        import zipfile
        with zipfile.ZipFile(raw, 'w') as archive:
            archive.writestr('ticks.csv', '20200102 020000000,100,101,0\n')
        ingest([raw], self.root / 'xauusd-2020-01', source_format='histdata-tick',
               source='synthetic', rights_note='invented fixture', start=self.start, end=self.end)
        r = audit(self.root, self.start, self.end)
        self.assertEqual(r['utc_boundary_provenance_unverified_months'], ['2020-01'])
        self.assertFalse(r['ready_for_independent_review'])

    def test_calendar_requires_complete_classification(self):
        with self.assertRaises(ValueError):
            load_calendar(self.calendar(exclude=self.start), self.start, self.end)

    def test_calendar_explicit_closed_day(self):
        self.dataset()
        path = self.calendar()
        path.write_text(path.read_text().replace('2020-01-01,full,', '2020-01-01,closed,'))
        report = audit(self.root, self.start, self.end, path)
        self.assertNotIn('2020-01-01', report['months'][0]['incomplete_expected_dates'])
        self.assertIn('2020-01-01', report['months'][0]['absent_weekdays'])


if __name__ == '__main__':
    unittest.main()
