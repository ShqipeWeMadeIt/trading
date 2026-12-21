"""Read-only Forexite minute archive cross-check of missing HistData session slots."""
from __future__ import annotations

import argparse
import csv
import io
import json
import math
import re
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path

from trading_lab.coverage import audit, month_after
from trading_lab.ingest import sha256

HEADER = ['<TICKER>', '<DTYYYYMMDD>', '<TIME>', '<OPEN>', '<HIGH>', '<LOW>', '<CLOSE>']


def compare_day(root: Path, archive: Path, day: date, expected_sha256: str) -> dict:
    if not re.fullmatch(r'[0-9a-f]{64}', expected_sha256) or sha256(archive) != expected_sha256:
        raise ValueError('Forexite archive SHA-256 mismatch')
    if day.weekday() >= 5:
        raise ValueError('weekday sample required')
    month = day.replace(day=1)
    checked = audit(root, month, month_after(month))['months'][0]
    if checked['status'] != 'verified_files' or not checked['utc_boundary_provenance_verified']:
        raise ValueError('primary month must be verified with boundary provenance')
    missing = checked['missing_expected_bar_times_utc'].get(day.isoformat(), [])
    counts = {slot: {'interior_minutes': 0, 'nonflat_interior_minutes': 0} for slot in missing}
    member = day.strftime('%d%m%y')+'.txt'
    previous = None
    n = 0
    with zipfile.ZipFile(archive) as z:
        if [x.filename for x in z.infolist()] != [member]:
            raise ValueError('unexpected Forexite archive member')
        with z.open(member) as f:
            reader = csv.reader(io.TextIOWrapper(f, encoding='ascii'))
            if next(reader, None) != HEADER:
                raise ValueError('unexpected Forexite CSV header')
            for row in reader:
                if not row or row[0] != 'XAUUSD':
                    continue
                if len(row) != 7 or not re.fullmatch(r'\d{8}',row[1]) or not re.fullmatch(r'\d{6}',row[2]):
                    raise ValueError('invalid Forexite XAUUSD row')
                raw = datetime.strptime(row[1]+row[2], '%Y%m%d%H%M%S')
                lo_day = datetime.combine(day, datetime.min.time())
                op, hi, lo, cl = map(float,row[3:])
                if (raw.second or not lo_day <= raw <= lo_day+timedelta(days=1)
                        or previous is not None and raw <= previous
                        or not all(map(math.isfinite,(op,hi,lo,cl))) or not 0 < lo <= min(op,cl) <= max(op,cl) <= hi):
                    raise ValueError('invalid or out-of-order Forexite XAUUSD minute')
                previous = raw
                n += 1
                utc = raw - timedelta(hours=1)  # archive catalog explicitly GMT+1
                slot = f'{utc.hour:02}:{utc.minute//15*15:02}'
                # Avoid the exact quarter-hour boundary: timestamps may denote bar end,
                # and a flat carried-forward bar is not evidence of an active market.
                if utc.date() == day and utc.minute%15 and slot in counts:
                    counts[slot]['interior_minutes'] += 1
                    counts[slot]['nonflat_interior_minutes'] += hi > lo
    if not n or sha256(archive) != expected_sha256:
        raise ValueError('no XAUUSD or modified archive')
    return {'date':day.isoformat(),'archive_sha256':expected_sha256,'xauusd_rows':n,
            'missing_tick_slots':len(missing),
            'missing_slots_with_nonflat_reference_minutes':sum(c['nonflat_interior_minutes']>0 for c in counts.values()),
            'slots':counts,'independent_source_certified':False,'performance_evaluation_approved':False,
            'limitations':'Public different-provider minute records only; actual feed lineage, timestamp convention, price side and execution accuracy not independently certified. Nonflat minutes are indicative corroboration of quote movement, not synchronized bid/ask tick recovery. No price outcomes or strategy results evaluated.'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=Path('data/normalized'))
    p.add_argument('--archive',type=Path,required=True)
    p.add_argument('--day',type=date.fromisoformat,required=True)
    p.add_argument('--sha256',required=True)
    a=p.parse_args()
    print(json.dumps(compare_day(a.root,a.archive,a.day,a.sha256),indent=2,allow_nan=False))


if __name__=='__main__':main()
