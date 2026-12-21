import gzip
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime, time
from pathlib import Path

from trading_lab.tick_execution import Tick, TickConfig, read_ticks, simulate_ticks


def t(clock, bid, ask=None, day='2016-01-04'):
    return Tick(datetime.fromisoformat(f'{day}T{clock}:00+00:00'), bid, bid if ask is None else ask)


CFG = TickConfig(range_start=time(7), range_end=time(7, 15), session_end=time(8),
                 initial_cash=1000, lots=1, units_per_lot=1,
                 commission_per_lot_side=0.1, slippage=0.1, stop_distance=2, target_distance=3)


class TickTests(unittest.TestCase):
    def long_prefix(self):
        return [t('07:00', 99, 101), t('07:15', 101, 103), t('07:30', 102, 104)]

    def test_long_target_fill_uses_ask_bid_and_cap(self):
        r = simulate_ticks([t('07:00', 99, 101), t('07:15', 101, 103), t('07:30', 103.8, 104), t('07:31', 109, 110)], CFG)
        trade = r['trades'][0]
        self.assertAlmostEqual(trade['entry'], 104.1)
        self.assertAlmostEqual(trade['exit'], 107.1)
        self.assertAlmostEqual(trade['net_pnl'], 2.8)
        self.assertAlmostEqual(r['ending_cash'], 1002.8)
        self.assertGreater(r['marked_equity_drawdown_pct'], 0)
        self.assertEqual(trade['entry_time'], '2016-01-04T07:30:00+00:00')

    def test_published_gold_spread_example_and_round_trip_commission(self):
        # IC Markets EU gold KID illustrative 5 lots × 100 units × $0.09 spread = $45.
        # Reconcile a synthetic unchanged quote, not actual broker fills or a sizing recommendation.
        cfg = replace(CFG, initial_cash=2_000_000, lots=5, units_per_lot=100,
                      slippage=0, commission_per_lot_side=3.5)
        r = simulate_ticks([t('07:00', 1900), t('07:15', 1901),
                            t('07:30', 1902, 1902.09), t('08:00', 1902, 1902.09)], cfg)
        trade = r['trades'][0]
        self.assertEqual(trade['reason'], 'session_end')
        self.assertAlmostEqual(trade['gross_fill_pnl'], -45)
        self.assertAlmostEqual(trade['commission'], 35)
        self.assertAlmostEqual(trade['net_pnl'], -80)
        self.assertAlmostEqual(r['ending_cash'], 1_999_920)

    def test_gap_through_stop_and_fees(self):
        r = simulate_ticks(self.long_prefix() + [t('07:31', 95, 96)], CFG)
        trade = r['trades'][0]
        self.assertEqual(trade['reason'], 'stop_at_entry')
        self.assertAlmostEqual(trade['exit'], 101.9)
        self.assertAlmostEqual(trade['net_pnl'], -2.4)
        # A narrower entry allows the later quote to gap below the stop.
        r = simulate_ticks([t('07:00', 100), t('07:15', 102), t('07:30', 104, 104.2), t('07:31', 95, 96)], CFG)
        self.assertEqual(r['trades'][0]['reason'], 'stop')
        self.assertAlmostEqual(r['trades'][0]['exit'], 94.9)

    def test_short_entry_bid_exit_ask(self):
        r = simulate_ticks([t('07:00', 100), t('07:15', 98), t('07:30', 97, 97.2), t('07:31', 90, 91)], CFG)
        trade = r['trades'][0]
        self.assertEqual(trade['side'], 'short')
        self.assertAlmostEqual(trade['entry'], 96.9)
        self.assertAlmostEqual(trade['exit'], 93.9)
        self.assertAlmostEqual(trade['net_pnl'], 2.8)

    def test_no_future_bar_lookahead_and_unresolved_end(self):
        prefix = [t('07:00', 100), t('07:15', 102)]
        self.assertEqual(simulate_ticks(prefix, CFG)['trade_count'], 0)
        r = simulate_ticks(prefix + [t('07:30', 104, 104.2)], CFG)
        self.assertEqual(r['trade_count'], 0)
        self.assertIsNotNone(r['open_position_at_end'])
        self.assertAlmostEqual(r['ending_cash'], 999.9)
        self.assertAlmostEqual(r['ending_marked_equity'], 999.4)
        self.assertEqual(r['closed_balance_drawdown_pct'], 0)
        self.assertGreater(r['marked_equity_drawdown_pct'], 0)

    def test_missing_bar_before_entry_blocks_but_after_entry_does_not_erase(self):
        r = simulate_ticks([t('07:00', 100), t('07:15', 102), t('07:45', 104)], CFG)
        self.assertEqual(r['sessions_blocked_by_pre_entry_bar_gaps'], 1)
        self.assertIsNone(r['open_position_at_end'])
        r = simulate_ticks([t('07:00', 100), t('07:15', 102), t('07:30', 103), t('08:15', 104)], CFG)
        self.assertEqual(r['trades'][0]['reason'], 'session_end')
        self.assertEqual(r['trade_count'], 1)

    def test_next_day_cutoff_exit(self):
        r = simulate_ticks([t('07:00', 100), t('07:15', 102), t('07:30', 103), t('07:00', 90, day='2016-01-05')], CFG)
        self.assertEqual(r['trades'][0]['reason'], 'delayed_session_end')
        self.assertAlmostEqual(r['trades'][0]['exit'], 89.9)

    def test_cash_backing_and_contract_units(self):
        r = simulate_ticks([t('07:00', 100), t('07:15', 102), t('07:30', 103)], replace(CFG, units_per_lot=20))
        self.assertEqual(r['entries_rejected_insufficient_cash'], 1)
        self.assertIsNone(r['open_position_at_end'])

    def test_stress_spread_changes_executable_price(self):
        prefix = [t('07:00', 100), t('07:15', 102), t('07:30', 103, 103.2)]
        base = simulate_ticks(prefix, CFG)
        stress = simulate_ticks(prefix, replace(CFG, spread_multiplier=3))
        self.assertLess(stress['ending_marked_equity'], base['ending_marked_equity'])

    def test_reject_invalid_or_out_of_order_ticks(self):
        for ticks in ([t('07:00', 101, 99)], [t('07:15', 100), t('07:00', 100)],
                      [Tick(datetime(2016, 1, 4, 7), 100, 100)], []):
            with self.subTest(ticks=ticks), self.assertRaises(ValueError):
                simulate_ticks(ticks, CFG)

    def test_gzip_reader(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'ticks.csv.gz'
            with gzip.open(path, 'wt') as f:
                f.write('timestamp,bid,ask\n2016-01-04T07:00:00+00:00,100,101\n')
            self.assertEqual(list(read_ticks(path)), [t('07:00', 100, 101)])


if __name__ == '__main__':
    unittest.main()
