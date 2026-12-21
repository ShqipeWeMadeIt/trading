"""Performance-blind inventory and deterministic identities for the fixed research partitions."""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import date
from pathlib import Path

from trading_lab.coverage import audit

PARTITIONS = (
    ('development', date(2016, 1, 1), date(2021, 1, 1)),
    ('validation', date(2021, 1, 1), date(2024, 1, 1)),
    ('final_test', date(2024, 1, 1), date(2026, 1, 1)),
)


def summarize(report: dict, name: str) -> dict:
    """Identity binds the exact ordered month manifests and output bytes, not source completeness."""
    verified = [m for m in report['months'] if m['status']=='verified_files']
    records = [{'month':m['month'], 'manifest_sha256':m['manifest_sha256'],
                'tick_sha256':m['tick_sha256'], 'bar_sha256':m['bar_sha256'],
                'utc_boundary_provenance_verified':m['utc_boundary_provenance_verified']} for m in verified]
    complete = (report['verified_months']==report['requested_months']
                and not report['invalid_months'] and not report['utc_boundary_provenance_unverified_months'])
    # Missing or incomplete files never receive an identity for the intended full partition.
    identity = None
    if complete:
        payload={'schema_version':1,'partition':name,'start_inclusive':report['start_inclusive'],
                 'end_exclusive':report['end_exclusive'],'months':records}
        identity=hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('ascii')).hexdigest()
    return {'partition':name,'start_inclusive':report['start_inclusive'],'end_exclusive':report['end_exclusive'],
            'requested_months':report['requested_months'],'verified_months':report['verified_months'],
            'missing_months':report['missing_months'],'invalid_months':report['invalid_months'],
            'utc_boundary_provenance_unverified_months':report['utc_boundary_provenance_unverified_months'],
            'retained_ticks':sum(m['ticks'] for m in verified),'m15_bars':sum(m['bars'] for m in verified),
            'verified_month_weekdays':sum(m['weekdays'] for m in verified),
            'complete_default_sessions':sum(m['complete_expected_sessions'] for m in verified),
            'incomplete_observed_sessions':{d:t for m in verified for d,t in m['missing_expected_bar_times_utc'].items()},
            'complete_partition_file_identity_sha256':identity,'months':records,
            'performance_evaluation_approved':False}


def inventory(root: Path) -> dict:
    """Inspect coverage and hashes only; never execute or select a strategy."""
    partitions=[summarize(audit(root,start,end),name) for name,start,end in PARTITIONS]
    return {'schema_version':1,'partitions':partitions,
            'all_partition_files_verified':all(p['complete_partition_file_identity_sha256'] is not None for p in partitions),
            'performance_evaluation_approved':False,
            'limitations':'File identities bind normalized files and manifests only. They are not independent vendor/calendar verification, a formal preregistration, or approval of strategy evaluation. No price outcomes or trading metrics are calculated.'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=Path('data/normalized'))
    a=p.parse_args()
    print(json.dumps(inventory(a.root),indent=2,allow_nan=False))


if __name__=='__main__':main()
