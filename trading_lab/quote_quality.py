"""Read-only normalized quote density and session-gap diagnostics; no strategy evaluation."""
from __future__ import annotations

import argparse
import csv
import gzip
import json
import math
from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from statistics import median

from trading_lab.baseline import read_csv
from trading_lab.coverage import audit, month_after, months, weekdays
from trading_lab.ingest import floor_bar, sha256, tick_csv_sha256

UTC = timezone.utc
SESSION_START, SESSION_END = time(7), time(15)


def scan_month(folder: Path, month: date, checked: dict) -> dict:
    """Recount immutable normalized ticks and inspect weekday 07:00–15:00 UTC interiors."""
    end = month_after(month)
    manifest_path = folder / 'manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    tick_path, bar_path = folder / 'ticks.csv.gz', folder / 'mid_m15.csv'
    expected_bars = {b.timestamp for b in read_csv(bar_path)}
    decoded_hash = tick_csv_sha256(tick_path)
    if manifest.get('normalized_tick_csv_sha256', decoded_hash) != decoded_hash:
        raise ValueError('decoded normalized CSV hash mismatch')
    daily = {d: {'date': d.isoformat(), 'ticks': 0, 'bars': set(), 'first': None, 'last': None,
                 'internal_gaps_over_60s': 0, 'max_internal_gap_seconds': None,
                 'spreads': Counter(), 'spread_sum': 0.0}
             for d in weekdays(month, end)}
    count = gaps = 0
    previous = None
    bars = set()
    spreads = Counter()
    spread_sum = 0.0
    with gzip.open(tick_path, 'rt', encoding='utf-8', newline='') as stream:
        reader = csv.reader(stream)
        if next(reader, None) != ['timestamp', 'bid', 'ask']:
            raise ValueError('expected normalized timestamp,bid,ask CSV')
        for row in reader:
            if len(row) != 3:
                raise ValueError('invalid normalized tick row')
            ts = datetime.fromisoformat(row[0])
            bid, ask = float(row[1]), float(row[2])
            if (ts.tzinfo is None or ts.utcoffset() != timedelta(0) or not month <= ts.date() < end
                    or (previous is not None and ts < previous)
                    or not (math.isfinite(bid) and math.isfinite(ask) and 0 < bid <= ask)):
                raise ValueError('invalid, unordered or out-of-period normalized tick')
            if previous is not None:
                gaps += (ts - previous).total_seconds() > 60
            previous = ts
            count += 1
            bucket = floor_bar(ts)
            bars.add(bucket)
            spread = ask - bid
            spread_sum += spread
            rounded_spread = round(spread, 6)
            spreads[rounded_spread] += 1
            d = daily.get(ts.date())
            if d is None or not SESSION_START <= ts.time() < SESSION_END:
                continue
            d['ticks'] += 1
            d['spreads'][rounded_spread] += 1
            d['spread_sum'] += spread
            d['bars'].add(bucket)
            if d['last'] is not None:
                gap = (ts - d['last']).total_seconds()
                d['internal_gaps_over_60s'] += gap > 60
                d['max_internal_gap_seconds'] = max(d['max_internal_gap_seconds'] or 0, gap)
            else:
                d['first'] = ts
            d['last'] = ts
    if not math.isfinite(spread_sum):
        raise ValueError('nonfinite aggregate spread')
    if count != checked['ticks'] or bars != expected_bars or gaps != checked['gap_count_over_60_seconds_including_closures']:
        raise ValueError('recounted ticks, bar timestamps or gap count disagree with audited dataset')
    for path, key in ((manifest_path, 'manifest_sha256'), (tick_path, 'tick_sha256'), (bar_path, 'bar_sha256')):
        if sha256(path) != checked[key]:
            raise ValueError('audited file modified during diagnostic')
    days = []
    for day, d in daily.items():
        first, last = d.pop('first'), d.pop('last')
        d['observed_m15_bars'] = len(d.pop('bars'))
        daily_spreads, daily_sum = d.pop('spreads'), d.pop('spread_sum')
        daily_mode, daily_mode_count = min(daily_spreads.items(), key=lambda item: (-item[1], item[0])) if daily_spreads else (None, 0)
        d['mean_spread_price_units'] = daily_sum / d['ticks'] if d['ticks'] else None
        d['modal_spread_rounded_6dp'] = daily_mode
        d['modal_spread_fraction'] = daily_mode_count / d['ticks'] if d['ticks'] else None
        d['leading_seconds_without_quote'] = (first - datetime.combine(day, SESSION_START, UTC)).total_seconds() if first else None
        d['trailing_seconds_after_last_quote'] = (datetime.combine(day, SESSION_END, UTC) - last).total_seconds() if last else None
        days.append(d)
    positive = [d['ticks'] for d in days if d['ticks']]
    complete = [d['ticks'] for d in days if d['observed_m15_bars'] == 32]
    mode, mode_count = min(spreads.items(), key=lambda item: (-item[1], item[0]))
    return {'month': month.isoformat()[:7], 'status': 'scanned', 'source': checked['source'],
            'manifest_sha256': checked['manifest_sha256'], 'tick_sha256': checked['tick_sha256'],
            'decoded_tick_sha256': decoded_hash, 'bar_sha256': checked['bar_sha256'],
            'ticks': count, 'm15_bars': len(bars), 'ticks_per_observed_m15_bar': count / len(bars),
            'all_quote_gaps_over_60s_including_closures': gaps,
            'mean_spread_price_units': spread_sum / count, 'modal_spread_rounded_6dp': mode,
            'modal_spread_fraction': mode_count / count,
            'weekdays': len(days), 'weekdays_with_session_quotes': len(positive),
            'weekdays_with_all_32_interior_bars': len(complete),
            'median_session_ticks_nonempty_weekdays': median(positive) if positive else None,
            'median_session_ticks_all_32_bar_weekdays': median(complete) if complete else None,
            'session_internal_gaps_over_60s': sum(d['internal_gaps_over_60s'] for d in days),
            'weekday_sessions': days}


