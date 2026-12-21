import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from datetime import datetime
from types import SimpleNamespace

from trading_lab.partition_guard import development_only
from trading_lab.readiness import readiness


class ReadinessTests(unittest.TestCase):
    def test_missing_files_and_manual_gates(self):
        with tempfile.TemporaryDirectory() as d:
            r=readiness(Path(d));self.assertEqual(r['primary_verified_months'],0)
            self.assertFalse(r['performance_evaluation_approved'])
            self.assertIn('primary_files_incomplete_or_unverified',r['blockers'])
            self.assertIn('independent_weekday_calendar_missing',r['blockers'])
            self.assertIn('independent_bid_ask_reference_missing',r['blockers'])
            r=readiness(Path(d),reference=Path(d));self.assertIn('reference_files_unavailable',r['blockers'])

    def test_guard_exact_boundaries_and_naive_time(self):
        for stamp,valid in [('2016-01-01T00:00:00+00:00',True),('2020-12-31T23:59:59.999+00:00',True),('2021-01-01T00:00:00+00:00',False),('2024-01-01T00:00:00+00:00',False),('2015-12-31T23:59:59+00:00',False),('2016-01-01T00:00:00',False),('2016-01-01T01:00:00+01:00',False)]:
            row=SimpleNamespace(timestamp=datetime.fromisoformat(stamp))
            if valid: self.assertEqual(list(development_only([row])),[row])
            else:
                with self.assertRaises(ValueError): list(development_only([row]))

    def test_both_clis_reject_heldout_even_if_labeled_synthetic(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'data.csv'
            for module,header,values,extra in [('trading_lab','timestamp,open,high,low,close','100,101,99,100',[]),('trading_lab.tick_execution','timestamp,bid,ask','100,101',['--revision','test'])]:
                path.write_text(f'{header}\n2020-12-31T07:00:00+00:00,{values}\n2021-01-01T07:00:00+00:00,{values}\n')
                run=subprocess.run([sys.executable,'-m',module,str(path),'--source','synthetic',*extra],capture_output=True,text=True)
                self.assertNotEqual(run.returncode,0);self.assertEqual(run.stdout,'');self.assertIn('engineering CLI',run.stderr)

    def test_public_fixture_still_supported(self):
        run=subprocess.run([sys.executable,'-m','trading_lab','data/synthetic_fixture.csv','--source','synthetic'],capture_output=True,text=True)
        self.assertEqual(run.returncode,0,run.stderr)


if __name__=='__main__':unittest.main()
