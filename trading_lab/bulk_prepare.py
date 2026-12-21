"""Bounded acquisition pipeline: serial official downloads, parallel local normalization only."""
from __future__ import annotations

import argparse
import concurrent.futures as futures
import json
import multiprocessing
import shutil
import time
from datetime import date, datetime, timezone
from pathlib import Path

from trading_lab.coverage import months
from trading_lab.prepare_months import (acquire, archive_path, normalize_month, plan,
                                        preparation_lock, previous_month, record_path,
                                        verify_archive, write_record)
from trading_lab.repeat_repair import load_repairs


def refresh_repairs(path: Path | None, previous: dict, expected_names: set) -> dict:
    """Allow only reviewed, append-only atomic spec updates between submissions."""
    current=load_repairs(path) if path else {}
    if not set(current).issubset(expected_names):
        raise ValueError('repair spec names an archive outside the requested source interval')
    if any(current.get(name)!=spec for name,spec in previous.items()):
        raise ValueError('previously loaded repair specifications must not be changed or removed')
    return current


def bulk_prepare(raw: Path, normalized: Path, start: date, end: date, *,
                 workers: int = 4, confirm_local_research: bool = False,
                 repair_spec: Path | None = None, normalize_only: bool = False, progress=lambda event: None) -> dict:
    """Stop scheduling on first observed error; already completed months remain immutable."""
    requested = list(months(start, end))
    if not confirm_local_research:
        raise ValueError('confirm permitted local research before acquiring data')
    if type(workers) is not int or not 1 <= workers <= 4:
        raise ValueError('workers must be an integer from one to four')
    if end > datetime.now(timezone.utc).date().replace(day=1):
        raise ValueError('only completed historical UTC months are supported')
    expected_names = {archive_path(raw, d).name for m in requested for d in (previous_month(m),m)}
    repairs = refresh_repairs(repair_spec, {}, expected_names)
    normalized.mkdir(parents=True, exist_ok=True)
    results = []
    with preparation_lock(raw):
        initial = plan(raw, normalized, start, end)
        if any(m['status'] == 'invalid' for m in initial['months']):
            raise ValueError('invalid normalized month; investigate without overwriting')
        if initial['utc_boundary_provenance_unverified_months']:
            raise ValueError('unverified UTC boundary provenance; review before bulk preparation')
        if any(a['status'] == 'incomplete_provenance' for m in initial['months'] for a in m.get('required_source_months', [])):
            raise ValueError('incomplete raw provenance; investigate before continuing')
        pending = {date.fromisoformat(m['month']+'-01') for m in initial['months'] if m['status'] != 'verified_files'}
        downloads = [date.fromisoformat(m+'-01') for m in initial['missing_source_months']]
        if normalize_only and downloads:
            raise ValueError('normalize-only requires all requested source archives to be present')
        active = {}
        # Explicit spawn keeps worker lifetime separate from the parent's acquisition lock.
        with futures.ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context('spawn')) as pool:
            def collect(block=False):
                if not active:
                    return
                done = futures.wait(tuple(active), timeout=None if block else 0,
                                    return_when=futures.FIRST_COMPLETED).done
                for job in sorted(done, key=lambda j: active[j]):
                    month = active.pop(job)
                    try:
                        result = job.result()  # raises; no further downloads/tasks after observed failure
                    except Exception as exc:
                        progress({'event':'failed_normalization','month':month.isoformat()[:7],'error_type':type(exc).__name__})
                        raise
                    results.append(result)
                    progress({'event':'verified', **result})

            def schedule():
                nonlocal repairs
                repairs=refresh_repairs(repair_spec, repairs, expected_names)
                for month in sorted(pending):
                    if len(active) >= workers:
                        break
                    if all(archive_path(raw,d).is_file() and record_path(archive_path(raw,d)).is_file()
                           for d in (previous_month(month),month)):
                        if shutil.disk_usage(normalized).free < 2*1024**3:
                            raise ValueError('less than 2 GiB free; stop and review disk capacity')
                        active[pool.submit(normalize_month, raw, normalized, month, repairs=repairs)] = month
                        pending.remove(month)

            try:
                while pending or active or downloads:
                    collect()
                    schedule()
                    if downloads:
                        if min(shutil.disk_usage(raw).free, shutil.disk_usage(normalized).free) < 2*1024**3:
                            raise ValueError('less than 2 GiB free; stop and review disk capacity')
                        month=downloads.pop(0)
                        path=archive_path(raw,month)
                        try:
                            record=acquire(month.year,month.month,path)
                            write_record(path,record)
                            verify_archive(raw,month)
                        except Exception as exc:
                            progress({'event':'failed_download','source_month':month.isoformat()[:7],'error_type':type(exc).__name__})
                            raise
                        progress({'event':'downloaded','source_month':month.isoformat()[:7]})
                        time.sleep(3)  # serialize official downloads; never retry/reroute rate limits
                    elif active:
                        collect(block=True)
                    elif pending:
                        raise ValueError('unavailable source archives; cannot proceed')
            except BaseException:
                for job in active:
                    job.cancel()
                raise
        final = plan(raw, normalized, start, end)
        if final['verified_months'] != final['requested_months']:
            raise ValueError('bulk preparation incomplete; review audit')
        return final | {'prepared_months': sorted(results,key=lambda r:r['month'])}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--raw',type=Path,default=Path('data/raw'))
    parser.add_argument('--normalized',type=Path,default=Path('data/normalized'))
    parser.add_argument('--start',type=date.fromisoformat,required=True)
    parser.add_argument('--end',type=date.fromisoformat,required=True)
    parser.add_argument('--workers',type=int,default=4)
    parser.add_argument('--confirm-local-research',action='store_true')
    parser.add_argument('--repair-spec',type=Path)
    parser.add_argument('--normalize-only',action='store_true',help='Never contact the provider; require all requested raw inputs')
    a=parser.parse_args()
    result=bulk_prepare(a.raw,a.normalized,a.start,a.end,workers=a.workers,confirm_local_research=a.confirm_local_research,repair_spec=a.repair_spec,normalize_only=a.normalize_only,
                        progress=lambda event: print(json.dumps(event),flush=True))
    print(json.dumps({'event':'complete','verified_months':result['verified_months'],'requested_months':result['requested_months']}),flush=True)


if __name__=='__main__':
    main()
