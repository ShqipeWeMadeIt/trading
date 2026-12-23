"""Optional demo terminal reader. All returned records are local research data."""

from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import json
from math import isfinite
from operator import index


VERSION = "5.0.6231"


class ReaderError(RuntimeError):
    """A safe-to-display diagnostic without native account or terminal details."""


def utc_now():
    return datetime.now(UTC)


def epoch_fields(row):
    seconds, millis = index(row["time"]), index(row["time_msc"])
    if seconds <= 0 or millis // 1000 != seconds:
        raise ReaderError("Inconsistent tick epoch fields")
    return seconds, millis


def quote_row(row):
    seconds, millis = epoch_fields(row)
    bid, ask = float(row["bid"]), float(row["ask"])
    if not (0 < bid <= ask and isfinite(ask)):
        raise ReaderError("Invalid bid/ask")
    return dict(time=seconds, time_msc=millis, bid=bid, ask=ask)


@contextmanager
def demo_reader(terminal_path, *, api=None, clock=utc_now):
    """Use a dedicated terminal configured by the operator before attachment."""
    if api is None:
        try:
            import MetaTrader5 as api
        except ImportError:
            raise ReaderError("Install the optional Windows MT5 requirements") from None
    if api.__version__ != VERSION or not terminal_path:
        raise ReaderError("Pinned MT5 version and explicit terminal path required")
    reader = _Reader(api, clock)
    try:
        reader._call(api.initialize, str(terminal_path), timeout=10000)
        reader.verify()
        yield reader
    finally:
        reader.closed = True
        api.shutdown()


class _Reader:
    def __init__(self, api, clock):
        self._api = api
        self.clock = clock
        self.closed = False

    def _call(self, fn, *args, **kwargs):
        if self.closed:
            raise ReaderError("Reader is closed")
        try:
            result = fn(*args, **kwargs)
        except Exception:
            raise ReaderError("Terminal call failed") from None
        if result is None or result is False:
            code = self._api.last_error()[0]
            raise ReaderError(f"Terminal returned error {int(code)}")
        return result

    def verify(self):
        mode = getattr(self._call(self._api.account_info), "trade_mode", None)
        if type(mode) is not int or mode != self._api.ACCOUNT_TRADE_MODE_DEMO:
            raise ReaderError("Verified demo account required")

    def _read(self, fn, *args):
        self.verify()
        result = self._call(fn, *args)
        self.verify()
        return result

    def symbols(self):
        return tuple(s.name for s in self._read(self._api.symbols_get))

    def contract(self, symbol):
        info = self._read(self._api.symbol_info, symbol)
        fields = ("trade_contract_size", "volume_min", "volume_step", "volume_max",
                  "trade_tick_size", "point")
        result = {key: float(getattr(info, key)) for key in fields}
        if any(not isfinite(v) or v <= 0 for v in result.values()) or result["volume_max"] < result["volume_min"]:
            raise ReaderError("Invalid contract specification")
        return result

    def quote(self, symbol):
        before = self.clock()
        tick = self._read(self._api.symbol_info_tick, symbol)
        after = self.clock()
        if any(t.utcoffset() != timedelta(0) for t in (before, after)) or after < before:
            raise ReaderError("Invalid UTC clock bracket")
        row = quote_row({k: getattr(tick, k) for k in ("time", "time_msc", "bid", "ask")})
        age = int(after.timestamp() * 1000) - row["time_msc"]
        if not 0 <= age <= 30000 or after - before > timedelta(seconds=30):
            raise ReaderError(f"Freshness unresolved: tick_ms={row['time_msc']} "
                              f"utc_before={before.isoformat()} utc_after={after.isoformat()} age_ms={age}")
        return dict(**row, age_ms=age, utc_before=before.isoformat(), utc_after=after.isoformat())

    def history(self, symbol, kind, start, end):
        """Whole-second UTC [start, end). M15 bars must have closed by end."""
        if kind not in ("ticks", "m15"):
            raise ValueError("Expected ticks or m15")
        if any(t.utcoffset() != timedelta(0) or t.microsecond for t in (start, end)):
            raise ValueError("Expected whole-second UTC bounds")
        limit = timedelta(hours=1) if kind == "ticks" else timedelta(days=7)
        if not timedelta(0) < end - start <= limit or end > self.clock():
            raise ValueError("Invalid historical interval")
        lo, hi = int(start.timestamp()), int(end.timestamp())
        if kind == "ticks":
            # One extra row distinguishes an oversized interval from an exact fit.
            raw = self._read(self._api.copy_ticks_from, symbol, start, 50001, self._api.COPY_TICKS_INFO)
        else:
            raw = self._read(self._api.copy_rates_range, symbol, self._api.TIMEFRAME_M15,
                             start, end - timedelta(seconds=1))
        rows = []
        previous = -1
        for item in raw:
            sec = index(item["time"])
            if sec < lo:
                raise ReaderError("History precedes request")
            if kind == "ticks":
                if sec >= hi:
                    break  # MT5 returns ticks in chronological order from start.
                row = quote_row(item)
                stamp = row["time_msc"]
                if stamp < previous:
                    raise ReaderError("Unordered ticks")
                previous = stamp
                if len(rows) == 50000:
                    raise ReaderError("Tick cap exceeded; shorten interval")
            else:
                if sec >= hi or sec % 900 or sec <= previous:
                    raise ReaderError("Invalid M15 timestamp")
                previous = sec
                if sec + 900 > hi:
                    continue
                row = {k: float(item[k]) for k in ("open", "high", "low", "close")}
                if (not all(isfinite(v) and v > 0 for v in row.values())
                        or not row["low"] <= min(row["open"], row["close"])
                        <= max(row["open"], row["close"]) <= row["high"]):
                    raise ReaderError("Invalid candle")
                row["time"] = sec
            rows.append(row)
        if not rows:
            raise ReaderError("No observations in requested interval")
        digest = sha256(json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        return rows, dict(source="MT5 demo terminal", provider="mt5",
                          clock_alignment_status="unverified", cross_source_alignment_allowed=False,
                          package=VERSION, symbol=symbol, kind=kind,
                          price_type="bid/ask" if kind == "ticks" else "terminal chart OHLC",
                          start_utc=start.isoformat(), end_exclusive_utc=end.isoformat(),
                          retrieved_utc=self.clock().isoformat(), epoch_adjustment_ms=0,
                          count=len(rows), normalized_sha256=digest)
