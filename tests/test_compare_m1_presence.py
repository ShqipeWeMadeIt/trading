import tempfile
import unittest
import zipfile
from datetime import date
from pathlib import Path
from unittest.mock import patch

from trading_lab.compare_m1_presence import compare
from trading_lab.coverage import weekdays, month_after
from trading_lab.ingest import sha256


class M1PresenceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.archive = self.root / 'm1.zip'
        self.slots = {f'{7+i//4:02}:{i%4*15:02}' for i in range(33)}
        months = []
        for m in range(1,13):
            d = date(2023,m,1)
            missing = {day.isoformat(): sorted(self.slots) for day in weekdays(d,month_after(d))}
            months.append({'month': f'2023-{m:02}', 'missing_expected_bar_times_utc': missing})
        months[0]['missing_expected_bar_times_utc']['2023-01-02'].remove('07:00')
        self.report = {'verified_months':12, 'utc_boundary_provenance_unverified_months':[], 'months':months}

    def write(self, text, member='DAT_ASCII_XAUUSD_M1_2023.csv'):
        with zipfile.ZipFile(self.archive,'w') as archive:
            archive.writestr(member,text)
        return sha256(self.archive)

    def compare(self, h):
        with patch('trading_lab.compare_m1_presence.audit',return_value=self.report):
            return compare(self.root,self.archive,2023,h)

    def test_timezone_and_missing_slots_in_both_directions(self):
        h = self.write('20230102 020100;10;12;9;11;0\n20230102 021600;10;12;9;11;0\n')
        r=self.compare(h)
        self.assertEqual(r['m1_only_slots'],1)
        self.assertEqual(r['tick_only_slots'],0)
        self.assertEqual(r['tick_missing_slots']-r['both_missing_slots'],1)
        self.assertFalse(r['performance_evaluation_approved'])
        self.assertFalse(r['independent_source_certified'])
        h = self.write('20230102 021600;10;12;9;11;0\n')
        self.assertEqual(self.compare(h)['tick_only_slots'],1)

    def test_identical_repeated_rows_counted_conflicts_rejected(self):
        line='20230102 020100;10;12;9;11;0\n'
        r=self.compare(self.write(line+'20230102 021600;10;12;9;11;0\n'+line))
        self.assertEqual(r['identical_duplicate_rows'],1)
        self.assertEqual(r['timestamp_reversals'],1)
        with self.assertRaisesRegex(ValueError,'conflicting duplicate'):
            self.compare(self.write(line+'20230102 020100;10;13;9;11;0\n'))

    def test_bad_hash_shape_and_primary_provenance(self):
        h=self.write('20230102 020100;10;12;9;11;0\n')
        with self.assertRaisesRegex(ValueError,'SHA-256 mismatch'):
            self.compare('0'*64)
        self.report['utc_boundary_provenance_unverified_months']=['2023-01']
        with self.assertRaisesRegex(ValueError,'boundary references'):
            self.compare(h)
        self.report['utc_boundary_provenance_unverified_months']=[]
        for text in ['20230102 020101;10;12;9;11;0\n','20230102 020100;10;8;9;11;0\n','20230102 020100;10;NaN;9;11;0\n']:
            with self.subTest(text=text), self.assertRaises(ValueError):
                self.compare(self.write(text))


if __name__=='__main__': unittest.main()
