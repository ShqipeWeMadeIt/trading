import csv
import json
import tempfile
import unittest
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

from trading_lab.coverage import month_after
from trading_lab.ingest import ingest, sha256
from trading_lab.quote_quality import diagnose


class QuoteQualityTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.start, self.end = date(2018, 3, 1), date(2018, 5, 1)

    def dataset(self, month, day, per_bar=1):
        raw = self.root / (str(month) + '.csv')
        with raw.open('w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['timestamp', 'bid', 'ask'])
            start = datetime.combine(day, time(7), timezone.utc)
            for i in range(32):
                for j in range(per_bar):
                    ts = start + timedelta(minutes=15*i, seconds=j)
                    writer.writerow([ts.isoformat(), 100, 100.35])
            writer.writerow([(start + timedelta(hours=8)).isoformat(),100,100.45])
        out = self.root / ('xauusd-' + month.isoformat()[:7])
        ingest([raw],out,source_format='utc-tick',source='synthetic',rights_note='invented fixture',start=month,end=month_after(month))
        return out

    def test_density_change_and_interior_sessions(self):
        self.dataset(self.start,date(2018,3,1),per_bar=3)
        self.dataset(date(2018,4,1),date(2018,4,2))
        report=diagnose(self.root,self.start,self.end)
        self.assertEqual(report['scanned_months'],2)
        self.assertFalse(report['performance_evaluation_approved'])
        left,right=report['months']
        self.assertEqual((left['ticks'],right['ticks']),(97,33))
        self.assertEqual(left['median_session_ticks_all_32_bar_weekdays'],96)
        self.assertEqual(right['median_session_ticks_all_32_bar_weekdays'],32)
        self.assertEqual(right['session_internal_gaps_over_60s'],31)
        self.assertEqual(right['all_quote_gaps_over_60s_including_closures'],32)
        self.assertEqual(right['weekday_sessions'][0]['trailing_seconds_after_last_quote'],900)
        self.assertEqual(right['weekday_sessions'][1]['ticks'],0)
        self.assertIsNone(right['weekday_sessions'][1]['max_internal_gap_seconds'])
        self.assertAlmostEqual(right['modal_spread_fraction'],32/33)
        self.assertEqual(right['weekday_sessions'][0]['modal_spread_rounded_6dp'],0.35)
        self.assertEqual(right['weekday_sessions'][0]['modal_spread_fraction'],1)
        self.assertIsNone(right['weekday_sessions'][1]['mean_spread_price_units'])
        self.assertEqual(len(report['flags']),2)

    def test_missing_month_breaks_adjacent_comparison(self):
        self.dataset(self.start,date(2018,3,1),per_bar=3)
        self.dataset(date(2018,5,1),date(2018,5,1))
        report=diagnose(self.root,self.start,date(2018,6,1))
        self.assertEqual([m['status'] for m in report['months']],['scanned','missing','scanned'])
        self.assertEqual(report['flags'],[])

    def test_wrong_manifest_tick_count_rejected_by_recount(self):
        out=self.dataset(self.start,date(2018,3,1))
        p=out/'manifest.json'; m=json.loads(p.read_text()); m['tick_count']+=1;p.write_text(json.dumps(m))
        row=diagnose(self.root,self.start,self.end)['months'][0]
        self.assertEqual(row['status'],'invalid')
        self.assertIn('recounted',row['reason'])

    def test_rehashed_bar_timestamp_mismatch_rejected(self):
        out=self.dataset(self.start,date(2018,3,1))
        bars=out/'mid_m15.csv'
        text=bars.read_text().replace('2018-03-01T07:00:00+00:00','2018-03-01T06:45:00+00:00')
        bars.write_text(text)
        manifest=out/'manifest.json';m=json.loads(manifest.read_text());m['outputs']['mid_m15.csv']=sha256(bars);manifest.write_text(json.dumps(m))
        row=diagnose(self.root,self.start,self.end)['months'][0]
        self.assertEqual(row['status'],'invalid')
        self.assertIn('bar timestamps',row['reason'])

    def test_wrong_decoded_hash_rejected(self):
        out=self.dataset(self.start,date(2018,3,1))
        p=out/'manifest.json';m=json.loads(p.read_text());m['normalized_tick_csv_sha256']='0'*64;p.write_text(json.dumps(m))
        row=diagnose(self.root,self.start,self.end)['months'][0]
        self.assertEqual(row['status'],'invalid')
        self.assertIn('decoded',row['reason'])

    def test_neighboring_complete_weekday_flag_and_missing_break(self):
        raw = self.root / 'daily.csv'
        dates_and_counts = [(date(2018,3,23),3),(date(2018,3,26),1),(date(2018,3,28),3)]
        with raw.open('w', newline='') as f:
            writer=csv.writer(f);writer.writerow(['timestamp','bid','ask'])
            for day,count in dates_and_counts:
                start=datetime.combine(day,time(7),timezone.utc)
                for i in range(32):
                    for j in range(count):
                        writer.writerow([(start+timedelta(minutes=15*i,seconds=j)).isoformat(),100,101])
        ingest([raw],self.root/'xauusd-2018-03',source_format='utc-tick',source='synthetic',rights_note='invented fixture',start=self.start,end=month_after(self.start))
        r=diagnose(self.root,self.start,self.end)
        self.assertEqual(len(r['daily_flags']),1)
        self.assertEqual(r['daily_flags'][0]['from_date'],'2018-03-23')
        self.assertEqual(r['daily_flags'][0]['to_date'],'2018-03-26')
        self.assertAlmostEqual(r['daily_flags'][0]['fractional_change'],-2/3)

    def test_invalid_thresholds(self):
        for value in (0,1,-1,float('nan'),float('inf')):
            with self.subTest(value=value),self.assertRaises(ValueError):
                diagnose(self.root,self.start,self.end,flag_fraction=value)


if __name__ == '__main__':
    unittest.main()
