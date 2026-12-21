"""Read-only inspection of a single HistData archive for one exact repeated block."""
from __future__ import annotations

import argparse
import csv
import itertools
import json
from collections import deque
from datetime import date
from pathlib import Path

from trading_lab.ingest import HISTDATA_TIMESTAMP, raw_text, sha256
from trading_lab.prepare_months import verify_archive


def inspect_rows(reader, *, max_rows=100_000):
    """Return a candidate only if the entire CSV scan has one identical adjacent block."""
    recent=deque(maxlen=max_rows)
    prev=None
    candidate=None
    count=0
    rows=enumerate(reader,1)
    for number,row in rows:
        count=number
        if len(row)!=4 or HISTDATA_TIMESTAMP.fullmatch(row[0]) is None:
            return {'status':'unresolved','reason':'invalid raw field structure','row':number}
        stamp=row[0]
        if prev is not None and stamp<prev:
            if candidate is not None:
                return {'status':'unresolved','reason':'multiple timestamp reversals','row':number}
            matches=[offset for offset,(_,prior) in enumerate(recent) if prior==row]
            if len(matches)!=1:
                return {'status':'unresolved','reason':'no unique exact start in bounded preceding rows','row':number}
            block=list(recent)[matches[0]:]
            length=len(block)
            if length<2:
                return {'status':'unresolved','reason':'block too short','row':number}
            copied=[(number,row),*itertools.islice(rows,length-1)]
            if len(copied)!=length or any(a[1]!=b[1] for a,b in zip(block,copied)):
                return {'status':'unresolved','reason':'repeat truncated or fields/order differ','row':number}
            candidate={'first_row':block[0][0],'length':length,'second_block_first_row':number,
                       'first_raw_timestamp':block[0][1][0],'last_raw_timestamp':block[-1][1][0]}
            count=copied[-1][0];prev=copied[-1][1][0];recent.extend(copied)
        else:
            prev=stamp;recent.append((number,row))
    if candidate is None:
        return {'status':'no_reversal','physical_rows':count}
    return {'status':'exact_repeat_candidate','physical_rows':count,**candidate}


def inspect_archive(raw: Path, month: date) -> dict:
    if month.day!=1:
        raise ValueError('require first-of-month date')
    path,digest=verify_archive(raw,month)
    with raw_text(path) as stream:
        result=inspect_rows(csv.reader(stream))
    if sha256(path)!=digest:
        raise ValueError('archive changed during inspection')
    report={'archive':path.name,'source_sha256':digest,**result,'repair_approved':False,
            'limitations':'Exact raw CSV-field comparison only; no automatic repair, market accuracy or timestamp-authority approval. The normalizer independently checks all timestamps, prices and source hashes.'}
    if result['status']=='exact_repeat_candidate':
        report['proposed_spec']={path.name:{'source_sha256':digest,'first_row':result['first_row'],'length':result['length']}}
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--raw',type=Path,default=Path('data/raw'))
    p.add_argument('--month',type=date.fromisoformat,required=True)
    a=p.parse_args()
    print(json.dumps(inspect_archive(a.raw,a.month),indent=2))


if __name__=='__main__':main()
