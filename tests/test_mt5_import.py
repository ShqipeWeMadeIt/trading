import csv
import json
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import patch

from trading_lab import mt5_import as m


class ImportTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.root=Path(temp.name);self.out=self.root/'output'
        self.start=int(datetime(2023,3,1,tzinfo=timezone.utc).timestamp()*1000)
        self.end=self.start+7200000
        self.spec=dict(m.FIXED)
        self.spec.update({k:'1' for k in m.POSITIVE+m.NONNEGATIVE+m.INTEGERS})
        self.spec.update({k:'-0.8' for k in m.SIGNED})
        self.spec.update({k:'USD' for k in m.CURRENCIES})
        self.spec.update({f'session_count_{i}':'0' for i in range(7)})
        self.spec.update(symbol='XAUUSD.demo',raw_start_ms=str(self.start),raw_end_exclusive_ms=str(self.end),tick_rows='3',snapshot_utc_seconds='1700000000')
        self.chunks=[[self.start,self.start+3600000,3,0],[self.start+3600000,self.end,0,0]]
        self.ticks=[[self.start,'1900.00','1900.1',2],[self.start,'1900.00','1900.1',2],[self.start+3599999,'1900.01','1900.2',4]]

    def write(self):
        for name,header,rows in [('spec',['key','value'],[(k,v) for k,v in self.spec.items() if k!='status'] + ([('status',self.spec['status'])] if 'status' in self.spec else [])),('chunks',['from_ms','end_exclusive_ms','rows','error'],self.chunks),('ticks',['time_msc','bid','ask','flags'],self.ticks)]:
            with (self.root/f'demo_{name}.csv').open('w',newline='') as f:
                writer=csv.writer(f);writer.writerow(header);writer.writerows(rows)

    def convert(self,**kwargs):
        self.write()
        return m.convert_bundle(self.root,'demo',self.out,source='invented fixture',rights_note='synthetic only',offset_minutes=kwargs.pop('offset_minutes',0),timestamp_evidence='invented clock',**kwargs)

    def reject(self):
        with self.assertRaises((ValueError,FileExistsError)):
            self.convert()
        self.assertFalse(self.out.exists())

    def test_duplicates_flags_and_empty_chunk_preserved(self):
        result=self.convert(offset_minutes=120)
        with (self.out/'ticks.csv').open() as f:
            rows=list(csv.DictReader(f))
        self.assertEqual(len(rows),3);self.assertEqual(rows[0],rows[1]);self.assertEqual(rows[2]['flags'],'4')
        self.assertEqual(rows[0]['timestamp'],'2023-02-28T22:00:00.000+00:00')
        self.assertEqual(rows[2]['timestamp'],'2023-02-28T22:59:59.999+00:00')
        self.assertEqual(result['empty_chunks'],1);self.assertFalse(result['historical_completeness_certified'])
        self.assertEqual(result,json.loads((self.out/'manifest.json').read_text()))
        with self.assertRaises(FileExistsError): self.convert()

    def test_month_requires_exact_bounds(self):
        with self.assertRaises(ValueError): self.convert(month=date(2023,3,1))
        self.assertFalse(self.out.exists())

    def test_full_month_normalization_provenance(self):
        self.end=self.start+31*86400000
        self.spec['raw_end_exclusive_ms']=str(self.end)
        self.chunks.extend([[a,a+3600000,0,0] for a in range(self.start+7200000,self.end,3600000)])
        result=self.convert(month=date(2023,3,1))
        manifest=json.loads((self.out/'normalized/xauusd-2023-03/manifest.json').read_text())
        self.assertEqual(manifest['tick_count'],2)
        self.assertEqual(manifest['mt5_export_provenance'],result)
        self.assertEqual(manifest['consecutive_exact_duplicates_removed'],1)

    def test_no_completion(self): del self.spec['status']; self.reject()
    def test_live_mode(self): self.spec['account_mode']='real'; self.reject()
    def test_unknown_spec_field(self): self.spec['login']='123'; self.reject()
    def test_partial_chunk_error(self): self.chunks[0][3]=4403; self.reject()
    def test_missing_chunk(self): self.chunks.pop(); self.reject()
    def test_overlapping_chunks(self): self.chunks[1][0]-=1; self.reject()
    def test_missing_tick(self): self.ticks.pop(); self.reject()
    def test_extra_tick(self): self.ticks.append(self.ticks[-1]); self.reject()
    def test_wrong_declared_count(self): self.spec['tick_rows']='4'; self.reject()
    def test_end_exclusive(self): self.ticks[-1][0]=self.start+3600000; self.reject()
    def test_unordered(self): self.ticks[0][0]+=1; self.reject()
    def test_zero_price(self): self.ticks[0][1]='0'; self.reject()
    def test_crossed_price(self): self.ticks[0][2]='1'; self.reject()
    def test_nonfinite_price(self): self.ticks[0][2]='nan'; self.reject()
    def test_invalid_flags(self): self.ticks[0][3]=-1; self.reject()
    def test_changed_input(self):
        real=m.sha256
        def changed(path):
            digest=real(path)
            if path.name=='ticks.csv':
                (self.root/'demo_ticks.csv').write_text('changed')
            return digest
        with patch.object(m,'sha256',side_effect=changed): self.reject()


if __name__=='__main__':unittest.main()
