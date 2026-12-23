"""Invented terminal responses only."""
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

from trading_lab.mt5_readonly import ReaderError, VERSION, demo_reader


class DemoReaderTests(TestCase):
    def setUp(self):
        self.now = datetime(2026, 1, 5, 12, tzinfo=UTC)
        self.start = self.now - timedelta(minutes=15)
        self.api = Mock(ACCOUNT_TRADE_MODE_DEMO=0)
        self.api.__version__ = VERSION
        self.api.account_info.return_value = SimpleNamespace(trade_mode=0)
        self.api.last_error.return_value = (-1, "private diagnostic")
        self.api.initialize.return_value = True

    def reader(self):
        return demo_reader("synthetic", api=self.api, clock=lambda: self.now)

    def tick(self, t):
        sec = int(t.timestamp())
        return dict(time=sec, time_msc=sec * 1000, bid=8., ask=9.)

    def test_demo_gate_and_cleanup(self):
        for mode in (1, 2, None, False):
            self.api.account_info.return_value.trade_mode = mode
            with self.assertRaises(ReaderError), self.reader():
                self.fail("unexpected demo authorization")
        self.assertEqual(self.api.shutdown.call_count, 4)
        self.api.symbols_get.assert_not_called()

    def test_mid_read_switch(self):
        with self.reader() as reader:
            self.api.account_info.side_effect = [SimpleNamespace(trade_mode=i) for i in (0, 2)]
            with self.assertRaises(ReaderError):
                reader.symbols()

    def test_error_redaction(self):
        self.api.symbol_info.return_value = None
        with self.reader() as reader, self.assertRaisesRegex(ReaderError, r"error -1$"):
            reader.contract("fixture")

    def test_quote_age(self):
        with self.reader() as reader:
            for offset in (0, -30, -31, 3600):
                tick = self.tick(self.now + timedelta(seconds=offset))
                self.api.symbol_info_tick.return_value = SimpleNamespace(**tick)
                if offset in (0, -30):
                    self.assertEqual(reader.quote("fixture")["age_ms"], -1000 * offset)
                else:
                    with self.assertRaisesRegex(ReaderError, f"age_ms={-1000 * offset}"):
                        reader.quote("fixture")

    def test_ticks_and_provenance(self):
        tick = self.tick(self.start)
        self.api.copy_ticks_from.return_value = [tick, tick, self.tick(self.now)]
        with self.reader() as reader:
            first = reader.history("fixture", "ticks", self.start, self.now)
            self.assertEqual(first, reader.history("fixture", "ticks", self.start, self.now))
            rows, meta = first
            self.assertEqual(rows, [tick, tick])
            self.assertEqual(meta["provider"], "mt5")
            self.assertEqual(meta["clock_alignment_status"], "unverified")
            self.assertIs(meta["cross_source_alignment_allowed"], False)
            self.assertEqual(meta["epoch_adjustment_ms"], 0)
            self.assertEqual(meta["count"], 2)
            self.assertEqual(len(meta["normalized_sha256"]), 64)
            for bad in (dict(tick, ask=7), dict(tick, time_msc=1), dict(tick, bid=float("nan"))):
                self.api.copy_ticks_from.return_value = [bad]
                with self.assertRaises(ReaderError):
                    reader.history("fixture", "ticks", self.start, self.now)
            self.api.copy_ticks_from.return_value = [tick] * 50001
            with self.assertRaisesRegex(ReaderError, "cap"):
                reader.history("fixture", "ticks", self.start, self.now)

    def test_candles(self):
        bar = dict(time=int(self.start.timestamp()), open=10, high=11, low=9, close=11)
        with self.reader() as reader:
            self.api.copy_rates_range.return_value = [bar]
            self.assertEqual(reader.history("fixture", "m15", self.start, self.now)[0], [bar])
            for invalid in ([], [bar, bar], [dict(bar, high=8)], [dict(bar, time=bar["time"]+1)]):
                self.api.copy_rates_range.return_value = invalid
                with self.assertRaises(ReaderError):
                    reader.history("fixture", "m15", self.start, self.now)

    def test_bad_requests(self):
        with self.reader() as reader:
            for start in (self.start.replace(tzinfo=None), self.now, self.now - timedelta(hours=2)):
                with self.assertRaises(ValueError):
                    reader.history("fixture", "ticks", start, self.now)
            self.api.copy_ticks_from.assert_not_called()

    def test_discovery_and_contract(self):
        self.api.symbols_get.return_value = [SimpleNamespace(name="fixture")]
        self.api.symbol_info.return_value = SimpleNamespace(trade_contract_size=10, volume_min=1,
            volume_max=10, volume_step=1, trade_tick_size=.1, point=.1)
        with self.reader() as reader:
            self.assertEqual(reader.symbols(), ("fixture",))
            self.assertEqual(reader.contract("fixture")["trade_contract_size"], 10)
        with self.assertRaisesRegex(ReaderError, "closed"):
            reader.symbols()
