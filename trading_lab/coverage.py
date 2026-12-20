"""Audit local normalized XAUUSD datasets against an explicit multi-year interval."""
from __future__ import annotations

import argparse
import csv
import json
import re
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

from trading_lab.baseline import read_csv
from trading_lab.ingest import sha256


def month_after(day: date) -> date:
    return date(day.year + (day.month == 12), day.month % 12 + 1, 1)


def months(start: date, end: date):
    if start.day != 1 or end.day != 1 or start >= end:
        raise ValueError('require increasing first-of-month UTC dates')
    while start < end:
        yield start
        start = month_after(start)


def weekdays(start, end):
    return [start + timedelta(days=i) for i in range((end - start).days)
            if (start + timedelta(days=i)).weekday() < 5]


def load_calendar(path: Path, start: date, end: date) -> dict:
    """Optional reviewed UTC calendar: every weekday explicitly classified."""
    calendar = {}
    with path.open(newline='', encoding='utf-8-sig') as file:
        reader = csv.DictReader(file)
        if not {'date', 'status', 'source'}.issubset(reader.fieldnames or []):
            raise ValueError('calendar requires date,status,source')
        for r in reader:
            d = date.fromisoformat(r['date'])
            if (d in calendar or d.weekday() >= 5 or not start <= d < end or
                    r['status'] not in ('full', 'closed', 'partial') or not r['source'].strip()):
                raise ValueError('invalid, duplicate or unproven calendar date')
            calendar[d] = r['status']
    if set(calendar) != set(weekdays(start, end)):
        raise ValueError('calendar must classify every requested UTC weekday')
    return calendar


