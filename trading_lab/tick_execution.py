"""Offline, cash-backed tick execution of transparent benchmark signals."""
from __future__ import annotations

import argparse
import csv
import gzip
import json
import math
from dataclasses import asdict, dataclass
from datetime import datetime, time, timedelta
from pathlib import Path
from typing import Iterable

from trading_lab.baseline import Config
from trading_lab.ingest import sha256
from trading_lab.signals import SignalContext, SignalRule, signal


@dataclass(frozen=True)
class Tick:
    timestamp: datetime
    bid: float
    ask: float


@dataclass(frozen=True)
class TickConfig:
    range_start: time = time(7)
    range_end: time = time(8)
    session_end: time = time(15)
    interval_minutes: int = 15
    initial_cash: float = 10000.0
    lots: float = 0.01
    units_per_lot: float = 100.0
    stop_distance: float = 2.0
    target_distance: float = 3.0
    spread_multiplier: float = 1.0
    slippage: float = 0.10
    commission_per_lot_side: float = 5.0

    def __post_init__(self):
        Config(range_start=self.range_start, range_end=self.range_end, session_end=self.session_end,
               interval_minutes=self.interval_minutes, initial_cash=self.initial_cash,
               quantity=self.lots * self.units_per_lot, stop_distance=self.stop_distance,
               target_distance=self.target_distance, spread=0, slippage=self.slippage,
               fee_per_side=self.lots * self.commission_per_lot_side)
        if any(not math.isfinite(x) or x <= 0 for x in (self.lots, self.units_per_lot)):
            raise ValueError('lots and contract units must be finite and positive')
        if not math.isfinite(self.spread_multiplier) or self.spread_multiplier < 1:
            raise ValueError('spread multiplier must be finite and at least one')

    @property
    def quantity(self):
        return self.lots * self.units_per_lot

    @property
    def fee(self):
        return self.lots * self.commission_per_lot_side


