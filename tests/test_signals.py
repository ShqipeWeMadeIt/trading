import unittest
from dataclasses import replace
from datetime import datetime, time, timedelta, timezone

from trading_lab.signals import SignalRule, SignalContext, signal
from trading_lab.tick_execution import simulate_ticks
from test_tick_execution import t, CFG


class SignalTests(unittest.TestCase):
    def context(self, minute=30, close=102, high=101, low=99, first=100):
        return SignalContext(datetime(2016,1,4,7,minute,tzinfo=timezone.utc),
                             datetime(2016,1,4,7,15,tzinfo=timezone.utc),
                             datetime(2016,1,4,8,0,tzinfo=timezone.utc),
                             timedelta(minutes=15), first, high, low, close)

    def test_validate_rules_and_seeds(self):
        for name, seed in [('bogus',None), ('random_time_direction',None), ('random_time_direction',-1),
                           ('random_breakout_direction',True), ('range_breakout',10)]:
            with self.subTest(name=name, seed=seed), self.assertRaises(ValueError):
                SignalRule(name,seed)

    def test_explicit_baseline_identical_to_default(self):
        ticks=[t('07:00',100), t('07:15',102), t('07:30',103), t('07:31',107)]
        a=simulate_ticks(ticks,CFG)
        b=simulate_ticks(ticks,CFG,rule=SignalRule('range_breakout'))
        self.assertEqual(a,b)
        self.assertEqual(a['entry_signal_attempts'],1)
        self.assertEqual(a['total_observed_position_seconds'],60)

    def test_no_trade_zero_exposure(self):
        r=simulate_ticks([t('07:00',100),t('07:15',102),t('07:30',103),t('08:00',105)],
                         CFG,rule=SignalRule('no_trade'))
        self.assertEqual(r['trade_count'],0)
        self.assertEqual(r['entry_signal_attempts'],0)
        self.assertEqual(r['total_observed_position_seconds'],0)
        self.assertEqual(r['ending_cash'],CFG.initial_cash)
        self.assertEqual(r['marked_equity_drawdown_pct'],0)

    def test_trend_can_signal_inside_range_and_waits_for_closed_bar(self):
        # Range high 105, low 100; first post-range close 102 inside range.
        prefix=[t('07:00',100),t('07:01',105),t('07:15',102)]
        rule=SignalRule('opening_trend')
        self.assertIsNone(simulate_ticks(prefix,CFG,rule=rule)['open_position_at_end'])
        r=simulate_ticks(prefix+[t('07:30',101),t('08:00',103)],CFG,rule=rule)
        self.assertEqual(r['trades'][0]['side'],'long')
        self.assertEqual(r['trades'][0]['entry_time'],'2016-01-04T07:30:00+00:00')
        self.assertEqual(simulate_ticks(prefix+[t('07:30',101),t('08:00',103)],CFG)['trade_count'],0)
        self.assertEqual(signal(rule,self.context(close=98)),-1)
        self.assertEqual(signal(rule,self.context(minute=45,close=98)),0)
        self.assertEqual(signal(rule,self.context(close=100)),0)

    def test_random_direction_at_breakout_does_not_depend_on_sign(self):
        rule=SignalRule('random_breakout_direction',123)
        a=signal(rule,self.context(close=102))
        b=signal(rule,self.context(close=98))
        self.assertIn(a,[-1,1])
        self.assertEqual(a,b)
        self.assertEqual(signal(rule,self.context(close=100)),0)
        ticks=[t('07:00',100),t('07:15',102),t('07:30',103),t('08:00',104)]
        r=simulate_ticks(ticks,CFG,rule=rule)
        self.assertEqual(r['trades'][0]['side'],'long' if a==1 else 'short')
        self.assertEqual(r,simulate_ticks(ticks,CFG,rule=rule))

    def test_seeded_time_control_selects_one_boundary_and_does_not_look_ahead(self):
        rule=SignalRule('random_time_direction',42)
        contexts=[self.context(minute=m,close=100) for m in (30,45)]
        selected=[c for c in contexts if signal(rule,c)]
        self.assertEqual(len(selected),1)
        c=selected[0]
        self.assertEqual(signal(rule,replace(c,completed_close=110)),signal(rule,c))
        ticks=[t('07:00',100),t('07:15',100),t('07:30',100),t('07:45',100),t('08:00',100)]
        r=simulate_ticks(ticks,CFG,rule=rule)
        self.assertEqual(r['trade_count'],1)
        self.assertEqual(r['trades'][0]['entry_time'],c.boundary.isoformat())
        self.assertEqual(r,simulate_ticks(ticks,CFG,rule=rule))

    def test_open_exposure_ends_at_last_observed_quote(self):
        ticks=[t('07:00',100),t('07:15',102),t('07:30',103),t('07:34',103)]
        r=simulate_ticks(ticks,CFG,rule=SignalRule('opening_trend'))
        self.assertIsNotNone(r['open_position_at_end'])
        self.assertEqual(r['closed_position_seconds'],0)
        self.assertEqual(r['open_position_seconds_at_end'],240)
        self.assertEqual(r['total_observed_position_seconds'],240)

    def test_rejected_entry_is_an_attempt_not_exposure(self):
        ticks=[t('07:00',100),t('07:15',102),t('07:30',103),t('07:45',105),t('08:00',106)]
        r=simulate_ticks(ticks,replace(CFG,initial_cash=10),rule=SignalRule('opening_trend'))
        self.assertEqual(r['entry_signal_attempts'],1)
        self.assertEqual(r['entries_rejected_insufficient_cash'],1)
        self.assertEqual(r['total_observed_position_seconds'],0)

    def test_gap_blocks_controls_and_cutoff_has_no_new_entry(self):
        for name, seed in [('opening_trend',None),('random_breakout_direction',1),('random_time_direction',1)]:
            with self.subTest(name=name):
                r=simulate_ticks([t('07:00',100),t('07:15',102),t('07:45',103),t('08:00',104)],
                                 CFG,rule=SignalRule(name,seed))
                self.assertEqual(r['entry_signal_attempts'],0)
                self.assertIsNone(r['open_position_at_end'])
        r=simulate_ticks([t('07:00',100),t('07:15',102),t('07:30',103)],
                         replace(CFG,session_end=time(7,30)),rule=SignalRule('random_time_direction',1))
        self.assertEqual(r['entry_signal_attempts'],0)


if __name__ == '__main__':
    unittest.main()
