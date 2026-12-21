"""Plan missing XAUUSD months and prepare bounded, resumable local batches."""
from __future__ import annotations

import argparse
import json
import os
import re
import tempfile
import zipfile
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from trading_lab.acquire_histdata import acquire, HOST
from trading_lab.coverage import audit, month_after, months
from trading_lab.ingest import ingest, sha256
from trading_lab.repeat_repair import load_repairs


RIGHTS = 'Publicly offered for backtesting; local research only; redistribution rights not established'
SOURCE = 'HistData XAUUSD Generic ASCII tick archive'


def previous_month(day: date) -> date:
    return (day - timedelta(days=1)).replace(day=1)


def archive_path(root: Path, month: date) -> Path:
    return root / f'histdata-xauusd-{month:%Y-%m}.zip'


def record_path(path: Path) -> Path:
    return path.with_suffix('.download.json')


def source_url(month: date) -> str:
    return f'https://{HOST}/download-free-forex-historical-data/?/ascii/tick-data-quotes/xauusd/{month.year}/{month.month}'


def verify_archive(raw: Path, month: date) -> tuple[Path, str]:
    path = archive_path(raw, month)
    record = json.loads(record_path(path).read_text(encoding='utf-8-sig'))
    if (record['filename'] != path.name or record['source_url'] != source_url(month) or
            not record['rights_note'].strip() or
            not re.fullmatch(r'[0-9a-f]{64}', record['sha256']) or
            type(record['bytes']) is not int or path.stat().st_size != record['bytes']):
        raise ValueError(f'{path.name}: invalid acquisition record')
    stamp = datetime.fromisoformat(record['downloaded_at_utc'])
    if stamp.tzinfo is None or stamp.utcoffset() != timedelta(0):
        raise ValueError(f'{path.name}: acquisition timestamp must be UTC')
    if sha256(path) != record['sha256']:
        raise ValueError(f'{path.name}: acquisition hash mismatch')
    with zipfile.ZipFile(path) as archive:
        csv_names = [info.filename for info in archive.infolist()
                     if not info.is_dir() and info.filename.lower().endswith('.csv')]
        if csv_names != [f'DAT_ASCII_XAUUSD_T_{month:%Y%m}.csv']:
            raise ValueError(f'{path.name}: unexpected monthly CSV name')
    return path, record['sha256']


def plan(raw: Path, normalized: Path, start: date, end: date) -> dict:
    report = audit(normalized, start, end)
    items = []
    missing_raw = set()
    for row in report['months']:
        month = date.fromisoformat(row['month'] + '-01')
        item = {'month': row['month'], 'status': row['status']}
        if row['status'] == 'verified_files':
            item['utc_boundary_provenance_verified'] = row['utc_boundary_provenance_verified']
        elif row['status'] == 'invalid':
            item['error'] = row['error']
        elif row['status'] == 'missing':
            needed = []
            for source in (previous_month(month), month):
                path = archive_path(raw, source)
                rec = record_path(path)
                if path.is_file() and rec.is_file():
                    state = 'present_unverified'
                elif path.exists() or rec.exists():
                    state = 'incomplete_provenance'
                else:
                    state = 'missing'
                    missing_raw.add(source)
                needed.append({'source_month': source.isoformat()[:7], 'status': state})
            item['required_source_months'] = needed
            item['status'] = ('ready_to_verify' if all(n['status'] == 'present_unverified' for n in needed)
                              else 'blocked_raw')
        items.append(item)
    return {'start_inclusive': start.isoformat(), 'end_exclusive': end.isoformat(),
            'verified_months': report['verified_months'],
            'requested_months': report['requested_months'],
            'utc_boundary_provenance_unverified_months': report['utc_boundary_provenance_unverified_months'],
            'next_missing_source_month': min(missing_raw).isoformat()[:7] if missing_raw else None,
            'missing_source_months': sorted(d.isoformat()[:7] for d in missing_raw),
            'months': items, 'performance_evaluation_approved': False}


@contextmanager
def preparation_lock(raw: Path):
    raw.mkdir(parents=True, exist_ok=True)
    path = raw / '.prepare.lock'
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(fd, 'w') as stream:
            stream.write(str(os.getpid()))
        yield
    finally:
        path.unlink()


def write_record(path: Path, record: dict):
    target = record_path(path)
    if target.exists():
        raise FileExistsError(target)
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        draft = Path(temp) / 'record.json'
        draft.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
        if target.exists():
            raise FileExistsError(target)
        draft.rename(target)


