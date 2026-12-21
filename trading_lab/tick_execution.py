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
from trading_lab.partition_guard import development_only
from trading_lab.signals import SignalContext, SignalRule, signal
from trading_lab.venue import VenueSpec, dec, load_venue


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
    venue: VenueSpec | None = None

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
        if self.venue is not None:
            if not isinstance(self.venue, VenueSpec):
                raise ValueError('venue must be a validated VenueSpec')
            self.venue.validate_order_config(self.lots, self.units_per_lot,
                                             self.stop_distance, self.target_distance)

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
    venue = cfg.venue
    # Exact decimal ledger for increment-constrained mode; the legacy mode retains float semantics.
    cash_exact = dec(cfg.initial_cash)
    quantity_exact = dec(cfg.lots) * dec(cfg.units_per_lot)
    fee_exact = dec(cfg.lots) * dec(cfg.commission_per_lot_side)
    if venue:
        quantity, fee = float(quantity_exact), float(fee_exact)
    position_funding_exact = total_funding_exact = dec(0)
    rates = {r.date_utc: r for r in venue.financing} if venue else {}
    rejected_margin = rejected_stops = margin_stop_outs = funding_events = 0
    total_funding = 0.0
    max_margin = 0.0
    minimum_margin_level = None

    def mark(value):
        nonlocal equity, peak_equity, equity_dd, peak_cash, cash_dd, peak_closed, closed_dd
        equity = value
        peak_equity = max(peak_equity, equity)
        equity_dd = max(equity_dd, (peak_equity - equity) / peak_equity)
        peak_cash = max(peak_cash, cash)
        cash_dd = max(cash_dd, (peak_cash - cash) / peak_cash)
        closed = (float(cash_exact + fee_exact - position_funding_exact) if venue else cash + fee) if position is not None else cash
        peak_closed = max(peak_closed, closed)
        closed_dd = max(closed_dd, (peak_closed - closed) / peak_closed)

    def market(quote, buy):
        return (venue.market_price(quote, cfg.slippage, buy) if venue else
                quote + cfg.slippage * (1 if buy else -1))

    def marked_value(price, side, entry, opening=False):
        if venue:
            return cash_exact + side * (dec(price) - dec(entry))*quantity_exact - fee_exact*(2 if opening else 1)
        return cash + side * (price - entry)*quantity - fee*(2 if opening else 1)

    def exact_margin(entry):
        return dec(entry)*quantity_exact*dec(venue.initial_margin_fraction)

    def margin_level(marked):
        nonlocal minimum_margin_level
        if venue:
            level = marked / exact_margin(position['entry'])
            value = float(level)
            minimum_margin_level = value if minimum_margin_level is None else min(minimum_margin_level, value)
            return level
        return None

    def close_position(ts, bid, ask, price, reason):
        nonlocal cash, cash_exact, position, margin_stop_outs
        side = position['side_sign']
        gross = side * (price - position['entry']) * quantity
        if venue:
            gross_exact = side*(dec(price)-dec(position['entry']))*quantity_exact
            cash_exact += gross_exact - fee_exact
            cash = float(cash_exact)
            gross = float(gross_exact)
            net = float(gross_exact-2*fee_exact+position_funding_exact)
        else:
            cash += gross - fee
            net = gross - 2*fee
        trades.append({k: v for k, v in position.items() if k not in ('side_sign', 'cutoff')} |
                      {'exit_time': ts.isoformat(), 'exit': price, 'exit_bid': bid, 'exit_ask': ask,
                       'reason': reason, 'gross_fill_pnl': gross, 'commission': 2 * fee,
                       'net_pnl': net})
        if reason == 'margin_stop_out':
            margin_stop_outs += 1
        position = None
        mark(cash)

    for tick in ticks:
        ts, bid, ask = tick.timestamp, tick.bid, tick.ask
        if ts.tzinfo is None or ts.utcoffset() != timedelta(0) or (previous is not None and ts < previous):
            raise ValueError('ticks must be ordered with explicit UTC timestamps')
        if not (math.isfinite(bid) and math.isfinite(ask) and 0 < bid <= ask):
            raise ValueError('invalid bid/ask')
        if previous is not None:
            gaps += (ts - previous).total_seconds() > 60
        preceding = previous
        previous = last = ts
        first = first or ts
        count += 1
        mid = bid + (ask - bid) / 2
        if venue:
            bid, ask = venue.quotes(bid, ask, cfg.spread_multiplier)
        else:
            half = (ask - bid) / 2 * cfg.spread_multiplier
            bid, ask = mid - half, mid + half
        if not (0 < bid - cfg.slippage <= ask + cfg.slippage < math.inf):
            raise ValueError('stressed quotes or slippage produce invalid executable prices')

        if position is not None:
            side = position['side_sign']
            if venue:
                # All crossed daily boundaries require a signed rate, including explicit zeros.
                # Apply funding before acting on the first subsequently observed quote.
                for d in venue.crossed_rollovers(preceding, ts):
                    if d not in rates:
                        raise ValueError(f'missing explicit financing rate for {d}')
                    rate = rates[d]
                    amount_exact = dec(cfg.lots)*dec(rate.long_per_lot if side == 1 else rate.short_per_lot)
                    amount = float(amount_exact)
                    if not math.isfinite(amount) or not math.isfinite(cash + amount):
                        raise ValueError('nonfinite financing amount')
                    cash_exact += amount_exact
                    cash = float(cash_exact)
                    position_funding_exact += amount_exact
                    position['financing_pnl'] = float(position_funding_exact)
                    position['financing_events'].append({'date_utc': d, 'cash_amount': amount})
                    total_funding_exact += amount_exact
                    total_funding = float(total_funding_exact)
                    funding_events += 1
            quote = bid if side == 1 else ask
            liquidation = market(quote, side == -1)
            marked = marked_value(liquidation, side, position['entry'])
            level = margin_level(marked)
            reason = None
            exit_price = liquidation
            # Conservative margin liquidation wins when several exit conditions are observable together.
            if venue and level <= dec(venue.stop_out_fraction):
                reason = 'margin_stop_out'
            elif ts >= position['cutoff']:
                reason = 'session_end' if ts.date() == position['cutoff'].date() else 'delayed_session_end'
            elif side * (quote - position['stop']) <= 0:
                reason = 'stop'
            elif side * (quote - position['target']) >= 0:
                reason = 'target'
                exit_price = position['target']  # limit, no assumed positive gap improvement
            if reason:
                close_position(ts, bid, ask, exit_price, reason)
            else:
                mark(float(marked))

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
                entry = market(ask if side == 1 else bid, side == 1)
                quote = bid if side == 1 else ask
                liquidation = market(quote, side == -1)
                stop, target = (venue.levels(entry, side, cfg.stop_distance, cfg.target_distance) if venue else
                                (entry - side * cfg.stop_distance, entry + side * cfg.target_distance))
                required = venue.required_margin(entry, quantity) if venue else None
                entry_marked = marked_value(liquidation, side, entry, opening=True)
                if not venue and cash < entry * quantity + 2 * fee:
                    rejected += 1
                elif not (0 < stop < math.inf and 0 < target < math.inf):
                    raise ValueError('stop or target price may become nonpositive')
                elif venue and entry_marked < exact_margin(entry):
                    rejected_margin += 1
                elif venue and not venue.valid_stop_target(quote, side, stop, target):
                    rejected_stops += 1
                else:
                    position = {'side_sign': side, 'side': 'long' if side == 1 else 'short',
                                'signal_time': current.isoformat(), 'entry_time': ts.isoformat(), 'entry': entry,
                                'entry_bid': bid, 'entry_ask': ask,
                                'stop': stop, 'target': target,
                                'cutoff': cutoff}
                    if venue:
                        position.update(required_margin=required, financing_pnl=0.0, financing_events=[])
                        max_margin = max(max_margin, required)
                        position_funding_exact = dec(0)
                        cash_exact -= fee_exact
                        cash = float(cash_exact)
                    else:
                        cash -= fee
                    marked = marked_value(liquidation, side, entry)
                    mark(float(marked))
                    level = margin_level(marked)
                    # A stop already crossed by the entry spread is executable immediately.
                    if venue and level <= dec(venue.stop_out_fraction):
                        close_position(ts, bid, ask, liquidation, 'margin_stop_out')
                    elif side * (quote - position['stop']) <= 0:
                        close_position(ts, bid, ask, liquidation, 'stop_at_entry')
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
    config = asdict(cfg)
    if venue is None:
        config.pop('venue')  # maintain baseline report schema for existing callers
    report = {'model': ('offline illustrative fixed-entry-margin single-position CFD model; no live execution' if venue else
                        'offline cash-backed tick benchmark; no broker margin or live execution'),
            'signal_rule': asdict(rule), 'entry_signal_attempts': attempts,
            'closed_position_seconds': closed_seconds, 'open_position_seconds_at_end': open_seconds,
            'total_observed_position_seconds': closed_seconds + open_seconds,
            'configuration': config, 'first_tick': first.isoformat(), 'last_tick': last.isoformat(),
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
    if venue:
        ending_margin = position['required_margin'] if position else 0.0
        report.update(entries_rejected_insufficient_margin=rejected_margin, entries_rejected_stop_distance=rejected_stops,
                      margin_stop_out_count=margin_stop_outs, maximum_required_margin=max_margin,
                      minimum_observed_margin_level_pct=100*minimum_margin_level if minimum_margin_level is not None else None,
                      ending_required_margin=ending_margin, ending_free_margin=equity-ending_margin,
                      financing_event_count=funding_events, total_financing_pnl=total_funding,
                      venue_model_certified=False, performance_evaluation_approved=False)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ticks', type=Path)
    parser.add_argument('--source', required=True)
    parser.add_argument('--revision', required=True, help='Code revision or explicit local-development identifier')
    parser.add_argument('--venue-spec', type=Path, help='Explicit offline illustrative venue JSON; defaults to original cash-backed model')
    parser.add_argument('--range-start', type=time.fromisoformat, default=time(7))
    parser.add_argument('--range-end', type=time.fromisoformat, default=time(8))
    parser.add_argument('--session-end', type=time.fromisoformat, default=time(15))
    for name in ('initial_cash', 'lots', 'units_per_lot', 'stop_distance', 'target_distance',
                 'spread_multiplier', 'slippage', 'commission_per_lot_side'):
        parser.add_argument('--' + name.replace('_', '-'), type=float, default=getattr(TickConfig(), name))
    args = vars(parser.parse_args())
    path, source, revision = (args.pop(k) for k in ('ticks', 'source', 'revision'))
    venue_path = args.pop('venue_spec')
    venue_digest = sha256(venue_path) if venue_path else None
    args['venue'] = load_venue(venue_path) if venue_path else None
    digest = sha256(path)
    for _ in development_only(read_ticks(path)):
        pass  # preflight entire file before calculating any performance
    if sha256(path) != digest:
        raise ValueError('input modified during preflight')
    result = simulate_ticks(development_only(read_ticks(path)), TickConfig(**args))
    if sha256(path) != digest:
        raise ValueError('input modified during simulation')
    if venue_path:
        if sha256(venue_path) != venue_digest:
            raise ValueError('venue specification modified during simulation')
        result['venue_spec_sha256'] = venue_digest
    result.update(performance_evaluation_approved=False, research_scope='engineering only', data_source=source, data_sha256=digest, code_revision=revision, price_type='bid/ask; midpoint signals')
    print(json.dumps(result, indent=2, default=str, allow_nan=False))


if __name__ == '__main__':
    main()
