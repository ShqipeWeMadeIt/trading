import json
import tempfile
import unittest
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

from trading_lab.tick_execution import simulate_ticks
from trading_lab.venue import VenueSpec, FinancingRate, load_venue
from trading_lab.ingest import sha256
from test_tick_execution import CFG, t


# Invented values for exercising the model, not a broker configuration.
SPEC = VenueSpec(source='synthetic unit test', units_per_lot=1, min_lots=0.1,
                 max_lots=10, lot_step=0.1, tick_size=0.05, min_stop_distance=0,
                 initial_margin_fraction=0.1, stop_out_fraction=0.5,
                 rollover_utc='22:00', financing=())


def cfg(**kwargs):
    return replace(CFG, venue=SPEC, **kwargs)


def long_prefix():
    return [t('07:00',100), t('07:15',102), t('07:30',103,103.2)]


class VenueTests(unittest.TestCase):
    def test_bad_spec_and_configuration_fail_closed(self):
        for fields in ({'tick_size':0},{'min_lots':0},{'max_lots':0.05},{'lot_step':float('nan')},
                       {'initial_margin_fraction':1.5},{'stop_out_fraction':0},{'rollover_utc':'22:00+01:00'},
                       {'financing':(FinancingRate('2016-01-04',0,0),FinancingRate('2016-01-04',1,1))}):
            with self.subTest(fields=fields),self.assertRaises(ValueError): replace(SPEC,**fields)
        for fields in ({'lots':0.05},{'lots':0.15},{'lots':10.1},{'units_per_lot':2},{'stop_distance':2.01}):
            with self.subTest(fields=fields),self.assertRaises(ValueError): cfg(**fields)

    def test_adverse_grid_rounding_and_exact_target(self):
        r=simulate_ticks([t('07:00',100),t('07:15',102),t('07:30',103.012,103.213),t('07:31',110,110.2)],cfg(slippage=0.03))
        tr=r['trades'][0]
        self.assertAlmostEqual(tr['entry_bid'],103.0)
        self.assertAlmostEqual(tr['entry_ask'],103.25)
        self.assertAlmostEqual(tr['entry'],103.30)
        self.assertAlmostEqual(tr['target'],106.30)
        self.assertAlmostEqual(tr['exit'],106.30)
        self.assertAlmostEqual(tr['net_pnl'],2.8)
        self.assertAlmostEqual(tr['required_margin'],10.33)

    def test_short_rounding_and_adverse_stop_gap(self):
        r=simulate_ticks([t('07:00',100),t('07:15',98),t('07:30',97.013,97.213),t('07:31',100.011,100.013)],cfg(slippage=0.03))
        tr=r['trades'][0]
        self.assertAlmostEqual(tr['entry'],96.95)
        self.assertAlmostEqual(tr['exit'],100.10)
        self.assertEqual(tr['reason'],'stop')

    def test_margin_reject_and_stop_out_on_gap(self):
        r=simulate_ticks(long_prefix(),cfg(initial_cash=10))
        self.assertEqual(r['entries_rejected_insufficient_margin'],1)
        self.assertIsNone(r['open_position_at_end'])
        r=simulate_ticks(long_prefix()+[t('07:31',90,90.2)],cfg(initial_cash=12,stop_distance=20))
        tr=r['trades'][0]
        self.assertEqual(tr['reason'],'margin_stop_out')
        self.assertAlmostEqual(tr['exit'],89.9)
        self.assertLess(r['ending_cash'],0)
        self.assertEqual(r['margin_stop_out_count'],1)
        self.assertGreater(r['marked_equity_drawdown_pct'],100)
        self.assertEqual(r['ending_required_margin'],0)

    def test_exact_margin_threshold_is_not_rounded_away(self):
        # Exact entry margin 10.33; 50% threshold 5.165. Floating arithmetic alone
        # previously produced 5.16500000000001 and missed this liquidation.
        r=simulate_ticks(long_prefix()+[t('07:31',96.75,96.8)],cfg(initial_cash=12.015,stop_distance=20))
        self.assertAlmostEqual(r['ending_cash'],5.165)
        self.assertEqual(r['margin_stop_out_count'],1)
        self.assertEqual(r['minimum_observed_margin_level_pct'],50)
        r=simulate_ticks(long_prefix()+[t('07:31',96.75,96.8)],cfg(initial_cash=12.016,stop_distance=20))
        self.assertEqual(r['margin_stop_out_count'],0)
        self.assertIsNotNone(r['open_position_at_end'])

    def test_minimum_stop_distance_rejects_before_entry(self):
        spec=replace(SPEC,min_stop_distance=2)
        r=simulate_ticks(long_prefix(),replace(cfg(),venue=spec))
        self.assertEqual(r['entries_rejected_stop_distance'],1)
        self.assertIsNone(r['open_position_at_end'])
        self.assertEqual(r['ending_cash'],CFG.initial_cash)

    def test_financing_crossed_once_long_and_short(self):
        spec=replace(SPEC,financing=(FinancingRate('2016-01-04',-2,1.5),))
        r=simulate_ticks(long_prefix()+[t('07:00',104,104.2,day='2016-01-05')],replace(cfg(),venue=spec))
        tr=r['trades'][0]
        self.assertAlmostEqual(tr['financing_pnl'],-2)
        self.assertAlmostEqual(tr['net_pnl'],tr['gross_fill_pnl']-tr['commission']-2)
        self.assertAlmostEqual(r['ending_cash'],CFG.initial_cash+tr['net_pnl'])
        self.assertEqual(r['financing_event_count'],1)
        self.assertAlmostEqual(r['total_financing_pnl'],-2)
        short=[t('07:00',100),t('07:15',98),t('07:30',97,97.2),t('07:00',96,96.2,day='2016-01-05')]
        tr=simulate_ticks(short,replace(cfg(),venue=spec))['trades'][0]
        self.assertAlmostEqual(tr['financing_pnl'],1.5)

    def test_missing_financing_day_fails_even_weekend_and_explicit_zero_works(self):
        prefix=[t('07:00',100,day='2016-01-08'),t('07:15',102,day='2016-01-08'),t('07:30',103,103.2,day='2016-01-08')]
        ticks=prefix+[t('07:00',103,103.2,day='2016-01-11')]
        incomplete=replace(SPEC,financing=(FinancingRate('2016-01-08',-3,0),))
        with self.assertRaisesRegex(ValueError,'2016-01-09'):
            simulate_ticks(ticks,replace(cfg(),venue=incomplete))
        complete=replace(incomplete,financing=incomplete.financing+(FinancingRate('2016-01-09',0,0),FinancingRate('2016-01-10',0,0)))
        r=simulate_ticks(ticks,replace(cfg(),venue=complete))
        self.assertAlmostEqual(r['total_financing_pnl'],-3)
        self.assertEqual(r['financing_event_count'],3)

    def test_rollover_at_exit_is_charged_before_margin_and_cutoff(self):
        spec=replace(SPEC,financing=(FinancingRate('2016-01-04',-8,0),))
        r=simulate_ticks(long_prefix()+[t('22:00',103,103.2),t('22:00',103,103.2)],
                         replace(cfg(initial_cash=12),venue=spec))
        self.assertEqual(r['financing_event_count'],1)
        self.assertEqual(r['trades'][0]['reason'],'margin_stop_out')
        self.assertAlmostEqual(r['total_financing_pnl'],-8)
        self.assertAlmostEqual(r['ending_cash'],3.4)

    def test_no_position_needs_no_financing_rates(self):
        r=simulate_ticks([t('07:00',100),t('07:00',100,day='2016-01-11')],cfg())
        self.assertEqual(r['financing_event_count'],0)
        self.assertEqual(r['ending_cash'],CFG.initial_cash)

    def test_unresolved_position_marks_margin_and_no_invented_financing(self):
        r=simulate_ticks(long_prefix(),cfg())
        self.assertEqual(r['financing_event_count'],0)
        self.assertAlmostEqual(r['ending_required_margin'],10.33)
        self.assertAlmostEqual(r['ending_free_margin'],r['ending_marked_equity']-10.33)
        self.assertEqual(r['closed_balance_drawdown_pct'],0)
        self.assertIsNotNone(r['open_position_at_end'])

    def test_load_strict_spec(self):
        from dataclasses import asdict
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'venue.json';data=asdict(SPEC);p.write_text(json.dumps(data))
            self.assertEqual(load_venue(p),SPEC)
            data['bogus']=1;p.write_text(json.dumps(data))
            with self.assertRaises(ValueError):load_venue(p)

    def test_synthetic_cli_records_hashes_and_no_approval(self):
        root=Path(__file__).resolve().parents[1]
        ticks=root/'tests/fixtures/synthetic_venue_ticks.csv'
        venue=root/'research/synthetic-venue-spec.json'
        cmd=[sys.executable,'-m','trading_lab.tick_execution',str(ticks),'--source','synthetic',
             '--revision','test','--venue-spec',str(venue),'--range-end','07:15','--session-end','08:00',
             '--initial-cash','12.015','--lots','1','--units-per-lot','1','--stop-distance','20',
             '--target-distance','3','--commission-per-lot-side','0.10']
        result=json.loads(subprocess.check_output(cmd,cwd=root,text=True))
        self.assertEqual(result['data_sha256'],sha256(ticks))
        self.assertEqual(result['venue_spec_sha256'],sha256(venue))
        self.assertEqual(result['margin_stop_out_count'],1)
        self.assertEqual(result['ending_cash'],5.165)
        self.assertFalse(result['performance_evaluation_approved'])


if __name__=='__main__':unittest.main()
