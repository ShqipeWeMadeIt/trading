"""Performance-blind readiness report; never releases a research partition."""
from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

from trading_lab.coverage import audit
from trading_lab.partition_inventory import inventory


def readiness(root: Path, *, calendar: Path | None = None, reference: Path | None = None) -> dict:
    primary = inventory(root)
    parts = primary['partitions']
    blockers = []
    if not primary['all_partition_files_verified']:
        blockers.append('primary_files_incomplete_or_unverified')
    calendar_status = None
    if calendar is None:
        blockers.append('independent_weekday_calendar_missing')
    else:
        c = audit(root, date(2016,1,1), date(2026,1,1), calendar)
        calendar_status = {k:c[k] for k in ('calendar_sha256','all_expected_session_bars_present','ready_for_independent_review')}
        if not c['ready_for_independent_review']:
            blockers.append('calendar_expected_sessions_or_files_incomplete')
        blockers.append('calendar_authority_closed_and_partial_sessions_require_review')
    reference_status = None
    if reference is None:
        blockers.append('independent_bid_ask_reference_missing')
    else:
        ref = inventory(reference)
        primary_ticks = {m['tick_sha256'] for p in parts for m in p['months']}
        ref_months = [m for p in ref['partitions'] for m in p['months']]
        reference_status = {'verified_months':sum(p['verified_months'] for p in ref['partitions']),
                            'same_tick_file_hash_months':[m['month'] for m in ref_months if m['tick_sha256'] in primary_ticks],
                            'all_partition_files_verified':ref['all_partition_files_verified']}
        if not ref_months:
            blockers.append('reference_files_unavailable')
        elif reference_status['same_tick_file_hash_months']:
            blockers.append('reference_shares_primary_tick_file_hashes')
        blockers.append('reference_independence_coverage_and_bid_ask_reconciliation_require_review')
    blockers.extend(['source_rights_and_anomalies_require_review', 'historical_venue_economics_and_demo_fill_reconciliation_pending',
                     'formal_preregistration_not_released'])
    return {'schema_version':1, 'primary_verified_months':sum(p['verified_months'] for p in parts),
            'primary_requested_months':sum(p['requested_months'] for p in parts),
            'retained_ticks':sum(p['retained_ticks'] for p in parts),
            'incomplete_default_utc_weekday_sessions':sum(len(p['incomplete_observed_sessions']) for p in parts),
            'partition_identities':{p['partition']:p['complete_partition_file_identity_sha256'] for p in parts},
            'calendar':calendar_status, 'reference':reference_status, 'blockers':blockers,
            'performance_evaluation_approved':False,
            'limitations':'Integrity and review bookkeeping only. Passing automated checks cannot certify source independence, trading sessions, venue economics or performance. No strategy is run.'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=Path('data/normalized'))
    p.add_argument('--calendar',type=Path)
    p.add_argument('--reference',type=Path)
    a=p.parse_args()
    print(json.dumps(readiness(a.root,calendar=a.calendar,reference=a.reference),indent=2,allow_nan=False))


if __name__=='__main__':main()
