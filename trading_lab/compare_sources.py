"""Diagnostic comparison of two local normalized XAUUSD quote sources, not a trading test."""
from __future__ import annotations

import argparse
import json
import math
from datetime import date
from pathlib import Path
from statistics import median

from trading_lab.readiness import require_alignable_source
from trading_lab.baseline import read_csv
from trading_lab.coverage import audit, months
from trading_lab.ingest import sha256, tick_csv_sha256


FIELDS = ('open', 'high', 'low', 'close')


def stats(values: list[float]) -> dict:
    if not values:
        return {'median': None, 'p95_nearest_rank': None, 'max': None}
    ordered = sorted(values)
    return {'median': median(ordered), 'p95_nearest_rank': ordered[math.ceil(0.95 * len(ordered)) - 1],
            'max': ordered[-1]}


def compare(primary: Path, reference: Path, start: date, end: date, *, flag_bps: float = 5.0) -> dict:
    if not math.isfinite(flag_bps) or flag_bps <= 0:
        raise ValueError('flag_bps must be finite and positive')
    if primary.resolve() == reference.resolve():
        raise ValueError('separate independently acquired source roots required')
    months_requested = list(months(start, end))
    left = audit(primary, start, end)
    right = audit(reference, start, end)
    rows = []
    for month, a, b in zip(months_requested, left['months'], right['months']):
        label = month.isoformat()[:7]
        row = {'month': label, 'primary_status': a['status'], 'reference_status': b['status'],
               'status': 'unavailable'}
        rows.append(row)
        if a['status'] != 'verified_files' or b['status'] != 'verified_files':
            continue
        pa, pb = (root / f'xauusd-{label}' for root in (primary, reference))
        try:
            manifests = [json.loads((folder / 'manifest.json').read_text(encoding='utf-8')) for folder in (pa, pb)]
            for manifest in manifests:
                require_alignable_source(manifest)
            raw_hashes = [{item['sha256'] for item in m['inputs']} for m in manifests]
            if (a['source'].strip().casefold() == b['source'].strip().casefold()
                    or raw_hashes[0] & raw_hashes[1] or a['tick_sha256'] == b['tick_sha256']):
                row.update(status='not_independent', reason='shared source label, raw archive hash or identical tick file')
                continue
            decoded_hashes = []
            for folder, verified, manifest in ((pa, a, manifests[0]), (pb, b, manifests[1])):
                path = folder / 'ticks.csv.gz'
                decoded = tick_csv_sha256(path)
                if sha256(path) != verified['tick_sha256']:
                    raise ValueError('tick file changed during source comparison')
                if manifest.get('normalized_tick_csv_sha256', decoded) != decoded:
                    raise ValueError('decoded tick CSV hash does not match manifest')
                decoded_hashes.append(decoded)
            if decoded_hashes[0] == decoded_hashes[1]:
                row.update(status='not_independent', reason='identical decoded normalized tick CSV')
                continue
            mapped = []
            for folder, verified in ((pa, a), (pb, b)):
                if sha256(folder / 'manifest.json') != verified['manifest_sha256']:
                    raise ValueError('manifest changed during source comparison')
                path = folder / 'mid_m15.csv'
                data = read_csv(path)
                if sha256(path) != verified['bar_sha256']:
                    raise ValueError('bar file changed during source comparison')
                mapped.append({bar.timestamp: bar for bar in data})
            l, r = mapped
            common = sorted(l.keys() & r.keys())
            union_count = len(l.keys() | r.keys())
            absolute = {field: [] for field in FIELDS}
            signed_close = []
            flags = []
            for ts in common:
                diffs = {field: (getattr(r[ts], field) / getattr(l[ts], field) - 1) * 10000 for field in FIELDS}
                if any(not math.isfinite(v) for v in diffs.values()):
                    raise ValueError('nonfinite comparison result')
                for field, difference in diffs.items():
                    absolute[field].append(abs(difference))
                signed_close.append(diffs['close'])
                max_field = max(FIELDS, key=lambda field: abs(diffs[field]))
                max_diff = abs(diffs[max_field])
                if max_diff >= flag_bps:
                    flags.append({'timestamp': ts.isoformat(), 'field': max_field, 'absolute_bps': max_diff})
            flags.sort(key=lambda f: (-f['absolute_bps'], f['timestamp']))
            row.update(status='compared' if common else 'no_overlapping_bars',
                       primary_source=a['source'], reference_source=b['source'],
                       primary_manifest_sha256=a['manifest_sha256'], reference_manifest_sha256=b['manifest_sha256'],
                       primary_tick_sha256=a['tick_sha256'], reference_tick_sha256=b['tick_sha256'],
                       primary_decoded_tick_sha256=decoded_hashes[0], reference_decoded_tick_sha256=decoded_hashes[1],
                       primary_bars=len(l), reference_bars=len(r), overlapping_bars=len(common),
                       primary_only_bars=len(l)-len(common), reference_only_bars=len(r)-len(common),
                       timestamp_union_overlap_fraction=len(common)/union_count if union_count else None,
                       absolute_ohlc_difference_bps={field: stats(absolute[field]) for field in FIELDS},
                       median_signed_close_difference_bps=median(signed_close) if signed_close else None,
                       flagged_bar_count=len(flags), largest_flagged_differences=flags[:20],
                       primary_utc_boundary_provenance=a['utc_boundary_provenance_verified'],
                       reference_utc_boundary_provenance=b['utc_boundary_provenance_verified'])
        except (ValueError, KeyError, TypeError, OSError, EOFError) as exc:
            row.update(status='invalid', reason=str(exc))
    return {'start_inclusive': start.isoformat(), 'end_exclusive': end.isoformat(), 'diagnostic_flag_bps': flag_bps,
            'requested_months': len(rows), 'compared_months': sum(r['status']=='compared' for r in rows),
            'overlapping_bars': sum(r.get('overlapping_bars', 0) for r in rows),
            'flagged_bars': sum(r.get('flagged_bar_count', 0) for r in rows),
            'performance_evaluation_approved': False,
            'independent_source_certified': False,
            'limitations': 'Midpoint OHLC diagnostic only. Different quote feeds and timings can legitimately differ. A label/hash check cannot certify vendor independence; thresholds do not approve data and this is not executable bid/ask fill, spread or venue reconciliation. Review missing periods, gaps, rights and provenance separately.',
            'months': rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--primary', type=Path, default=Path('data/normalized'))
    parser.add_argument('--reference', type=Path, required=True)
    parser.add_argument('--start', type=date.fromisoformat, required=True)
    parser.add_argument('--end', type=date.fromisoformat, required=True)
    parser.add_argument('--flag-bps', type=float, default=5.0)
    args = parser.parse_args()
    print(json.dumps(compare(args.primary, args.reference, args.start, args.end, flag_bps=args.flag_bps),
                     indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
