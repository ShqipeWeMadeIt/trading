"""Transparent range-breakout benchmark; not a reconstruction of any vendor bot."""
from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class Bar:
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float


@dataclass(frozen=True)
class Config:
    range_start: time = time(7)
    range_end: time = time(8)
    session_end: time = time(15)
    interval_minutes: int = 15
    initial_cash: float = 1000.0
    quantity: float = 1.0
    stop_distance: float = 2.0
    target_distance: float = 3.0
    spread: float = 0.30
    slippage: float = 0.10
    fee_per_side: float = 0.05

    def __post_init__(self):
        if self.interval_minutes < 1 or 60 % self.interval_minutes:
            raise ValueError('interval_minutes must divide 60')
        times = (self.range_start, self.range_end, self.session_end)
        if not times[0] < times[1] < times[2]:
            raise ValueError('require range_start < range_end < session_end (UTC)')
        if any(t.tzinfo or t.second or t.microsecond or t.minute % self.interval_minutes for t in times):
            raise ValueError('session times must be UTC clock times on the bar grid')
        positive = (self.initial_cash, self.quantity, self.stop_distance, self.target_distance)
        nonnegative = (self.spread, self.slippage, self.fee_per_side)
        if any(not math.isfinite(x) or x <= 0 for x in positive) or any(not math.isfinite(x) or x < 0 for x in nonnegative):
            raise ValueError('invalid capital, quantity, distance or costs')


@dataclass(frozen=True)
class Trade:
    signal_time: str
    entry_time: str
    exit_time: str
    side: str
    entry: float
    exit: float
    reason: str
    gross_pnl: float
    costs: float
    net_pnl: float


def validate_bars(bars: Iterable[Bar], interval: int) -> list[Bar]:
    result = list(bars)
    if not result:
        raise ValueError('no bars')
    previous = None
    for b in result:
        ts = b.timestamp
        if ts.tzinfo is None or ts.utcoffset() != timedelta(0) or ts.second or ts.microsecond or ts.minute % interval:
            raise ValueError('timestamps must be timezone-aware UTC on the bar grid')
        if previous is not None and ts <= previous:
            raise ValueError('bars must be strictly ordered with no duplicate timestamps')
        if any(not math.isfinite(x) or x <= 0 for x in (b.open, b.high, b.low, b.close)):
            raise ValueError('prices must be finite and positive')
        if b.low > min(b.open, b.close) or b.high < max(b.open, b.close) or b.low > b.high:
            raise ValueError('invalid OHLC')
        previous = ts
    return result


def read_csv(path: Path, interval: int = 15) -> list[Bar]:
    with path.open(newline='', encoding='utf-8-sig') as file:
        reader = csv.DictReader(file)
        required = {'timestamp', 'open', 'high', 'low', 'close'}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError('CSV requires timestamp,open,high,low,close')
        bars = [Bar(datetime.fromisoformat(r['timestamp']), *(float(r[k]) for k in ('open', 'high', 'low', 'close'))) for r in reader]
    return validate_bars(bars, interval)


def simulate(bars: Iterable[Bar], cfg: Config = Config()) -> dict:
    """One trade at most per fully observed UTC session; mid-price OHLC approximation."""
    bars = validate_bars(bars, cfg.interval_minutes)
    by_day: dict = {}
    for bar in bars:
        by_day.setdefault(bar.timestamp.date(), {})[bar.timestamp] = bar
    step = timedelta(minutes=cfg.interval_minutes)
    cash = peak = cfg.initial_cash
    drawdown = 0.0
    trades: list[Trade] = []
    skipped = 0
    eligible = 0
    halted = False
    cost = cfg.quantity * (cfg.spread + 2 * cfg.slippage) + 2 * cfg.fee_per_side

    def mark(equity: float):
        nonlocal peak, drawdown
        peak = max(peak, equity)
        drawdown = max(drawdown, (peak - equity) / peak)

    for day, mapping in by_day.items():
        if cash <= 0:
            halted = True
            break
        start, end, cutoff = [datetime.combine(day, t, timezone.utc) for t in (cfg.range_start, cfg.range_end, cfg.session_end)]
        expected = [start + i * step for i in range((cutoff - start) // step + 1)]
        if any(ts not in mapping for ts in expected):
            skipped += 1
            continue
        eligible += 1
        session = [mapping[ts] for ts in expected]
        training = [b for b in session if b.timestamp < end]
        high, low = max(b.high for b in training), min(b.low for b in training)
        for i, signal in enumerate(session[:-1]):
            if signal.timestamp < end or signal.timestamp + step >= cutoff:
                continue
            side = 1 if signal.close > high else -1 if signal.close < low else 0
            if not side:
                continue
            entry_bar = session[i + 1]
            entry = entry_bar.open
            stop = entry - side * cfg.stop_distance
            target = entry + side * cfg.target_distance
            exit_bar = session[-1]
            exit_price, reason = exit_bar.open, 'session_end'
            mark(cash - cost)
            for b in session[i + 1:]:
                if b.timestamp == cutoff:
                    exit_bar, exit_price, reason = b, b.open, 'session_end'
                    break
                # Gap exits use an adverse open for stops; target fills are capped at target.
                if (b.open - stop) * side <= 0:
                    exit_bar, exit_price, reason = b, b.open, 'stop_gap'
                    break
                if (b.open - target) * side >= 0:
                    exit_bar, exit_price, reason = b, target, 'target_gap'
                    break
                adverse = b.low if side == 1 else b.high
                favorable = b.high if side == 1 else b.low
                # If both thresholds are touched, stop first: OHLC cannot resolve the sequence.
                if (adverse - stop) * side <= 0:
                    exit_bar, exit_price, reason = b, stop, 'stop'
                    break
                mark(cash + side * (adverse - entry) * cfg.quantity - cost)
                if (favorable - target) * side >= 0:
                    exit_bar, exit_price, reason = b, target, 'target'
                    break
                mark(cash + side * (b.close - entry) * cfg.quantity - cost)
            gross = side * (exit_price - entry) * cfg.quantity
            net = gross - cost
            cash += net
            mark(cash)
            trades.append(Trade((signal.timestamp + step).isoformat(), entry_bar.timestamp.isoformat(), exit_bar.timestamp.isoformat(), 'long' if side == 1 else 'short', entry, exit_price, reason, gross, cost, net))
            break
    wins = [t.net_pnl for t in trades if t.net_pnl > 0]
    losses = [-t.net_pnl for t in trades if t.net_pnl < 0]
    return {'initial_cash': cfg.initial_cash, 'ending_cash': cash, 'net_pnl': cash - cfg.initial_cash,
            'return_pct': 100 * (cash / cfg.initial_cash - 1), 'trade_count': len(trades),
            'win_rate': len(wins) / len(trades) if trades else None,
            'profit_factor': sum(wins) / sum(losses) if losses else None,
            'sampled_equity_drawdown_pct': 100 * drawdown, 'eligible_sessions': eligible,
            'skipped_incomplete_sessions': skipped, 'halted_nonpositive_cash': halted or cash <= 0,
            'trades': [t.__dict__ for t in trades]}