def audit(root: Path, start: date, end: date, calendar_path: Path | None = None) -> dict:
    requested = list(months(start, end))
    calendar = load_calendar(calendar_path, start, end) if calendar_path else None
    results = []
    raw_hashes = set()
    for month in requested:
        nxt = month_after(month)
        label = month.isoformat()[:7]
        folder = root / ('xauusd-' + label)
        row = {'month': label, 'status': 'missing', 'ticks': 0, 'bars': 0}
        days = weekdays(month, nxt)
        row['weekdays'] = len(days)
        expected = [d for d in days if calendar is None or calendar[d] == 'full']
        row['expected_full_sessions'] = len(expected)
        row['complete_expected_sessions'] = 0
        row['incomplete_expected_dates'] = [d.isoformat() for d in expected]
        if not folder.exists():
            results.append(row)
            continue
        try:
            manifest = json.loads((folder / 'manifest.json').read_text(encoding='utf-8'))
            if (manifest['schema_version'] != 1 or manifest['symbol'] != 'XAUUSD' or
                manifest['start_inclusive'] != month.isoformat() or manifest['end_exclusive'] != nxt.isoformat() or
                manifest['output_timezone'] != 'UTC' or
                manifest.get('source_format') not in ('utc-tick', 'histdata-tick') or
                manifest['quote_price_type'] != 'bid/ask ticks; arithmetic midpoint OHLC' or
                not manifest['source'].strip() or not manifest['rights_note'].strip() or
                type(manifest['tick_count']) is not int or manifest['tick_count'] <= 0):
                raise ValueError('incompatible manifest or interval')
            digest = {}
            for name in ('ticks.csv.gz', 'mid_m15.csv'):
                digest[name] = sha256(folder / name)
                if digest[name] != manifest['outputs'][name]:
                    raise ValueError(f'{name} hash mismatch')
            bars = read_csv(folder / 'mid_m15.csv')
            if len(bars) != manifest['bar_count']:
                raise ValueError('bar count mismatch')
            if any(not month <= b.timestamp.date() < nxt for b in bars):
                raise ValueError('bar outside UTC month')
            times = {b.timestamp for b in bars}
            observed = {b.timestamp.date() for b in bars}
            missing_by_date = {}
            for d in expected:
                session = [datetime.combine(d, time(7), timezone.utc) + i * timedelta(minutes=15)
                           for i in range(33)]
                missing = [ts.strftime('%H:%M') for ts in session if ts not in times]
                if missing:
                    missing_by_date[d.isoformat()] = missing
            complete = [d for d in expected if d.isoformat() not in missing_by_date]
            raw_inputs = manifest['inputs']
            if not raw_inputs or any(not re.fullmatch(r'[0-9a-f]{64}', item['sha256']) for item in raw_inputs):
                raise ValueError('missing raw provenance')
            gap_count = manifest['gap_count_over_60_seconds_including_market_closures']
            if manifest['tick_count'] < len(bars) or type(gap_count) is not int or gap_count < 0:
                raise ValueError('inconsistent manifest counts')
            raw_hashes.update(item['sha256'] for item in raw_inputs)
            boundary_verified = True
            if manifest.get('source_format') == 'histdata-tick':
                previous = (month - timedelta(days=1)).replace(day=1)
                expected_names = {f'histdata-xauusd-{d:%Y-%m}.zip' for d in (previous, month)}
                boundary_verified = expected_names.issubset({i['file'] for i in raw_inputs})
            row.update(status='verified_files', ticks=manifest['tick_count'], bars=len(bars),
                       source=manifest['source'], utc_boundary_provenance_verified=boundary_verified, manifest_sha256=sha256(folder / 'manifest.json'),
                       tick_sha256=digest['ticks.csv.gz'], bar_sha256=digest['mid_m15.csv'],
                       complete_expected_sessions=len(complete),
                       incomplete_expected_dates=list(missing_by_date),
                       missing_expected_bar_times_utc=missing_by_date,
                       absent_weekdays=[d.isoformat() for d in days if d not in observed],
                       gap_count_over_60_seconds_including_closures=gap_count)
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            row.update(status='invalid', error=str(exc))
        results.append(row)
    summaries = {}
    for row in results:
        y = row['month'][:4]
        year = summaries.setdefault(y, {'requested_months': 0, 'verified_months': 0, 'ticks': 0,
                                         'expected_full_sessions': 0, 'complete_expected_sessions': 0})
        year['requested_months'] += 1
        year['verified_months'] += row['status'] == 'verified_files'
        for key in ('ticks', 'expected_full_sessions', 'complete_expected_sessions'):
            year[key] += row[key]
    verified = sum(r['status'] == 'verified_files' for r in results)
    complete = all(not r['incomplete_expected_dates'] for r in results)
    boundary_unverified = [r['month'] for r in results if r['status'] == 'verified_files'
                           and not r['utc_boundary_provenance_verified']]
    return {'start_inclusive': start.isoformat(), 'end_exclusive': end.isoformat(),
            'calendar_sha256': sha256(calendar_path) if calendar_path else None,
            'requested_months': len(requested), 'verified_months': verified,
            'missing_months': [r['month'] for r in results if r['status'] == 'missing'],
            'invalid_months': [r['month'] for r in results if r['status'] == 'invalid'],
            'unique_raw_input_hashes': len(raw_hashes),
            'utc_boundary_provenance_unverified_months': boundary_unverified,
            'all_month_files_verified': verified == len(requested),
            'all_expected_session_bars_present': complete and verified == len(requested),
            'calendar_supplied': calendar is not None,
            'ready_for_independent_review': complete and verified == len(requested) and calendar is not None and not boundary_unverified,
            'performance_evaluation_approved': False,
            'limitations': 'Integrity and bar presence only; UTC boundary check is based on manifest archive filenames, not raw content; tick counts from manifest; no independent source, licensing, calendar-authority or complete tick validation. Closed/partial dates require review. No performance approval.',
            'by_year': summaries, 'months': results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path('data/normalized'))
    parser.add_argument('--start', type=date.fromisoformat, required=True)
    parser.add_argument('--end', type=date.fromisoformat, required=True)
    parser.add_argument('--calendar', type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.root, args.start, args.end, args.calendar), indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
