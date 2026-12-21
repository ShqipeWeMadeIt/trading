"""Same-provider HistData M1 presence comparison, not independent quote validation."""
from __future__ import annotations

import argparse
import csv
import io
import json
import math
import re
import zipfile
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from trading_lab.coverage import audit, weekdays, month_after
from trading_lab.ingest import sha256


def compare(root: Path, archive: Path, year: int, expected_sha256: str) -> dict:
    if not re.fullmatch(r'[0-9a-f]{64}', expected_sha256) or sha256(archive) != expected_sha256:
        raise ValueError('M1 archive SHA-256 mismatch')
    start, end = date(year, 1, 1), date(year + 1, 1, 1)
    primary = audit(root, start, end)
    if primary['verified_months'] != 12 or primary['utc_boundary_provenance_unverified_months']:
        raise ValueError('require full verified tick year and boundary references')
    seen = {}
    buckets = defaultdict(set)
    rows = duplicates = reversals = 0
    previous = None
    member = f'DAT_ASCII_XAUUSD_M1_{year}.csv'
    with zipfile.ZipFile(archive) as z:
        if [x.filename for x in z.infolist() if x.filename.lower().endswith('.csv')] != [member]:
            raise ValueError('unexpected M1 archive CSV member')
        with z.open(member) as f:
            for row in csv.reader(io.TextIOWrapper(f, encoding='utf-8'), delimiter=';'):
                rows += 1
                if len(row) != 6 or not re.fullmatch(r'\d{8} \d{6}', row[0]):
                    raise ValueError('invalid M1 row shape')
                raw = datetime.strptime(row[0], '%Y%m%d %H%M%S')
                op, hi, lo, cl, volume = map(float, row[1:])
                if (raw.year != year or raw.second != 0 or not all(map(math.isfinite, (op, hi, lo, cl, volume)))
                        or not (0 < lo <= min(op, cl) <= max(op, cl) <= hi) or volume < 0):
                    raise ValueError('invalid M1 timestamp or bid OHLC')
                reversals += previous is not None and raw < previous
                previous = raw
                if raw in seen:
                    if seen[raw] != tuple(row):
                        raise ValueError('conflicting duplicate M1 timestamp')
                    duplicates += 1
                    continue
                seen[raw] = tuple(row)
                ts = raw + timedelta(hours=5)  # fixed UTC-05:00, no DST
                buckets[ts.date().isoformat()].add(f'{ts.hour:02}:{ts.minute // 15 * 15:02}')
    if not rows or sha256(archive) != expected_sha256:
        raise ValueError('empty or modified M1 archive')
    summaries = []
    expected = {f'{7+i//4:02}:{i%4*15:02}' for i in range(33)}
    for month in primary['months']:
        label = month['month']
        month_start = date.fromisoformat(label+'-01')
        missing = month['missing_expected_bar_times_utc']
        primary_missing = reference_missing = both_missing = reference_only = primary_only = 0
        differences = {}
        for d in weekdays(month_start, month_after(month_start)):
            key = d.isoformat()
            a = set(missing.get(key, []))
            b = expected - buckets[key]
            primary_missing += len(a)
            reference_missing += len(b)
            both_missing += len(a & b)
            reference_only += len(a - b)
            primary_only += len(b - a)
            if a or b:
                differences[key] = {'tick_missing': sorted(a), 'm1_missing': sorted(b)}
        summaries.append({'month': label, 'tick_missing_slots': primary_missing,
                          'm1_missing_slots': reference_missing, 'both_missing_slots': both_missing,
                          'm1_only_slots': reference_only, 'tick_only_slots': primary_only,
                          'incomplete_dates': differences})
    return {'year': year, 'archive_sha256': expected_sha256, 'physical_m1_rows': rows,
            'identical_duplicate_rows': duplicates, 'timestamp_reversals': reversals,
            **{k: sum(m[k] for m in summaries) for k in ('tick_missing_slots','m1_missing_slots','both_missing_slots','m1_only_slots','tick_only_slots')},
            'months': summaries, 'independent_source_certified': False, 'performance_evaluation_approved': False,
            'limitations': 'Same-provider bid M1 archive compared only by default-session M15 bucket presence. Identical duplicate rows are counted, not repaired; sequence is not used for trading. No price comparison, tick interpolation, calendar classification, or independent validation.'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, default=Path('data/normalized'))
    p.add_argument('--archive', type=Path, required=True)
    p.add_argument('--year', type=int, required=True)
    p.add_argument('--sha256', required=True)
    a = p.parse_args()
    print(json.dumps(compare(a.root, a.archive, a.year, a.sha256), indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
