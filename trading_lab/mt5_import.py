"""Validate a local demo export, preserve tick order and record timestamp evidence."""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from trading_lab.ingest import ingest, sha256

EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
TAG = re.compile(r'[A-Za-z0-9_-]{1,64}')
POSITIVE = 'contract_size point tick_size volume_min volume_max volume_step'.split()
NONNEGATIVE = 'tick_value_profit tick_value_loss volume_limit margin_initial margin_maintenance account_margin_call account_stopout'.split()
SIGNED = 'swap_long swap_short'.split()
INTEGERS = 'digits stops_level_points freeze_level_points trade_calc_mode swap_mode swap_rollover_3days account_leverage account_margin_mode account_stopout_mode'.split()
CURRENCIES = 'currency_base currency_profit currency_margin account_currency'.split()
FIXED = {'schema_version': '1', 'account_mode': 'demo', 'timestamp_basis': 'raw_terminal_epoch_milliseconds', 'copy_mode': 'COPY_TICKS_ALL', 'status': 'complete'}
OTHER = 'symbol raw_start_ms raw_end_exclusive_ms tick_rows snapshot_utc_seconds'.split()


def integer(s: str, lo=0, hi=2**63-1) -> int:
    if not re.fullmatch(r'[0-9]+', s):
        raise ValueError('expected unsigned integer')
    n = int(s)
    if not lo <= n <= hi:
        raise ValueError('integer outside allowed range')
    return n


def number(s: str) -> float:
    x = float(s)
    if not math.isfinite(x):
        raise ValueError('nonfinite number')
    return x


def rows(path: Path, header: list[str]):
    with path.open(encoding='utf-8-sig', newline='') as f:
        reader = csv.reader(f, strict=True)
        if next(reader, None) != header:
            raise ValueError(f'{path.name}: invalid header')
        for row in reader:
            if len(row) != len(header):
                raise ValueError(f'{path.name}: invalid row width')
            yield row


def specification(path: Path) -> dict:
    pairs = list(rows(path, ['key', 'value']))
    spec = dict(pairs)
    if not pairs or pairs[-1] != ['status', 'complete'] or len(spec) != len(pairs):
        raise ValueError('missing completion marker or duplicate specification key')
    required = set(FIXED) | set(OTHER + POSITIVE + NONNEGATIVE + SIGNED + INTEGERS + CURRENCIES)
    for d in range(7):
        key = f'session_count_{d}'
        required.add(key)
        for k in range(integer(spec.get(key, ''), 0, 31)):
            session = f'session_{d}_{k}'
            required.add(session)
            if not re.fullmatch(r'[0-9]+:[0-9]+', spec.get(session, '')):
                raise ValueError('invalid session clock')
            for endpoint in spec[session].split(':'):
                integer(endpoint, 0, 86400)
    if set(spec) != required or any(spec.get(k) != v for k, v in FIXED.items()):
        raise ValueError('unexpected/missing specification fields or non-demo export')
    if not re.fullmatch(r'XAUUSD[A-Za-z0-9._-]{0,40}', spec['symbol']):
        raise ValueError('expected XAUUSD symbol')
    for key in POSITIVE + NONNEGATIVE + SIGNED:
        value = number(spec[key])
        if (key in POSITIVE and value <= 0) or (key in NONNEGATIVE and value < 0):
            raise ValueError(f'invalid {key}')
    if float(spec['volume_min']) > float(spec['volume_max']):
        raise ValueError('invalid volume interval')
    for key in INTEGERS:
        integer(spec[key])
    if integer(spec['account_leverage']) == 0:
        raise ValueError('invalid leverage')
    for key in CURRENCIES:
        if not TAG.fullmatch(spec[key]):
            raise ValueError('invalid currency code')
    integer(spec['snapshot_utc_seconds'], 1)
    return spec


def utc(raw: int, offset: int) -> datetime:
    try:
        return EPOCH + timedelta(milliseconds=raw - 60_000 * offset)
    except OverflowError as exc:
        raise ValueError('timestamp outside supported range') from exc