def diagnose(root: Path, start: date, end: date, *, flag_fraction: float = 0.4) -> dict:
    if not math.isfinite(flag_fraction) or not 0 < flag_fraction < 1:
        raise ValueError('flag_fraction must be strictly between zero and one')
    checked = audit(root, start, end)
    rows, flags, daily_flags = [], [], []
    previous_session = None
    for month, base in zip(months(start, end), checked['months']):
        row = {'month': base['month'], 'status': base['status']}
        if base.get('error'):
            row['reason'] = base['error']
        if base['status'] == 'verified_files':
            try:
                row = scan_month(root / ('xauusd-' + base['month']), month, base)
            except (OSError, EOFError, ValueError, TypeError, KeyError, csv.Error, OverflowError) as exc:
                row.update(status='invalid', reason=str(exc))
        if rows and rows[-1]['status'] == row['status'] == 'scanned':
            prior = rows[-1]
            for field in ('ticks_per_observed_m15_bar', 'median_session_ticks_all_32_bar_weekdays'):
                a, b = prior[field], row[field]
                if a is not None and a > 0 and b is not None:
                    change = b / a - 1
                    if abs(change) >= flag_fraction:
                        flags.append({'from_month': prior['month'], 'to_month': row['month'], 'metric': field,
                                      'previous': a, 'current': b, 'fractional_change': change})
        # Only immediately neighboring weekday sessions with all 32 interior bars.
        # Empty/incomplete sessions and missing months break the comparison chain.
        if row['status'] != 'scanned':
            previous_session = None
        else:
            for day in row['weekday_sessions']:
                if day['observed_m15_bars'] != 32:
                    previous_session = None
                    continue
                if previous_session is not None:
                    change = day['ticks'] / previous_session['ticks'] - 1
                    if abs(change) >= flag_fraction:
                        daily_flags.append({'from_date': previous_session['date'], 'to_date': day['date'],
                                            'previous_session_ticks': previous_session['ticks'],
                                            'current_session_ticks': day['ticks'], 'fractional_change': change})
                previous_session = day
        rows.append(row)
    return {'start_inclusive': start.isoformat(), 'end_exclusive': end.isoformat(),
            'session_utc': '[07:00,15:00) weekdays; 32 interior M15 bars; not the 33-bar cutoff audit',
            'diagnostic_flag_fraction': flag_fraction, 'scanned_months': sum(r['status']=='scanned' for r in rows),
            'flags': flags, 'daily_flags': daily_flags, 'months': rows, 'performance_evaluation_approved': False,
            'limitations': 'Recounts normalized quotes, not vendor completeness. No gap spanning session boundaries is counted internally; edge times are reported separately. Empty weekdays are not assumed holidays. Adjacent-month and neighboring complete weekday session density changes are review flags, not data rejection or causation; no independent source or execution proof.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path('data/normalized'))
    parser.add_argument('--start', type=date.fromisoformat, required=True)
    parser.add_argument('--end', type=date.fromisoformat, required=True)
    parser.add_argument('--flag-fraction', type=float, default=0.4)
    args = parser.parse_args()
    print(json.dumps(diagnose(args.root, args.start, args.end, flag_fraction=args.flag_fraction), indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