def normalize_month(raw: Path, normalized: Path, month: date, *, gzip_level: int = 3,
                    repairs=None) -> dict:
    """Normalize one unique output using verified inputs; caller owns preparation lock."""
    repairs = repairs or {}
    inputs = dict(verify_archive(raw, source) for source in (previous_month(month), month))
    out = normalized / f'xauusd-{month:%Y-%m}'
    result = ingest(list(inputs), out, source_format='histdata-tick', source=SOURCE,
                    rights_note=RIGHTS, start=month, end=month_after(month),
                    expected_sha256=inputs, gzip_level=gzip_level,
                    repeat_repairs={path: repairs[path.name] for path in inputs if path.name in repairs})
    checked = audit(normalized, month, month_after(month))
    if not checked['all_month_files_verified']:
        raise ValueError(f'{out.name}: post-ingestion audit failed')
    return {'month': month.isoformat()[:7], 'ticks': result['tick_count'],
            'bars': result['bar_count'], 'gzip_compression_level': gzip_level}


def prepare(raw: Path, normalized: Path, start: date, end: date, *,
            download_next: bool = False, normalize_ready: int = 0,
            confirm_local_research: bool = False, gzip_level: int = 3,
            repair_spec: Path | None = None) -> dict:
    requested = list(months(start, end))
    repairs = load_repairs(repair_spec) if repair_spec else {}
    if repair_spec and not normalize_ready:
        raise ValueError('repair specification requires explicitly requested normalization')
    expected_names = {archive_path(raw, source).name for month in requested for source in (previous_month(month), month)}
    if not set(repairs).issubset(expected_names):
        raise ValueError('repair specification names an archive outside the requested source interval')
    if type(gzip_level) is not int or not 1 <= gzip_level <= 9:
        raise ValueError('gzip compression level must be an integer from 1 to 9')
    if not 0 <= normalize_ready <= 3:
        raise ValueError('normalize at most three UTC months per invocation')
    if (download_next or normalize_ready) and not confirm_local_research:
        raise ValueError('confirm permitted local research before acquiring or preparing data')
    if end > datetime.now(timezone.utc).date().replace(day=1):
        raise ValueError('only completed historical UTC months are supported')
    report = plan(raw, normalized, start, end)
    if not download_next and not normalize_ready:
        return report
    with preparation_lock(raw):
        report = plan(raw, normalized, start, end)
        if any(m['status'] == 'invalid' for m in report['months']):
            raise ValueError('invalid normalized data; investigate without overwriting')
        if any(n['status'] == 'incomplete_provenance' for m in report['months']
               for n in m.get('required_source_months', [])):
            raise ValueError('incomplete raw provenance; investigate before continuing')
        downloaded = None
        if download_next and report['next_missing_source_month']:
            month = date.fromisoformat(report['next_missing_source_month'] + '-01')
            destination = archive_path(raw, month)
            record = acquire(month.year, month.month, destination)
            write_record(destination, record)
            verify_archive(raw, month)
            downloaded = month.isoformat()[:7]
        prepared = []
        report = plan(raw, normalized, start, end)
        ready = {m['month'] for m in report['months'] if m['status'] == 'ready_to_verify'}
        for month in [m for m in requested if m.isoformat()[:7] in ready][:normalize_ready]:
            prepared.append(normalize_month(raw, normalized, month, gzip_level=gzip_level, repairs=repairs))
        return plan(raw, normalized, start, end) | {'downloaded_source_month': downloaded,
                                                    'prepared_months': prepared}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--raw', type=Path, default=Path('data/raw'))
    parser.add_argument('--normalized', type=Path, default=Path('data/normalized'))
    parser.add_argument('--start', type=date.fromisoformat, required=True)
    parser.add_argument('--end', type=date.fromisoformat, required=True)
    parser.add_argument('--download-next', action='store_true', help='Request at most one missing archive from the official site')
    parser.add_argument('--normalize-ready', type=int, default=0, help='Locally prepare up to three missing UTC months')
    parser.add_argument('--confirm-local-research', action='store_true')
    parser.add_argument('--repair-spec', type=Path, help='Explicit reviewed hash and row range for exact repeated blocks; no general sorting')
    parser.add_argument('--gzip-level', type=int, default=3, help='Compression level for new outputs; level 9 reproduces older compressed bytes.')
    args = parser.parse_args()
    print(json.dumps(prepare(args.raw, args.normalized, args.start, args.end,
                             download_next=args.download_next, normalize_ready=args.normalize_ready,
                             confirm_local_research=args.confirm_local_research, gzip_level=args.gzip_level, repair_spec=args.repair_spec), indent=2))


if __name__ == '__main__':
    main()