def convert_bundle(directory: Path, tag: str, out: Path, *, source: str, rights_note: str,
                   offset_minutes: int, timestamp_evidence: str, month: date | None = None) -> dict:
    if not TAG.fullmatch(tag) or not all(s.strip() for s in (source, rights_note, timestamp_evidence)):
        raise ValueError('safe tag, source, rights note and timestamp evidence required')
    if type(offset_minutes) is not int or not -840 <= offset_minutes <= 840:
        raise ValueError('explicit UTC offset in minutes required')
    if out.exists():
        raise FileExistsError(out)
    inputs = {k: directory / f'{tag}_{k}.csv' for k in ('ticks', 'chunks', 'spec')}
    hashes = {k: sha256(p) for k, p in inputs.items()}
    spec = specification(inputs['spec'])
    start, end = (integer(spec[k], 1) for k in ('raw_start_ms', 'raw_end_exclusive_ms'))
    declared = integer(spec['tick_rows'], 1)
    if not 0 < end-start <= 31*86400_000:
        raise ValueError('invalid request interval')
    begin, finish = utc(start, offset_minutes), utc(end, offset_minutes)
    if month is not None:
        next_month = (month.replace(day=28) + timedelta(days=4)).replace(day=1)
        if month.day != 1 or begin != datetime.combine(month, datetime.min.time(), timezone.utc) or finish != datetime.combine(next_month, datetime.min.time(), timezone.utc):
            raise ValueError('normalization requires request covering exactly one full UTC calendar month')
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        work = Path(temp) / 'bundle'
        work.mkdir()
        tick_path = work / 'ticks.csv'
        total = count = empty = 0
        cursor = start
        previous = -1
        ticks = rows(inputs['ticks'], ['time_msc', 'bid', 'ask', 'flags'])
        chunks = rows(inputs['chunks'], ['from_ms', 'end_exclusive_ms', 'rows', 'error'])
        try:
            with tick_path.open('w', encoding='utf-8', newline='') as f:
                csvout = csv.writer(f, lineterminator='\n')
                csvout.writerow(['timestamp', 'bid', 'ask', 'flags'])
                for a, b, n, err in chunks:
                    low, high, n = integer(a), integer(b), integer(n, 0, 1_000_000)
                    if low != cursor or not low < high <= min(end, low+3600000) or integer(err) != 0:
                        raise ValueError('invalid or incomplete chunk ledger')
                    for _ in range(n):
                        row = next(ticks, None)
                        if row is None:
                            raise ValueError('missing declared ticks')
                        raw, bid, ask, flags = row
                        ms = integer(raw)
                        bid_num, ask_num = number(bid), number(ask)
                        if not low <= ms < high or ms < previous or not 0 < bid_num <= ask_num:
                            raise ValueError('invalid quote or unordered/out-of-chunk timestamp')
                        integer(flags, 0, 2**32-1)
                        csvout.writerow([utc(ms, offset_minutes).isoformat(timespec='milliseconds'), bid, ask, flags])
                        previous = ms
                    cursor, total, count, empty = high, total+n, count+1, empty+(n==0)
                if cursor != end or total != declared or next(ticks, None) is not None:
                    raise ValueError('ledger total, end boundary or tick count mismatch')
        finally:
            ticks.close()
            chunks.close()
        evidence = {'schema_version': 1, 'source': source, 'rights_note': rights_note, 'symbol': spec['symbol'],
                    'timestamp_offset_minutes_subtracted': offset_minutes, 'timestamp_evidence': timestamp_evidence,
                    'start_inclusive_utc': begin.isoformat(), 'end_exclusive_utc': finish.isoformat(),
                    'raw_sha256': hashes, 'converted_sha256': sha256(tick_path), 'tick_rows': total,
                    'chunks': count, 'empty_chunks': empty, 'current_specification_snapshot': spec,
                    'historical_completeness_certified': False, 'performance_evaluation_approved': False}
        if month is not None:
            target = work / 'normalized' / f'xauusd-{month:%Y-%m}'
            normalized = ingest([tick_path], target, source_format='utc-tick', source=source, rights_note=rights_note,
                                start=month, end=next_month, expected_sha256={tick_path:evidence['converted_sha256']}, gzip_level=3)
            normalized['mt5_export_provenance'] = evidence
            (target / 'manifest.json').write_text(json.dumps(normalized, indent=2, allow_nan=False)+'\n', encoding='utf-8')
        if any(sha256(p) != hashes[k] for k, p in inputs.items()):
            raise ValueError('raw input changed during conversion')
        (work / 'manifest.json').write_text(json.dumps(evidence, indent=2, allow_nan=False)+'\n', encoding='utf-8')
        if out.exists():
            raise FileExistsError(out)
        work.rename(out)
    return evidence


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--directory', type=Path, required=True)
    p.add_argument('--tag', required=True)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--source', required=True)
    p.add_argument('--rights-note', required=True)
    p.add_argument('--offset-minutes', type=int, required=True)
    p.add_argument('--timestamp-evidence', required=True)
    p.add_argument('--month', type=date.fromisoformat)
    p.add_argument('--confirm-local-research', action='store_true', required=True)
    a = p.parse_args()
    print(json.dumps(convert_bundle(a.directory, a.tag, a.out, source=a.source, rights_note=a.rights_note,
                                    offset_minutes=a.offset_minutes, timestamp_evidence=a.timestamp_evidence,
                                    month=a.month), indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
