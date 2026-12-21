import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from trading_lab.coverage import audit
from trading_lab.ingest import ingest
from trading_lab.partition_inventory import inventory,summarize


class PartitionInventoryTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.root=Path(temp.name)
        self.start,self.end=date(2016,1,1),date(2016,2,1)

    def dataset(self):
        raw=self.root/'fixture.csv';raw.write_text('timestamp,bid,ask\n2016-01-04T07:00:00+00:00,100,101\n')
        out=self.root/'xauusd-2016-01'
        ingest([raw],out,source_format='utc-tick',source='synthetic',rights_note='invented fixture',start=self.start,end=self.end)
        return out

    def test_exact_identity_is_stable_and_manifest_bound(self):
        out=self.dataset()
        first=summarize(audit(self.root,self.start,self.end),'synthetic')
        self.assertIsNotNone(first['complete_partition_file_identity_sha256'])
        self.assertEqual(first,summarize(audit(self.root,self.start,self.end),'synthetic'))
        self.assertFalse(first['performance_evaluation_approved'])
        p=out/'manifest.json';m=json.loads(p.read_text());m['rights_note']='changed synthetic note';p.write_text(json.dumps(m))
        second=summarize(audit(self.root,self.start,self.end),'synthetic')
        self.assertNotEqual(first['complete_partition_file_identity_sha256'],second['complete_partition_file_identity_sha256'])

    def test_missing_and_invalid_never_have_full_identity(self):
        out=self.dataset()
        missing=summarize(audit(self.root,self.start,date(2016,3,1)),'synthetic')
        self.assertIsNone(missing['complete_partition_file_identity_sha256'])
        (out/'ticks.csv.gz').write_bytes(b'tamper')
        invalid=summarize(audit(self.root,self.start,self.end),'synthetic')
        self.assertIsNone(invalid['complete_partition_file_identity_sha256'])
        self.assertEqual(invalid['invalid_months'],['2016-01'])

    def test_unverified_boundary_prevents_identity(self):
        out=self.dataset()
        p=out/'manifest.json';m=json.loads(p.read_text());m['source_format']='histdata-tick';p.write_text(json.dumps(m))
        result=summarize(audit(self.root,self.start,self.end),'synthetic')
        self.assertEqual(result['verified_months'],1)
        self.assertEqual(result['utc_boundary_provenance_unverified_months'],['2016-01'])
        self.assertIsNone(result['complete_partition_file_identity_sha256'])
        self.assertFalse(result['performance_evaluation_approved'])

    def test_fixed_partitions_never_approve_performance(self):
        r=inventory(self.root)
        self.assertEqual([p['requested_months'] for p in r['partitions']],[60,36,24])
        self.assertFalse(r['performance_evaluation_approved'])
        self.assertFalse(r['all_partition_files_verified'])
        self.assertTrue(all(p['complete_partition_file_identity_sha256'] is None for p in r['partitions']))


if __name__=='__main__':unittest.main()
