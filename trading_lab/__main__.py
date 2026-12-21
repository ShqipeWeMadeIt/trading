import argparse
import json
from dataclasses import asdict
from datetime import time
from pathlib import Path

from trading_lab.baseline import Config, read_csv, simulate
from trading_lab.ingest import sha256
from trading_lab.partition_guard import development_only, SYNTHETIC_OHLC_SHA256


def main():
    parser = argparse.ArgumentParser(description='Offline OHLC range-breakout research (not a trading system).')
    parser.add_argument('csv', type=Path)
    parser.add_argument('--source', required=True, help='Data provenance label, e.g. synthetic fixture or broker export')
    parser.add_argument('--range-start', type=time.fromisoformat, default=time(7))
    parser.add_argument('--range-end', type=time.fromisoformat, default=time(8))
    parser.add_argument('--session-end', type=time.fromisoformat, default=time(15))
    parser.add_argument('--stop-distance', type=float, default=2.0)
    parser.add_argument('--target-distance', type=float, default=3.0)
    parser.add_argument('--spread', type=float, default=0.30)
    parser.add_argument('--slippage', type=float, default=0.10)
    parser.add_argument('--fee-per-side', type=float, default=0.05)
    parser.add_argument('--quantity', type=float, default=1.0)
    parser.add_argument('--initial-cash', type=float, default=1000.0)
    args = parser.parse_args()
    config = Config(range_start=args.range_start, range_end=args.range_end, session_end=args.session_end,
                    stop_distance=args.stop_distance, target_distance=args.target_distance, spread=args.spread,
                    slippage=args.slippage, fee_per_side=args.fee_per_side, quantity=args.quantity, initial_cash=args.initial_cash)
    digest = sha256(args.csv)
    bars = read_csv(args.csv, config.interval_minutes)
    if sha256(args.csv) != digest:
        raise ValueError('input modified during read')
    if digest not in SYNTHETIC_OHLC_SHA256:
        list(development_only(bars))
    report = simulate(bars, config)
    report.update({'data_source': args.source, 'data_sha256': digest,
                   'performance_evaluation_approved': False, 'research_scope': 'engineering only',
                   'first_bar': bars[0].timestamp.isoformat(), 'last_bar': bars[-1].timestamp.isoformat(),
                   'configuration': asdict(config), 'model': 'OHLC research benchmark; no leverage/margin or live execution'})
    print(json.dumps(report, indent=2, default=str, allow_nan=False))


if __name__ == '__main__':
    main()
