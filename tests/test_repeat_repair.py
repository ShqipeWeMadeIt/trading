import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from trading_lab.ingest import ingest, sha256
from trading_lab.repeat_repair import RepeatRepair, load_repairs


class RepeatRepairTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.root=Path(temp.name)
        self.raw=self.root/'histdata-xauusd-2019-10.zip'
        self.a='20191027 190000393,100,101,0\n';self.b='20191027 195959752,101,102,0\n';self.c='20191027 200000000,102,103,0\n'

    def write(self, text):
        import zipfile
        with zipfile.ZipFile(self.raw,'w') as archive:archive.writestr('ticks.csv',text)
        return RepeatRepair(sha256(self.raw),1,2)

    def ingest(self, name, repair=None):
        return ingest([self.raw],self.root/name,source_format='histdata-tick',source='synthetic',rights_note='invented fixture',start=date(2019,10,1),end=date(2019,11,1),repeat_repairs={self.raw:repair} if repair else None)

    def test_strict_default_and_opt_in_exact_repeat(self):
        repair=self.write(self.a+self.b+self.a+self.b+self.c)
        with self.assertRaisesRegex(ValueError,'timestamps moved backwards'):self.ingest('strict')
        result=self.ingest('repaired',repair)
        self.assertEqual(result['tick_count'],3)
        self.assertEqual(result['inputs'][0]['rows'],5)
        self.assertEqual(result['inputs'][0]['verified_repeated_block_repair']['removed_rows'],2)
        self.assertEqual(result['inputs'][0]['verified_repeated_block_repair']['source_sha256'],sha256(self.raw))
        self.assertFalse((self.root/'strict').exists())

    def test_nonidentical_volume_refused(self):
        repair=self.write(self.a+self.b+self.a.replace(',0\n',',1\n')+self.b+self.c)
        with self.assertRaisesRegex(ValueError,'differs'):self.ingest('invalid',repair)
        self.assertFalse((self.root/'invalid').exists())

    def test_wrong_hash_refused(self):
        self.write(self.a+self.b+self.a+self.b+self.c)
        with self.assertRaisesRegex(ValueError,'hash mismatch'):self.ingest('invalid',RepeatRepair('0'*64,1,2))

    def test_truncation_refused(self):
        repair=self.write(self.a+self.b+self.a)
        with self.assertRaisesRegex(ValueError,'truncated'):self.ingest('invalid',repair)
        self.assertFalse((self.root/'invalid').exists())

    def test_other_reversal_still_refused(self):
        repair=self.write(self.a+self.b+self.a+self.b+self.c+self.a)
        with self.assertRaisesRegex(ValueError,'timestamps moved backwards'):self.ingest('invalid',repair)

    def test_load_spec(self):
        repair=self.write(self.a+self.b+self.a+self.b+self.c)
        path=self.root/'repair.json';path.write_text(json.dumps({self.raw.name:{'source_sha256':repair.source_sha256,'first_row':1,'length':2}}))
        self.assertEqual(load_repairs(path),{self.raw.name:repair})
        path.write_text('{"'+self.raw.name+'":{},"'+self.raw.name+'":{}}')
        with self.assertRaisesRegex(ValueError,'duplicate key'):load_repairs(path)


if __name__=='__main__':unittest.main()
