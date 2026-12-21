import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from datetime import date
from pathlib import Path
from unittest.mock import patch

from trading_lab.bulk_prepare import bulk_prepare, refresh_repairs
from trading_lab.ingest import sha256
from trading_lab.prepare_months import archive_path, source_url, write_record


class BulkPreparationTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.root=Path(temp.name)
        self.raw=self.root/'raw';self.raw.mkdir();self.normalized=self.root/'normalized'
        self.start,self.end=date(2020,1,1),date(2020,3,1)

    def archive(self, month, rows):
        path=archive_path(self.raw,month)
        with zipfile.ZipFile(path,'w') as archive:
            archive.writestr(f'DAT_ASCII_XAUUSD_T_{month:%Y%m}.csv',rows)
        record={'filename':path.name,'source_url':source_url(month),'bytes':path.stat().st_size,
                'sha256':sha256(path),'downloaded_at_utc':'2020-03-01T00:00:00+00:00','rights_note':'synthetic fixture'}
        write_record(path,record)

    def test_existing_inputs_parallel_and_resume(self):
        self.archive(date(2019,12,1),'20191231 200000000,100,101,0\n')
        self.archive(date(2020,1,1),'20200102 020000000,101,102,0\n20200131 200000000,101,102,0\n')
        self.archive(date(2020,2,1),'20200203 020000000,102,103,0\n')
        events=[]
        with patch('trading_lab.bulk_prepare.acquire') as fetch:
            result=bulk_prepare(self.raw,self.normalized,self.start,self.end,workers=2,confirm_local_research=True,progress=events.append)
            self.assertEqual(result['verified_months'],2)
            self.assertEqual([m['ticks'] for m in result['prepared_months']],[2,2])
            self.assertEqual({e['month'] for e in events},{'2020-01','2020-02'})
            before=[sha256(p) for p in sorted(self.normalized.glob('*/manifest.json'))]
            result=bulk_prepare(self.raw,self.normalized,self.start,self.end,workers=2,confirm_local_research=True)
            self.assertEqual(result['prepared_months'],[])
            self.assertEqual(before,[sha256(p) for p in sorted(self.normalized.glob('*/manifest.json'))])
            fetch.assert_not_called()
        completed=subprocess.run([sys.executable,'-m','trading_lab.bulk_prepare','--raw',str(self.raw),'--normalized',str(self.normalized),'--start','2020-01-01','--end','2020-03-01','--normalize-only','--confirm-local-research'],capture_output=True,text=True,check=True)
        self.assertEqual(json.loads(completed.stdout),{'event':'complete','verified_months':2,'requested_months':2})
        self.assertFalse((self.raw/'.prepare.lock').exists())

    def test_provider_failure_never_retried(self):
        events=[]
        with patch('trading_lab.bulk_prepare.acquire',side_effect=RuntimeError('test provider failure')) as fetch:
            with self.assertRaisesRegex(RuntimeError,'provider failure'):
                bulk_prepare(self.raw,self.normalized,self.start,self.end,workers=2,confirm_local_research=True,progress=events.append)
            self.assertEqual(fetch.call_count,1)
            self.assertEqual(events,[{'event':'failed_download','source_month':'2019-12','error_type':'RuntimeError'}])
        self.assertFalse((self.raw/'.prepare.lock').exists())

    def test_missing_sidecar_stops_before_network(self):
        archive_path(self.raw,self.start).touch()
        with patch('trading_lab.bulk_prepare.acquire') as fetch:
            with self.assertRaisesRegex(ValueError,'incomplete raw provenance'):
                bulk_prepare(self.raw,self.normalized,self.start,self.end,confirm_local_research=True)
            fetch.assert_not_called()

    def test_repair_updates_append_only(self):
        path=self.root/'reviewed.json';a='histdata-xauusd-2020-01.zip';b='histdata-xauusd-2020-02.zip'
        spec={'source_sha256':'0'*64,'first_row':1,'length':2}
        path.write_text(json.dumps({a:spec}));old=refresh_repairs(path,{}, {a,b})
        path.write_text(json.dumps({a:spec,b:spec}));new=refresh_repairs(path,old,{a,b})
        self.assertEqual(set(new),{a,b})
        path.write_text(json.dumps({a:spec}))
        with self.assertRaisesRegex(ValueError,'must not be changed or removed'):
            refresh_repairs(path,new,{a,b})

    def test_normalize_only_never_downloads(self):
        with patch('trading_lab.bulk_prepare.acquire') as fetch:
            with self.assertRaisesRegex(ValueError,'normalize-only'):
                bulk_prepare(self.raw,self.normalized,self.start,self.end,normalize_only=True,confirm_local_research=True)
            fetch.assert_not_called()

    def test_requires_confirmation_and_worker_limit(self):
        with self.assertRaisesRegex(ValueError,'confirm'):
            bulk_prepare(self.raw,self.normalized,self.start,self.end)
        with self.assertRaisesRegex(ValueError,'workers'):
            bulk_prepare(self.raw,self.normalized,self.start,self.end,workers=5,confirm_local_research=True)


if __name__=='__main__':unittest.main()
