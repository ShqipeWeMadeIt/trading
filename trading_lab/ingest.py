"""Normalize local, authorized bid/ask tick exports; never connects to a broker."""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import math
import re
import tempfile
import zipfile
from contextlib import contextmanager
from dataclasses import asdict
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

from trading_lab.repeat_repair import RepeatRepair, checked_rows


UTC = timezone.utc
EST_FIXED = timezone(timedelta(hours=-5))
STEP = timedelta(minutes=15)
HISTDATA_TIMESTAMP = re.compile(r'[0-9]{8} [0-9]{9}')


def sha256(path: Path) -> str:
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def tick_csv_sha256(path: Path) -> str:
    """Hash decoded normalized CSV bytes regardless of gzip compression settings."""
    with gzip.open(path, 'rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


@contextmanager
def raw_text(path: Path):
    if path.suffix.lower() == '.zip':
        with zipfile.ZipFile(path) as archive:
            entries = [item for item in archive.infolist() if not item.is_dir() and item.filename.lower().endswith('.csv')]
            if len(entries) != 1:
                raise ValueError(f'{path.name}: expected exactly one CSV in archive')
            with archive.open(entries[0]) as binary, io.TextIOWrapper(binary, encoding='utf-8-sig', newline='') as stream:
                yield stream
    elif path.suffix.lower() == '.csv':
        with path.open(encoding='utf-8-sig', newline='') as stream:
            yield stream
    else:
        raise ValueError(f'{path.name}: expected CSV or ZIP')


def parsed_ticks(path: Path, source_format: str, repair: RepeatRepair | None = None):
    with raw_text(path) as stream:
        if source_format == 'histdata-tick':
            reader = csv.reader(stream)
            numbered = checked_rows(reader, repair) if repair is not None else enumerate(reader, 1)
            for i, row in numbered:
                try:
                    if len(row) != 4 or HISTDATA_TIMESTAMP.fullmatch(row[0]) is None:
                        raise ValueError('expected DateTime,Bid,Ask,Volume and millisecond timestamp')
                    ts = datetime.fromisoformat(row[0][:15] + '.' + row[0][15:]).replace(tzinfo=EST_FIXED).astimezone(UTC)
                    yield ts, float(row[1]), float(row[2])
                except ValueError as exc:
                    raise ValueError(f'{path.name}:{i}: {exc}') from exc
        elif source_format == 'utc-tick':
            reader = csv.DictReader(stream)
            if not {'timestamp', 'bid', 'ask'}.issubset(reader.fieldnames or []):
                raise ValueError('UTC tick CSV requires timestamp,bid,ask')
            for i, row in enumerate(reader, 2):
                try:
                    ts = datetime.fromisoformat(row['timestamp'])
                    if ts.tzinfo is None or ts.utcoffset() != timedelta(0):
                        raise ValueError('explicit UTC timestamp required')
                    yield ts.astimezone(UTC), float(row['bid']), float(row['ask'])
                except (ValueError, TypeError) as exc:
                    raise ValueError(f'{path.name}:{i}: {exc}') from exc
        else:
            raise ValueError('unknown source format')


def floor_bar(ts: datetime) -> datetime:
    return ts.replace(minute=ts.minute // 15 * 15, second=0, microsecond=0)


def dates(start: date, end: date):
    for i in range((end - start).days):
        yield start + timedelta(days=i)


def ingest(paths: list[Path], out: Path, *, source_format: str, source: str,
           rights_note: str, start: date, end: date, symbol: str = 'XAUUSD',
           expected_sha256: dict[Path, str] | None = None, gzip_level: int = 9,
           repeat_repairs: dict[Path, RepeatRepair] | None = None) -> dict:
    if type(gzip_level) is not int or not 1 <= gzip_level <= 9:
        raise ValueError('gzip compression level must be an integer from 1 to 9')
    if not paths or start >= end or not source.strip() or not rights_note.strip() or not symbol.strip():
        raise ValueError('provide inputs, source, rights note, symbol and positive date interval')
    repeat_repairs = repeat_repairs or {}
    if repeat_repairs and (source_format != 'histdata-tick' or not set(repeat_repairs).issubset(paths)
                           or any(not isinstance(spec, RepeatRepair) for spec in repeat_repairs.values())):
        raise ValueError('repeat repair requires explicitly specified HistData inputs')
    if out.exists():
        raise FileExistsError(f'output exists: {out}')
    start_ts, end_ts = (datetime.combine(d, time(), UTC) for d in (start, end))
    out.parent.mkdir(parents=True, exist_ok=True)
    files = []
    previous = None
    last_included = None
    count = outside = duplicates = gap_count = 0
    max_gap = 0.0
    spread_sum = 0.0
    spread_min = math.inf
    spread_max = 0.0
    first_included = None
    buckets: dict[datetime, list[float]] = {}
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        work = Path(temp) / 'dataset'
        work.mkdir()
        tick_path = work / 'ticks.csv.gz'
        with tick_path.open('wb') as compressed_file, gzip.GzipFile(filename='', mode='wb', fileobj=compressed_file, mtime=0, compresslevel=gzip_level) as compressed, io.TextIOWrapper(compressed, encoding='utf-8', newline='') as f:
            tick_writer = csv.writer(f, lineterminator='\n')
            tick_writer.writerow(['timestamp', 'bid', 'ask'])
            for path in paths:
                raw_hash = sha256(path)
                if expected_sha256 is not None and expected_sha256.get(path) != raw_hash:
                    raise ValueError(f'{path.name}: source hash does not match acquisition record')
                repair = repeat_repairs.get(path)
                if repair is not None and repair.source_sha256 != raw_hash:
                    raise ValueError(f'{path.name}: repeated-block repair source hash mismatch')
                rows = 0
                for ts, bid, ask in parsed_ticks(path, source_format, repair):
                    rows += 1
                    if not (math.isfinite(bid) and math.isfinite(ask) and 0 < bid <= ask):
                        raise ValueError(f'{path.name}: invalid bid/ask at {ts.isoformat()}')
                    if previous is not None and ts < previous[0]:
                        raise ValueError(f'{path.name}: timestamps moved backwards; order inputs chronologically')
                    same = previous == (ts, bid, ask)
                    previous = (ts, bid, ask)
                    if not start_ts <= ts < end_ts:
                        outside += 1
                        continue
                    if same:
                        duplicates += 1
                        continue
                    if last_included is not None:
                        gap = (ts - last_included).total_seconds()
                        max_gap = max(max_gap, gap)
                        gap_count += gap > 60
                    last_included = ts
                    if first_included is None:
                        first_included = ts
                    count += 1
                    spread = ask - bid
                    spread_sum += spread
                    spread_min = min(spread_min, spread)
                    spread_max = max(spread_max, spread)
                    tick_writer.writerow([ts.isoformat(timespec='microseconds'), repr(bid), repr(ask)])
                    mid = bid + spread / 2
                    bucket = floor_bar(ts)
                    if bucket not in buckets:
                        buckets[bucket] = [mid, mid, mid, mid]
                    else:
                        values = buckets[bucket]
                        values[1] = max(values[1], mid)
                        values[2] = min(values[2], mid)
                        values[3] = mid
                if not rows:
                    raise ValueError(f'{path.name}: empty input')
                if sha256(path) != raw_hash:
                    raise ValueError(f'{path.name}: source modified during import')
                item = {'file': path.name, 'sha256': raw_hash, 'size_bytes': path.stat().st_size, 'rows': rows + (repair.length if repair else 0)}
                if repair is not None:
                    item['verified_repeated_block_repair'] = asdict(repair) | {'removed_rows': repair.length, 'second_block_first_row': repair.first_row + repair.length}
                files.append(item)
        if not count:
            raise ValueError('no ticks in requested interval')
        bars_path = work / 'mid_m15.csv'
        with bars_path.open('w', encoding='utf-8', newline='') as f:
            writer = csv.writer(f, lineterminator='\n')
            writer.writerow(['timestamp', 'open', 'high', 'low', 'close'])
            for ts, values in sorted(buckets.items()):
                writer.writerow([ts.isoformat(), *map(repr, values)])
        observed_days = {ts.date() for ts in buckets}
        missing_weekdays = []
        incomplete = []
        coverage = {}
        for day in dates(start, end):
            if day.weekday() >= 5:
                continue
            year = coverage.setdefault(str(day.year), {'weekdays': 0, 'absent_days': 0, 'complete_default_sessions': 0})
            year['weekdays'] += 1
            if day not in observed_days:
                missing_weekdays.append(day.isoformat())
                year['absent_days'] += 1
            session_start = datetime.combine(day, time(7), UTC)
            required = [session_start + i * STEP for i in range(33)]
            if all(ts in buckets for ts in required):
                year['complete_default_sessions'] += 1
            else:
                incomplete.append(day.isoformat())
        result = {
            'schema_version': 1, 'source': source, 'source_format': source_format, 'rights_note': rights_note,
            'symbol': symbol, 'quote_price_type': 'bid/ask ticks; arithmetic midpoint OHLC',
            'raw_timezone': 'UTC-05:00 fixed (no daylight saving)' if source_format == 'histdata-tick' else 'UTC',
            'output_timezone': 'UTC', 'gzip_compression_level': gzip_level, 'start_inclusive': start.isoformat(), 'end_exclusive': end.isoformat(),
            'first_tick': first_included.isoformat(), 'last_tick': last_included.isoformat(),
            'inputs': files, 'tick_count': count, 'outside_interval_ticks': outside,
            'consecutive_exact_duplicates_removed': duplicates, 'bar_count': len(buckets),
            'spread_price_units': {'min': spread_min, 'mean': spread_sum / count, 'max': spread_max},
            'gap_count_over_60_seconds_including_market_closures': gap_count, 'max_gap_seconds': max_gap,
            'coverage_by_year': coverage, 'absent_weekdays': missing_weekdays,
            'incomplete_default_utc_sessions': incomplete,
            'coverage_note': 'Weekdays are not a broker trading calendar. Holidays, outages and sparse ticks require review. One quote in a bar does not prove complete coverage.',
            'normalized_tick_csv_sha256': tick_csv_sha256(tick_path),
            'outputs': {'ticks.csv.gz': sha256(tick_path), 'mid_m15.csv': sha256(bars_path)},
        }
        (work / 'manifest.json').write_text(json.dumps(result, indent=2, allow_nan=False) + '\n', encoding='utf-8')
        if out.exists():
            raise FileExistsError(f'output exists: {out}')
        work.rename(out)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('inputs', nargs='+', type=Path, help='Ordered CSV or ZIP tick exports')
    p.add_argument('--format', choices=['histdata-tick', 'utc-tick'], required=True)
    p.add_argument('--source', required=True)
    p.add_argument('--rights-note', required=True, help='Document permitted local use; no redistribution implied')
    p.add_argument('--start', type=date.fromisoformat, required=True)
    p.add_argument('--end', type=date.fromisoformat, required=True, help='Exclusive UTC date')
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--symbol', default='XAUUSD')
    p.add_argument('--gzip-level', type=int, default=9)
    a = p.parse_args()
    result = ingest(a.inputs, a.out, source_format=a.format, source=a.source, rights_note=a.rights_note, start=a.start, end=a.end, symbol=a.symbol, gzip_level=a.gzip_level)
    print(json.dumps({k: result[k] for k in ('tick_count', 'bar_count', 'coverage_by_year', 'spread_price_units', 'outputs')}, indent=2))


if __name__ == '__main__':
    main()
