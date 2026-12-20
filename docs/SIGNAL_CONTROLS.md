# Comparison signals (engineering only)

These are original research controls, not inferred commercial-bot rules. They share the streaming bid/ask execution engine and differ only in the entry signal. The default CLI remains the range breakout; the other rules are currently accessible programmatically for synthetic engineering tests. No historical strategy run is authorized by this change.

| Rule | First eligible entry signal |
| --- | --- |
| `range_breakout` | Completed post-range bar closes strictly outside the opening midpoint range; trade in breakout direction. |
| `no_trade` | Never enter; zero exposure and trading costs. |
| `opening_trend` | At the first completed post-range bar only, compare its close with the first observed opening-range midpoint; trade with the sign of the difference, or do nothing when equal. |
| `random_breakout_direction` | Same first breakout trigger, but choose the direction independently of prices. |
| `random_time_direction` | Select one nominal eligible bar boundary per UTC date, independent of prices, and select direction independently of timing. |

Random rules require an explicit unsigned 64-bit seed. SHA-256 of `v1|seed|UTC-date|purpose` supplies reproducible daily draws, reduced modulo the number of eligible boundaries for timing and modulo two for direction. No seed is chosen for market evaluation here. All rules retain weekday, cutoff, complete prior session bar-presence, one-attempt and cash-backing constraints. No missing signal boundary is retried by the trend/time rules. No lookahead is needed. The random-direction rule matches baseline signal timing when both are eligible but actual fills and later eligibility may differ. The random-time control is **not** guaranteed to match realized trade frequency, holding duration, or exposure; these differences must be reported, not silently equated.

All rules use identical configured quantity, stop/target, cutoff, costs, and marking logic. The report now records rule and seed, signal attempts, closed and open position elapsed seconds, and their sum. Exposure includes elapsed quote gaps and is observed only through the last quote; it is not an estimate of liquidity or future position duration. Comparing strategies must retain these exposure distinctions and unresolved-position flags.

A local differential engineering check against the preceding main revision (`2651c0de3a8bc1a36c9a00095dd2101b41bd4497`) matched every original report field exactly across 250 deterministic synthetic scenarios (varying quote gaps, prices, costs and stop/target distances). Synthetic integration tests cover the unchanged default, zero-trade control, trend signal causality, seeded repeatability and price-independent draws, gaps, and cutoff. Before formal experiments, finalize candidate grid, seeds, exposure comparison policy, data/venue gates, and a guarded runner as specified in [evaluation plan](EVALUATION_PLAN.md). No performance rank or profit claim follows from these tests.
