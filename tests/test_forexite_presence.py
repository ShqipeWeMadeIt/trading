import tempfile
import unittest
import zipfile
from datetime import date
from pathlib import Path
from unittest.mock import patch

from trading_lab.forexite_presence import HEADER, compare_day
from trading_lab.ingest import sha256


class ForexitePresenceTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.root=Path(temp.name);self.archive=self.root/'day.zip';self.day=date(2023,3,1)
        self.primary={'status':'verified_files','utc_boundary_provenance_verified':True,
                      'missing_expected_bar_times_utc':{'2023-03-01':['10:00','12:00']}}

    def write(self, text):
        with zipfile.ZipFile(self.archive,'w') as z:
            z.writestr('010323.txt',','.join(HEADER)+'\n'+text)
        return sha256(self.archive)

    def run_compare(self,h):
        with patch('trading_lab.forexite_presence.audit',return_value={'months':[self.primary]}):
            return compare_day(self.root,self.archive,self.day,h)

    def test_timezone_nonflat_only_and_boundary_exclusion(self):
        h=self.write('XAUUSD,20230301,110000,10,12,9,11\n'
                     'XAUUSD,20230301,110100,10,11,9,10\n'
                     'XAUUSD,20230301,130100,10,10,10,10\n'
                     'EURUSD,20230301,130200,1,2,1,2\n')
        r=self.run_compare(h)
        self.assertEqual(r['missing_tick_slots'],2)
        self.assertEqual(r['missing_slots_with_nonflat_reference_minutes'],1)
        self.assertEqual(r['slots']['10:00'],{'interior_minutes':1,'nonflat_interior_minutes':1})
        self.assertEqual(r['slots']['12:00'],{'interior_minutes':1,'nonflat_interior_minutes':0})
        self.assertFalse(r['performance_evaluation_approved'])
        self.assertFalse(r['independent_source_certified'])

    def test_hash_and_primary_checks(self):
        h=self.write('XAUUSD,20230301,110100,10,11,9,10\n')
        with self.assertRaisesRegex(ValueError,'SHA-256 mismatch'): self.run_compare('0'*64)
        self.primary['utc_boundary_provenance_verified']=False
        with self.assertRaisesRegex(ValueError,'boundary provenance'): self.run_compare(h)

    def test_duplicate_invalid_and_missing_symbol(self):
        row='XAUUSD,20230301,110100,10,11,9,10\n'
        for text in [row+row,'XAUUSD,20230301,110100,10,8,9,10\n','XAUUSD,20230301,110101,10,11,9,10\n','EURUSD,20230301,110100,1,2,1,1\n']:
            with self.subTest(text=text),self.assertRaises(ValueError): self.run_compare(self.write(text))


if __name__=='__main__': unittest.main()
