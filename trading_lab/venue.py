"""Explicit, illustrative single-position CFD constraints; never a broker connection."""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from pathlib import Path


def dec(value: float) -> Decimal:
    return Decimal(str(value))


def finite_number(value: object) -> bool:
    return type(value) in (float, int) and math.isfinite(value)


@dataclass(frozen=True)
class FinancingRate:
    date_utc: str
    long_per_lot: float
    short_per_lot: float

    def __post_init__(self):
        if (not isinstance(self.date_utc, str) or date.fromisoformat(self.date_utc).isoformat() != self.date_utc
                or not all(finite_number(x) for x in (self.long_per_lot,self.short_per_lot))):
            raise ValueError('financing requires ISO UTC date and finite signed cash amounts per lot')


@dataclass(frozen=True)
class VenueSpec:
    source: str
    units_per_lot: float
    min_lots: float
    max_lots: float
    lot_step: float
    tick_size: float
    min_stop_distance: float
    initial_margin_fraction: float
    stop_out_fraction: float
    rollover_utc: str
    financing: tuple[FinancingRate, ...]

    def __post_init__(self):
        if not isinstance(self.source,str) or not self.source.strip():
            raise ValueError('explicit venue assumptions/source required')
        values = (self.units_per_lot,self.min_lots,self.max_lots,self.lot_step,self.tick_size,
                  self.min_stop_distance,self.initial_margin_fraction,self.stop_out_fraction)
        if not all(finite_number(x) for x in values):
            raise ValueError('venue constraints must be finite numeric values')
        if (min(self.units_per_lot,self.min_lots,self.lot_step,self.tick_size) <= 0 or
                self.max_lots < self.min_lots or self.min_stop_distance < 0 or
                not 0 < self.initial_margin_fraction <= 1 or not 0 < self.stop_out_fraction <= 1):
            raise ValueError('invalid venue constraint ranges')
        if (dec(self.max_lots)-dec(self.min_lots)) % dec(self.lot_step):
            raise ValueError('max_lots must align to the minimum-anchored volume grid')
        try:
            cutoff = time.fromisoformat(self.rollover_utc)
        except (ValueError,TypeError) as exc:
            raise ValueError('rollover requires an explicit UTC HH:MM clock time') from exc
        if cutoff.tzinfo or cutoff.second or cutoff.microsecond or cutoff.isoformat(timespec='minutes') != self.rollover_utc:
            raise ValueError('rollover requires an explicit UTC HH:MM clock time')
        if not isinstance(self.financing,tuple) or any(not isinstance(x,FinancingRate) for x in self.financing):
            raise ValueError('financing must be an immutable tuple of explicit daily rates')
        if len({x.date_utc for x in self.financing}) != len(self.financing):
            raise ValueError('duplicate financing date')

    def validate_order_config(self, lots: float, units: float, stop: float, target: float):
        if units != self.units_per_lot:
            raise ValueError('configuration contract units must match the venue specification')
        if not self.min_lots <= lots <= self.max_lots or (dec(lots)-dec(self.min_lots)) % dec(self.lot_step):
            raise ValueError('lots violate minimum, maximum or volume step; no automatic adjustment')
        if any(dec(x) % dec(self.tick_size) for x in (stop,target)):
            raise ValueError('stop and target distances must be exact price-increment multiples')

    def grid(self, price: Decimal, buy: bool) -> float:
        increment = dec(self.tick_size)
        result = float((price/increment).to_integral_value(rounding=ROUND_CEILING if buy else ROUND_FLOOR)*increment)
        if not math.isfinite(result) or result <= 0:
            raise ValueError('rounded execution price is invalid')
        return result

    def quotes(self, bid: float, ask: float, multiplier: float) -> tuple[float,float]:
        b,a = dec(bid),dec(ask)
        midpoint = (a+b)/2
        half = (a-b)/2*dec(multiplier)
        return self.grid(midpoint-half,False),self.grid(midpoint+half,True)

    def market_price(self, price: float, slippage: float, buy: bool) -> float:
        return self.grid(dec(price)+dec(slippage)*(1 if buy else -1),buy)

    def levels(self, entry: float, side: int, stop: float, target: float) -> tuple[float,float]:
        return float(dec(entry)-side*dec(stop)),float(dec(entry)+side*dec(target))

    def valid_stop_target(self, quote: float, side: int, stop: float, target: float) -> bool:
        # Distances measured against the executable liquidation quote, not midpoint.
        minimum=dec(self.min_stop_distance)
        return side*(dec(quote)-dec(stop)) >= minimum and side*(dec(target)-dec(quote)) >= minimum

    def required_margin(self, entry: float, quantity: float) -> float:
        margin = float(dec(entry)*dec(quantity)*dec(self.initial_margin_fraction))
        if not math.isfinite(margin) or margin <= 0:
            raise ValueError('invalid required margin')
        return margin

    def crossed_rollovers(self, after: datetime, through: datetime):
        """Yield every configured daily boundary in (after, through], even on missing quote days."""
        clock=time.fromisoformat(self.rollover_utc)
        day=after.date()
        while day <= through.date():
            boundary=datetime.combine(day,clock,after.tzinfo)
            if after < boundary <= through:
                yield day.isoformat()
            day += timedelta(days=1)


def load_venue(path: Path) -> VenueSpec:
    """Strict explicit JSON schema. No guessed funding amounts or automatic price/size defaults."""
    def unique(pairs):
        result={}
        for k,v in pairs:
            if k in result: raise ValueError('duplicate JSON key')
            result[k]=v
        return result
    try:
        obj=json.loads(path.read_text(encoding='utf-8'),object_pairs_hook=unique)
        if not isinstance(obj,dict) or not isinstance(obj.get('financing'),list):
            raise ValueError('venue JSON requires financing array')
        obj['financing']=tuple(FinancingRate(**x) for x in obj['financing'])
        return VenueSpec(**obj)
    except (TypeError,KeyError) as exc:
        raise ValueError('invalid or unknown venue specification fields') from exc
