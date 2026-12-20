"""Original, causal benchmark signals for offline engineering and future locked tests."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta


RULE_NAMES = ('range_breakout', 'no_trade', 'opening_trend', 'random_breakout_direction', 'random_time_direction')
RANDOM_RULES = {'random_breakout_direction', 'random_time_direction'}


@dataclass(frozen=True)
class SignalRule:
    name: str = 'range_breakout'
    seed: int | None = None

    def __post_init__(self):
        if self.name not in RULE_NAMES:
            raise ValueError('unknown signal rule')
        if self.name in RANDOM_RULES:
            if type(self.seed) is not int or not 0 <= self.seed < 2**64:
                raise ValueError('random controls require an explicit uint64 seed')
        elif self.seed is not None:
            raise ValueError('non-random signal rule must not have a seed')


@dataclass(frozen=True)
class SignalContext:
    """Only observations available at the first quote in a new bar."""
    boundary: datetime
    range_end: datetime
    cutoff: datetime
    interval: timedelta
    range_first: float
    range_high: float
    range_low: float
    completed_close: float


def _draw(rule: SignalRule, context: SignalContext, purpose: str) -> int:
    # Separate stable daily draws for timing and direction. Not Python's process-randomized hash.
    payload = f'v1|{rule.seed}|{context.boundary.date().isoformat()}|{purpose}'.encode('ascii')
    return int.from_bytes(hashlib.sha256(payload).digest(), 'big')


def signal(rule: SignalRule, context: SignalContext) -> int:
    """Return +1 long, −1 short, or 0 no entry; does not execute or inspect later quotes."""
    if not context.range_end + context.interval <= context.boundary < context.cutoff:
        return 0
    breakout = 1 if context.completed_close > context.range_high else -1 if context.completed_close < context.range_low else 0
    if rule.name == 'no_trade':
        return 0
    if rule.name == 'range_breakout':
        return breakout
    if rule.name == 'opening_trend':
        if context.boundary != context.range_end + context.interval:
            return 0
        return (context.completed_close > context.range_first) - (context.completed_close < context.range_first)
    if rule.name == 'random_breakout_direction':
        return (1 if _draw(rule, context, 'direction') % 2 == 0 else -1) if breakout else 0
    # Select a reproducible pseudorandom nominal post-range boundary per UTC date.
    slots = (context.cutoff - context.range_end) // context.interval - 1
    if slots <= 0:
        return 0
    selected = context.range_end + (_draw(rule, context, 'timing') % slots + 1) * context.interval
    if context.boundary != selected:
        return 0
    return 1 if _draw(rule, context, 'direction') % 2 == 0 else -1