def read_ticks(path: Path):
    opener = gzip.open if path.suffix.lower() == '.gz' else open
    with opener(path, 'rt', encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        if not {'timestamp', 'bid', 'ask'}.issubset(reader.fieldnames or []):
            raise ValueError('expected timestamp,bid,ask columns')
        for row in reader:
            yield Tick(datetime.fromisoformat(row['timestamp']), float(row['bid']), float(row['ask']))


def simulate_ticks(ticks: Iterable[Tick], cfg: TickConfig = TickConfig(), *,
                   rule: SignalRule = SignalRule()) -> dict:
    """Stream ordered quotes. No future completeness filtering; no fabricated final fill."""
    cash = peak_equity = peak_cash = peak_closed = cfg.initial_cash
    equity = cash
    equity_dd = cash_dd = closed_dd = 0.0
    trades = []
    position = None
    day = bucket = previous = None
    high = low = last_mid = range_first = None
    blocked = traded = False
    count = gaps = rejected = eligible = blocked_sessions = attempts = 0
    first = last = None
    step = timedelta(minutes=cfg.interval_minutes)
    quantity, fee = cfg.quantity, cfg.fee

    def mark(value):
        nonlocal equity, peak_equity, equity_dd, peak_cash, cash_dd, peak_closed, closed_dd
        equity = value
        peak_equity = max(peak_equity, equity)
        equity_dd = max(equity_dd, (peak_equity - equity) / peak_equity)
        peak_cash = max(peak_cash, cash)
        cash_dd = max(cash_dd, (peak_cash - cash) / peak_cash)
        closed = cash + fee if position is not None else cash
        peak_closed = max(peak_closed, closed)
        closed_dd = max(closed_dd, (peak_closed - closed) / peak_closed)

    for tick in ticks:
        ts, bid, ask = tick.timestamp, tick.bid, tick.ask
        if ts.tzinfo is None or ts.utcoffset() != timedelta(0) or (previous is not None and ts < previous):
            raise ValueError('ticks must be ordered with explicit UTC timestamps')
        if not (math.isfinite(bid) and math.isfinite(ask) and 0 < bid <= ask):
            raise ValueError('invalid bid/ask')
        if previous is not None:
            gaps += (ts - previous).total_seconds() > 60
        previous = last = ts
        first = first or ts
        count += 1
        mid = bid + (ask - bid) / 2
        half = (ask - bid) / 2 * cfg.spread_multiplier
        bid, ask = mid - half, mid + half
        if not (0 < bid - cfg.slippage <= ask + cfg.slippage < math.inf):
            raise ValueError('stressed quotes or slippage produce invalid executable prices')

        if position is not None:
            side = position['side_sign']
            quote = bid if side == 1 else ask
            liquidation = quote - side * cfg.slippage
            reason = None
            exit_price = liquidation
            # At/after cutoff, send market exit on first available quote.
            if ts >= position['cutoff']:
                reason = 'session_end' if ts.date() == position['cutoff'].date() else 'delayed_session_end'
            elif side * (quote - position['stop']) <= 0:
                reason = 'stop'
            elif side * (quote - position['target']) >= 0:
                reason = 'target'
                exit_price = position['target']  # limit, no assumed positive gap improvement
            if reason:
                gross = side * (exit_price - position['entry']) * quantity
                cash += gross - fee
                trades.append({k: v for k, v in position.items() if k not in ('side_sign', 'cutoff')} |
                              {'exit_time': ts.isoformat(), 'exit': exit_price, 'exit_bid': bid, 'exit_ask': ask,
                               'reason': reason, 'gross_fill_pnl': gross, 'commission': 2 * fee, 'net_pnl': gross - 2 * fee})
                position = None
                mark(cash)
            else:
                mark(cash + side * (liquidation - position['entry']) * quantity - fee)

        if day != ts.date():
            day = ts.date()
            start, end, cutoff = (datetime.combine(day, t, ts.tzinfo) for t in (cfg.range_start, cfg.range_end, cfg.session_end))
            bucket = high = low = last_mid = range_first = None
            blocked = traded = False

        if ts < start or ts >= cutoff or day.weekday() >= 5:
            continue
        current = ts.replace(minute=ts.minute // cfg.interval_minutes * cfg.interval_minutes, second=0, microsecond=0)
        if bucket is None:
            if current != start:
                blocked = True
                blocked_sessions += 1
        elif current != bucket and current != bucket + step and not traded and not blocked:
            blocked = True
            blocked_sessions += 1
        if not blocked and current != bucket and current == end:
            eligible += 1

        # A previous bar's close is known only after a quote enters the next bar.
        if (not blocked and not traded and position is None and bucket is not None
                and current == bucket + step and bucket >= end and high is not None):
            side = signal(rule, SignalContext(boundary=current, range_end=end, cutoff=cutoff,
                                              interval=step, range_first=range_first, range_high=high,
                                              range_low=low, completed_close=last_mid))
            if side:
                attempts += 1
                traded = True
                entry = ask + cfg.slippage if side == 1 else bid - cfg.slippage
                # Full notional cash backing for either side; illustrative, no broker margin.
                if cash < entry * quantity + 2 * fee:
                    rejected += 1
                elif entry - side * cfg.stop_distance <= 0 or entry + side * cfg.target_distance <= 0:
                    raise ValueError('stop or target price may become nonpositive')
                else:
                    position = {'side_sign': side, 'side': 'long' if side == 1 else 'short',
                                'signal_time': current.isoformat(), 'entry_time': ts.isoformat(), 'entry': entry,
                                'entry_bid': bid, 'entry_ask': ask,
                                'stop': entry - side * cfg.stop_distance, 'target': entry + side * cfg.target_distance,
                                'cutoff': cutoff}
                    cash -= fee
                    quote = bid if side == 1 else ask
                    liquidation = quote - side * cfg.slippage
                    mark(cash + side * (liquidation - entry) * quantity - fee)
                    # A stop already crossed by the entry spread is executable immediately.
                    if side * (quote - position['stop']) <= 0:
                        gross = side * (liquidation - entry) * quantity
                        cash += gross - fee
                        trades.append({k: v for k, v in position.items() if k not in ('side_sign', 'cutoff')} |
                                      {'exit_time': ts.isoformat(), 'exit': liquidation, 'exit_bid': bid, 'exit_ask': ask,
                                       'reason': 'stop_at_entry', 'gross_fill_pnl': gross, 'commission': 2 * fee,
                                       'net_pnl': gross - 2 * fee})
                        position = None
                        mark(cash)
        if current < end:
            range_first = mid if range_first is None else range_first
            high = mid if high is None else max(high, mid)
            low = mid if low is None else min(low, mid)
        bucket, last_mid = current, mid

    if not count:
        raise ValueError('no ticks')
    wins = [tr['net_pnl'] for tr in trades if tr['net_pnl'] > 0]
    losses = [-tr['net_pnl'] for tr in trades if tr['net_pnl'] < 0]
    closed_seconds = sum((datetime.fromisoformat(tr['exit_time']) - datetime.fromisoformat(tr['entry_time'])).total_seconds()
                         for tr in trades)
    open_seconds = (last - datetime.fromisoformat(position['entry_time'])).total_seconds() if position else 0.0
    return {'model': 'offline cash-backed tick benchmark; no broker margin or live execution',
            'signal_rule': asdict(rule), 'entry_signal_attempts': attempts,
            'closed_position_seconds': closed_seconds, 'open_position_seconds_at_end': open_seconds,
            'total_observed_position_seconds': closed_seconds + open_seconds,
            'configuration': asdict(cfg), 'first_tick': first.isoformat(), 'last_tick': last.isoformat(),
            'ticks': count, 'gaps_over_60_seconds_including_closures': gaps,
            'initial_cash': cfg.initial_cash, 'ending_cash': cash, 'ending_marked_equity': equity,
            'closed_trade_net_pnl': sum(tr['net_pnl'] for tr in trades),
            'marked_net_pnl': equity - cfg.initial_cash,
            'trade_count': len(trades), 'win_rate': len(wins) / len(trades) if trades else None,
            'profit_factor': sum(wins) / sum(losses) if losses else None,
            'marked_equity_drawdown_pct': 100 * equity_dd, 'cash_drawdown_pct': 100 * cash_dd,
            'closed_balance_drawdown_pct': 100 * closed_dd,
            'range_complete_sessions_observed': eligible, 'sessions_blocked_by_pre_entry_bar_gaps': blocked_sessions,
            'entries_rejected_insufficient_cash': rejected,
            'open_position_at_end': ({k: v for k, v in position.items() if k != 'cutoff'} |
                                     {'cutoff': position['cutoff'].isoformat()}) if position else None,
            'trades': trades}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ticks', type=Path)
    parser.add_argument('--source', required=True)
    parser.add_argument('--revision', required=True, help='Code revision or explicit local-development identifier')
    parser.add_argument('--range-start', type=time.fromisoformat, default=time(7))
    parser.add_argument('--range-end', type=time.fromisoformat, default=time(8))
    parser.add_argument('--session-end', type=time.fromisoformat, default=time(15))
    for name in ('initial_cash', 'lots', 'units_per_lot', 'stop_distance', 'target_distance',
                 'spread_multiplier', 'slippage', 'commission_per_lot_side'):
        parser.add_argument('--' + name.replace('_', '-'), type=float, default=getattr(TickConfig(), name))
    args = vars(parser.parse_args())
    path, source, revision = (args.pop(k) for k in ('ticks', 'source', 'revision'))
    digest = sha256(path)
    result = simulate_ticks(read_ticks(path), TickConfig(**args))
    if sha256(path) != digest:
        raise ValueError('input modified during simulation')
    result.update(data_source=source, data_sha256=digest, code_revision=revision, price_type='bid/ask; midpoint signals')
    print(json.dumps(result, indent=2, default=str, allow_nan=False))


if __name__ == '__main__':
    main()
