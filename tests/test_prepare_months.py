import json
import tempfile
import unittest
import zipfile
from datetime import date
from pathlib import Path
from unittest.mock import patch

from trading_lab.ingest import sha256
from trading_lab.prepare_months import (archive_path, plan, preparation_lock, prepare,
                                        record_path, source_url, verify_archive, write_record)


class PreparationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.raw = self.root / 'raw'
        self.raw.mkdir()
        self.normalized = self.root / 'normalized'
        self.start, self.end = date(2020, 1, 1), date(2020, 2, 1)

    def archive(self, month, rows, record=True):
        path = archive_path(self.raw, month)
        with zipfile.ZipFile(path, 'w') as archive:
            archive.writestr(f'DAT_ASCII_XAUUSD_T_{month:%Y%m}.csv', rows)
        metadata = {'filename': path.name, 'source_url': source_url(month), 'bytes': path.stat().st_size,
                    'sha256': sha256(path), 'downloaded_at_utc': '2020-03-01T00:00:00+00:00',
                    'rights_note': 'synthetic fixture'}
        if record:
            write_record(path, metadata)
        return path, metadata

    def complete_pair(self):
        self.archive(date(2019, 12, 1), '20191231 200000000,100,101,0\n')
        self.archive(date(2020, 1, 1), '20200102 020000000,101,102,0\n')

    def test_plan_requires_previous_month_and_deduplicates(self):
        p = plan(self.raw, self.normalized, self.start, date(2020, 3, 1))
        self.assertEqual(p['missing_source_months'], ['2019-12','2020-01','2020-02'])
        self.assertEqual(p['next_missing_source_month'], '2019-12')

    def test_prepare_and_resume_includes_previous_archive(self):
        self.complete_pair()
        r = prepare(self.raw, self.normalized, self.start, self.end,
                    normalize_ready=1, confirm_local_research=True)
        self.assertEqual(r['verified_months'], 1)
        self.assertEqual(r['prepared_months'][0]['ticks'], 2)
        out = self.normalized / 'xauusd-2020-01'
        before = sha256(out / 'manifest.json')
        r = prepare(self.raw, self.normalized, self.start, self.end,
                    normalize_ready=1, confirm_local_research=True)
        self.assertEqual(r['prepared_months'], [])
        self.assertEqual(sha256(out / 'manifest.json'), before)

    def test_reviewed_exact_repeat_requires_explicit_spec_and_records_provenance(self):
        self.archive(date(2019,12,1),'20191231 200000000,100,101,0\n')
        a='20200102 020000000,101,102,0\n'; b='20200102 020100000,102,103,0\n'
        path, meta=self.archive(self.start,a+b+a+b)
        opts=dict(normalize_ready=1,confirm_local_research=True)
        with self.assertRaisesRegex(ValueError,'timestamps moved backwards'):
            prepare(self.raw,self.normalized,self.start,self.end,**opts)
        spec=self.root/'reviewed.json';spec.write_text(json.dumps({path.name:{'source_sha256':meta['sha256'],'first_row':1,'length':2}}))
        r=prepare(self.raw,self.normalized,self.start,self.end,repair_spec=spec,**opts)
        self.assertEqual(r['prepared_months'][0]['ticks'],3)
        m=json.loads((self.normalized/'xauusd-2020-01'/'manifest.json').read_text())
        self.assertEqual(m['inputs'][1]['verified_repeated_block_repair']['removed_rows'],2)
        self.assertEqual(sha256(path),meta['sha256'])

    def test_hash_tampering_stops_preparation(self):
        self.complete_pair()
        path = archive_path(self.raw, self.start)
        with path.open('ab') as stream:
            stream.write(b'bad')
        with self.assertRaises(ValueError):
            prepare(self.raw, self.normalized, self.start, self.end,
                    normalize_ready=1, confirm_local_research=True)
        self.assertFalse((self.normalized / 'xauusd-2020-01').exists())

    def test_missing_provenance_stops_even_download(self):
        self.archive(self.start, '20200102 020000000,101,102,0\n', record=False)
        with patch('trading_lab.prepare_months.acquire') as fetch:
            with self.assertRaises(ValueError):
                prepare(self.raw, self.normalized, self.start, self.end,
                        download_next=True, confirm_local_research=True)
            fetch.assert_not_called()

    def test_one_download_per_invocation(self):
        def fake_acquire(year, month, destination):
            self.assertEqual(destination, archive_path(self.raw, date(year, month, 1)))
            return self.archive(date(year, month, 1), '20191231 200000000,100,101,0\n', record=False)[1]
        with patch('trading_lab.prepare_months.acquire', side_effect=fake_acquire) as fetch:
            r = prepare(self.raw, self.normalized, self.start, self.end,
                        download_next=True, confirm_local_research=True)
            self.assertEqual(r['downloaded_source_month'], '2019-12')
            self.assertEqual(r['next_missing_source_month'], '2020-01')
            self.assertEqual(fetch.call_count, 1)
            verify_archive(self.raw, date(2019, 12, 1))

    def test_confirm_and_lock(self):
        with self.assertRaises(ValueError):
            prepare(self.raw, self.normalized, self.start, self.end, download_next=True)
        with self.assertRaises(ValueError):
            prepare(self.raw, self.normalized, self.start, self.end,
                    normalize_ready=4, confirm_local_research=True)
        with preparation_lock(self.raw):
            with self.assertRaises(FileExistsError):
                prepare(self.raw, self.normalized, self.start, self.end,
                        normalize_ready=1, confirm_local_research=True)
        self.assertFalse((self.raw / '.prepare.lock').exists())

    def test_invalid_normalized_data_never_overwritten(self):
        self.complete_pair()
        prepare(self.raw, self.normalized, self.start, self.end,
                normalize_ready=1, confirm_local_research=True)
        manifest = self.normalized / 'xauusd-2020-01' / 'manifest.json'
        manifest.write_text('{}')
        with self.assertRaises(ValueError):
            prepare(self.raw, self.normalized, self.start, self.end,
                    normalize_ready=1, confirm_local_research=True)
        self.assertEqual(json.loads(manifest.read_text()), {})


if __name__ == '__main__':
    unittest.main()
