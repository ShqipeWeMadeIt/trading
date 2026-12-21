"""Accidental holdout-access guard for engineering CLIs (not a security boundary)."""
from datetime import datetime, timedelta, timezone

START = datetime(2016, 1, 1, tzinfo=timezone.utc)
END = datetime(2021, 1, 1, tzinfo=timezone.utc)
# The single public OHLC fixture is invented and dated outside the development interval.
# Exact bytes, not a caller-controlled source label, establish this narrow exception.
SYNTHETIC_OHLC_SHA256 = frozenset({
    '2906432b4fb6785d14a16d87c442907dc0f8030941a0627f288e2ceb3705fd19',  # LF
    '20d8f89ec7f17d50fcc66da8b87fa7a566b261a56c3b9d61966c4f4209e2eb75',  # CRLF checkout
})


def development_only(records):
    for record in records:
        ts = record.timestamp
        if ts.utcoffset() != timedelta(0) or not START <= ts < END:
            raise ValueError('engineering CLI accepts only UTC development dates 2016–2020; held-out and out-of-scope dates are locked')
        yield record
