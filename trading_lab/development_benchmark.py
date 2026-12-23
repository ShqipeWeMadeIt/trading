"""Performance-blind development inventory and fixed, development-only benchmark."""
import argparse
from dataclasses import asdict, replace
from datetime import UTC, date, datetime
import json

from pathlib import Path
import random
import subprocess

from trading_lab.coverage import audit, load_calendar, months, month_after, weekdays
from trading_lab.ingest import sha256
from trading_lab.partition_inventory import summarize
from trading_lab.readiness import validate_reviews
from trading_lab.tick_execution import TickConfig, read_ticks, simulate_ticks

START, END = date(2016, 1, 1), date(2021, 1, 1)
FOLDS = (2018, 2019, 2020)
BASE = TickConfig(initial_cash=10000, lots=.01, units_per_lot=100, stop_distance=2,
                  target_distance=3, spread_multiplier=1, slippage=.10, commission_per_lot_side=5)
STRESS = replace(BASE, spread_multiplier=1.5, slippage=.20, commission_per_lot_side=10)


def execution_assumptions():
    configs = {name: json.loads(json.dumps(asdict(config), default=str))
               for name, config in (("base", BASE), ("stress", STRESS))}
    return {"model": "cash_backed", "price_type": "bid/ask; midpoint signals",
            "additional_latency_ms": 0, "partial_fills": False, "financing_charge": 0,
            "scenarios": configs}


def identity(root):
    return summarize(audit(root, START, END), "development")


def year_ticks(root, year):
    if year not in FOLDS:
        raise ValueError("Only fixed development evaluation years are allowed")
    for month in months(date(year, 1, 1), date(year + 1, 1, 1)):
        end = month_after(month)
        for tick in read_ticks(root / f"xauusd-{month:%Y-%m}" / "ticks.csv.gz"):
            if tick.timestamp.tzinfo != UTC or not month <= tick.timestamp.date() < end:
                raise ValueError("Tick outside the declared UTC source month")
            yield tick


def daily_net(report, year):
    daily = dict.fromkeys(weekdays(date(year, 1, 1), date(year + 1, 1, 1)), 0.0)
    for trade in report["trades"]:
        day = datetime.fromisoformat(trade["exit_time"]).date()
        daily[day] = daily.get(day, 0.0) + trade["net_pnl"]
    return {day.isoformat(): daily[day] for day in sorted(daily)}


def lower_bound(series):
    # Five-day moving blocks sampled separately within each evaluation fold.
    rng = random.Random(20261223)
    totals = []
    for _ in range(10000):
        total = 0.0
        for values in series:
            remaining = len(values)
            while remaining:
                start = rng.randrange(len(values) - 4)
                n = min(5, remaining)
                total += sum(values[start:start+n])
                remaining -= n
        totals.append(total)
    return sorted(totals)[499]


def run(root, calendar, approval, evidence_dir):
    # A reviewed, private freeze supplies expected identities independently of this invocation.
    if approval.get("authorization") != "development-benchmark-v1":
        raise ValueError("Missing reviewed development authorization")
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    if revision != approval["revision"] or subprocess.check_output(
            ["git", "status", "--porcelain", "--untracked-files=normal"], text=True).strip():
        raise ValueError("Run requires the reviewed clean revision")
    inv = identity(root)
    digest = inv["complete_partition_file_identity_sha256"]
    if not digest or digest != approval["development_sha256"]:
        raise ValueError("Development identity absent or different from freeze")
    if sha256(calendar) != approval["calendar_sha256"]:
        raise ValueError("Reviewed calendar digest mismatch")
    classifications = load_calendar(calendar, START, END)
    scenarios = execution_assumptions()
    pins = validate_reviews(evidence_dir, approval, inv, classifications, scenarios)
    results = {}
    for name, config in (("base", BASE), ("stress", STRESS)):
        folds = []
        for year in FOLDS:
            report = simulate_ticks(year_ticks(root, year), config)
            trades = report["trades"]
            report["daily_closed_net"] = daily_net(report, year)
            report["expectancy"] = report["closed_trade_net_pnl"]/len(trades) if trades else None
            report["worst_trade"] = min((t["net_pnl"] for t in trades), default=None)
            report["year"] = year
            folds.append(report)
        results[name] = folds
    if identity(root)["complete_partition_file_identity_sha256"] != digest or sha256(calendar) != approval["calendar_sha256"]:
        raise ValueError("Inputs changed during the experiment")
    validate_reviews(evidence_dir, approval, inv, classifications, scenarios)
    base, stress = results["base"], results["stress"]
    lower = lower_bound([list(f["daily_closed_net"].values()) for f in base])
    checks = {
        "positive_base_aggregate": sum(f["closed_trade_net_pnl"] for f in base) > 0,
        "two_positive_base_folds": sum(f["closed_trade_net_pnl"] > 0 for f in base) >= 2,
        "nonnegative_stress_aggregate": sum(f["closed_trade_net_pnl"] for f in stress) >= 0,
        "drawdown_at_most_20_pct": all(f["marked_equity_drawdown_pct"] <= 20 for f in base + stress),
        "flat_fold_ends": all(f["open_position_at_end"] is None for f in base + stress),
        "positive_lower_bound": lower > 0,
    }
    return dict(experiment="development-benchmark-v1", source="HistData normalized UTC bid/ask",
                revision=revision, readiness_sha256=pins, development_inventory=inv, calendar_sha256=approval["calendar_sha256"],
                bootstrap_lower_net=lower, checks=checks, development_screen_passed=all(checks.values()),
                validation_authorized=False, folds=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("inventory", "run"))
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--calendar", type=Path)
    parser.add_argument("--freeze", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Output already exists")
    if args.action == "inventory":
        result = identity(args.root)
    else:
        if not args.calendar or not args.freeze:
            parser.error("Reviewed --calendar and --freeze are required")
        result = run(args.root, args.calendar, json.loads(args.freeze.read_text(encoding="utf-8-sig")),
                     args.freeze.parent)
    encoded = json.dumps(result, indent=2, allow_nan=False, default=str)
    with args.out.open("x", encoding="utf-8") as file:
        file.write(encoded + "\n")
    print(args.out)


if __name__ == "__main__":
    main()
