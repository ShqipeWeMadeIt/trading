import unittest
from dataclasses import replace

from mql5.compare_trace import FIXTURE, compare_ticks, expected_events
from trading_lab.tick_execution import TickConfig, read_ticks, simulate_ticks


class NativeFixtureTests(unittest.TestCase):
    def setUp(self):
        self.ticks = list(read_ticks(FIXTURE))
        self.lines = [
            f"V01TICK,{i},{int(t.timestamp.timestamp()) * 1000},{t.bid},{t.ask}"
            for i, t in enumerate(self.ticks, 1)
        ]

    def test_delivery_mutations(self):
        self.assertEqual(compare_ticks(self.lines), 33)
        for name, lines in {
            "missing": self.lines[:-1],
            "duplicate": self.lines + self.lines[-1:],
            "reordered": self.lines[:3][::-1] + self.lines[3:],
            "generated": [self.lines[0].replace(",100.2", ",100.2000000001"), *self.lines[1:]],
            "millisecond": [self.lines[0].replace("000,", "001,", 1), *self.lines[1:]],
        }.items():
            with self.subTest(name=name), self.assertRaises(ValueError):
                compare_ticks(lines)

    def test_small_account_and_defaults(self):
        events = list(expected_events(50))
        self.assertFalse(any(e[0] == "TRADE" for e in events))
        self.assertTrue(all(e[2:6] == [50, 50, 0, 0] for e in events if e[0] == "MARK"))
        self.assertEqual(list(expected_events()), list(expected_events(10000)))

    def test_open_position_and_costs(self):
        config = TickConfig(spread_multiplier=2, slippage=.25)
        result = simulate_ticks(self.ticks[:6], config)
        self.assertEqual(result["trade_count"], 0)
        self.assertAlmostEqual(result["open_position_at_end"]["entry"], 103.55)
        self.assertAlmostEqual(result["ending_cash"], 9999.95)
        self.assertAlmostEqual(result["ending_marked_equity"], 9999.0)
        self.assertEqual(result["closed_balance_drawdown_pct"], 0)

    def test_late_start_blocks_attempt(self):
        result = simulate_ticks(self.ticks[1:7])
        self.assertEqual(result["sessions_blocked_by_pre_entry_bar_gaps"], 1)
        self.assertEqual(result["entry_signal_attempts"], 0)

    def test_nonfinite_or_crossed_quotes_rejected_before_signal(self):
        for bid, ask in [(0, 1), (2, 1), (float("nan"), 2), (1, float("inf"))]:
            with self.subTest(bid=bid, ask=ask), self.assertRaises(ValueError):
                simulate_ticks([*self.ticks[:5], replace(self.ticks[5], bid=bid, ask=ask)])
