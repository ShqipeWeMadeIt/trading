# Range-window Strategy Tester EA v0.1

This engineering pass exercises an independent MQL5 implementation of the cash-backed Python range breakout. Its sole input is the invented bid/ask stream in `mql5/synthetic.csv`. Formal evaluation remains blocked by the data, execution and preregistration gates in [the evaluation plan](EVALUATION_PLAN.md).

## First run on Windows

Use the [native validation procedure](NATIVE_TESTER.md) for setup, compilation, real-tick replay and evidence. For the earlier embedded control, omit `--prepare-native` during preparation and omit `--native` during comparison. On a normal installation, launch the generated synthetic.ini on the dedicated terminal. A stopped dedicated portable installation can run the embedded control automatically. [MT5 tester launch settings](https://www.metatrader5.com/en/terminal/help/start_advanced/start)

## Execution and trace

The range includes weekday UTC M15 buckets starting at 07:00 through 07:45. The first post-range completed midpoint close strictly outside that range triggers one attempt at the first observed quote of the next consecutive bucket before 15:00. A missing pre-entry bucket blocks that day. Starting cash is 10,000 invented currency units. Quantity is one unit (0.01 lots times 100); commission is 0.05 per side. Default spread multiplier is one, adverse market slippage is 0.10, stop distance is two and target distance is three. An entry must be cash-backed. Stops fill at the observed executable side with slippage, targets cap at the limit and cutoff takes precedence. A position may span a quote gap. The last quote cannot create a fictitious exit.

V01MARK records epoch seconds, cash balance, marked liquidation equity, maximum marked and closed-balance drawdowns in percent, and signed position. V01TRADE records signal boundary, actual entry and exit times, signed side, entry, exit, reason and net P&L. V01END records the quote count. The independent comparison replays every prefix through the existing Python simulator and checks every event in order, including timestamps, direction and reasons. Absolute numeric tolerance is 1e-8. The tester's standard account statistics do not represent this internal ledger.

## Verification and limitations

MetaEditor and local Strategy Tester build 6416 compiled and replayed the January 5-12, 2026 UTC synthetic fixture. SHA-256 is `132ffbf4f83e7912876e52324fe7a26e4148f551a7603afad2f00097daae1dc6`. All 33 marks, four closed trades and the completion record matched. Cases include a long gap-through-stop, short capped target, missing range bucket, entries seven seconds after a signal boundary, an exact cutoff and a delayed cutoff after a weekend. The agent reported mathematical test passed and OnTester returned 33. The outer terminal journal also reported "some error after pass finished"; its cause is unresolved. Retain the agent journal and the independent comparison as the evidence for this pass.

The EA rejects attachment outside Strategy Tester, optimization and forward mode. The [native run record](NATIVE_TESTER.md) covers subsequent fixture verification, startup history and the mathematical-mode warning.
