import unittest
from datetime import datetime, time, timedelta, timezone

from trading_lab.baseline import Bar, Config, simulate


class BaselineTests(unittest.TestCase):
    def setUp(self):
        self.cfg = Config(range_start=time(7), range_end=time(7, 30), session_end=time(8, 30),
                          stop_distance=2, target_distance=3, spread=0.2, slippage=0.1, fee_per_side=0.05)
        self.start = datetime(2026, 1, 5, 7, tzinfo=timezone.utc)

    def bars(self, overrides=None):
        rows = [(100, 101, 99, 100), (100, 101, 99, 100), (100, 103, 100, 102),
                (102, 106, 101, 105), (105, 106, 104, 105), (105, 106, 104, 105), (105, 106, 104, 105)]
        for i, row in (overrides or {}).items():
            rows[i] = row
        return [Bar(self.start + timedelta(minutes=15*i), *row) for i, row in enumerate(rows)]

    def test_confirmed_signal_fills_next_open_and_costs(self):
        r = simulate(self.bars(), self.cfg)
        t = r['trades'][0]
        self.assertEqual(t['entry_time'], (self.start + timedelta(minutes=45)).isoformat())
        self.assertEqual(t['entry'], 102)
        self.assertEqual(t['reason'], 'target')
        self.assertAlmostEqual(r['net_pnl'], 2.5)

    def test_ambiguous_bar_stops_first(self):
        r = simulate(self.bars({3: (102, 106, 99, 105)}), self.cfg)
        self.assertEqual(r['trades'][0]['reason'], 'stop')
        self.assertAlmostEqual(r['net_pnl'], -2.5)
        self.assertGreater(r['sampled_equity_drawdown_pct'], 0)

    def test_gap_stop_at_open(self):
        r = simulate(self.bars({3: (102, 103, 101, 102), 4: (97, 98, 96, 97)}), self.cfg)
        self.assertEqual(r['trades'][0]['reason'], 'stop_gap')
        self.assertAlmostEqual(r['net_pnl'], -5.5)

    def test_missing_bar_excludes_session(self):
        bars = self.bars()
        r = simulate(bars[:3] + bars[4:], self.cfg)
        self.assertEqual(r['trade_count'], 0)
        self.assertEqual(r['skipped_incomplete_sessions'], 1)

    def test_invalid_or_duplicate_bars_rejected(self):
        with self.assertRaises(ValueError):
            simulate(self.bars() + [self.bars()[-1]], self.cfg)
        with self.assertRaises(ValueError):
            simulate(self.bars({2: (100, 99, 98, 102)}), self.cfg)

    def test_short(self):
        r = simulate(self.bars({2: (100, 100, 97, 98), 3: (98, 99, 94, 95)}), self.cfg)
        self.assertEqual(r['trades'][0]['side'], 'short')
        self.assertAlmostEqual(r['net_pnl'], 2.5)

    def test_cutoff_exit(self):
        r = simulate(self.bars({3: (102, 103, 101, 102), 4: (102, 103, 101, 102), 5: (102, 103, 101, 102), 6: (103, 104, 102, 103)}), self.cfg)
        self.assertEqual(r['trades'][0]['reason'], 'session_end')
        self.assertAlmostEqual(r['net_pnl'], 0.5)

    def test_no_signal(self):
        rows = {i: (100, 101, 99, 100) for i in range(2, 7)}
        self.assertEqual(simulate(self.bars(rows), self.cfg)['trade_count'], 0)


if __name__ == '__main__':
    unittest.main()
