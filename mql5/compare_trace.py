"""Compare one MT5 synthetic replay journal against the Python benchmark."""
import argparse
from collections import Counter
from datetime import datetime
import math
from pathlib import Path

from trading_lab.tick_execution import TickConfig, read_ticks, simulate_ticks

FIXTURE = Path(__file__).with_name("synthetic.csv")


def expected_events(capital=10000.0):
    ticks = list(read_ticks(FIXTURE))
    previous_count = 0
    for i, tick in enumerate(ticks, 1):
        # Small fixed fixture: prefix replay obtains each mark without changing the simulator.
        report = simulate_ticks(ticks[:i], TickConfig(initial_cash=float(capital)))
        if report["trade_count"] > previous_count:
            trade = report["trades"][-1]
            times = [int(datetime.fromisoformat(trade[k]).timestamp())
                     for k in ("signal_time", "entry_time", "exit_time")]
            yield ["TRADE", *times, 1 if trade["side"] == "long" else -1,
                   trade["entry"], trade["exit"], trade["reason"], trade["net_pnl"]]
        position = report["open_position_at_end"]
        yield ["MARK", int(tick.timestamp.timestamp()), report["ending_cash"],
               report["ending_marked_equity"], report["marked_equity_drawdown_pct"],
               report["closed_balance_drawdown_pct"], position["side_sign"] if position else 0]
        previous_count = report["trade_count"]
    yield ["END", len(ticks)]


def compare_ticks(lines):
    """Require exact ordered native milliseconds and round-trip bid/ask doubles."""
    actual = [line.split("V01TICK,", 1)[1].strip().split(",") for line in lines if "V01TICK," in line]
    expected = [(int(t.timestamp.timestamp()) * 1000, t.bid, t.ask) for t in read_ticks(FIXTURE)]
    observed = [(int(ms), float(bid), float(ask)) for _, ms, bid, ask in actual]
    if expected != observed:
        missing = sum((Counter(expected) - Counter(observed)).values())
        extra = sum((Counter(observed) - Counter(expected)).values())
        first = next((i for i, pair in enumerate(zip(expected, observed), 1)
                      if pair[0] != pair[1]), min(len(expected), len(observed)) + 1)
        raise ValueError(f"Delivery differs at tick {first}: missing={missing}, extra={extra}, "
                         f"expected={len(expected)}, received={len(observed)}")
    if any(int(fields[0]) != i for i, fields in enumerate(actual, 1)):
        raise ValueError("Native sequence numbers differ")
    return len(expected)


def compare(lines, capital=10000.0):
    actual = [line.strip().split("V01", 1)[1].split(",")
              for line in lines if any(key in line for key in ("V01TRADE,", "V01MARK,", "V01END,"))]
    expected = list(expected_events(capital))
    if len(actual) != len(expected):
        raise ValueError(f"Expected {len(expected)} events, found {len(actual)}")
    for i, (event, reference) in enumerate(zip(actual, expected), 1):
        if len(event) != len(reference):
            raise ValueError(f"Wrong number of fields at event {i}")
        for field, value in zip(event, reference):
            if isinstance(value, float):
                match = math.isclose(float(field), value, abs_tol=1e-8, rel_tol=0)
            else:
                match = field == str(value)
            if not match:
                raise ValueError(f"Event {i}: expected {value}, received {field}")
    return len(expected)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("journal", type=Path)
    parser.add_argument("--native", action="store_true")
    parser.add_argument("--capital", type=float, default=10000.0)
    args = parser.parse_args()
    data = args.journal.read_bytes()
    encoding = "utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
    lines = data.decode(encoding).splitlines()
    if args.native:
        print(f"{compare_ticks(lines)} native ticks matched")
    print(f"{compare(lines, args.capital)} synthetic events matched")
