# Native synthetic tick validation

Build 6416, January 5 through January 12, 2026, UTC, invented bid/ask fixture. The test interval is half open and ends January 13 at midnight. Input SHA-256 is `132ffbf4f83e7912876e52324fe7a26e4148f551a7603afad2f00097daae1dc6`. Use the cash-backed parameters in [the ledger specification](TESTER_EA.md). The native EA reads only SYNTH_RANGE_V01, only in Strategy Tester.

## Reproduce on Windows

1. Use a dedicated, already configured demo terminal with Algo Trading off. Record the installation directory and use File > Open Data Folder to identify the data directory. From the review branch run the commands below with the existing Python 3.13 environment. The compiler stages project sources in new research subdirectories and produces three EX5 files there. The printed local evidence directory holds the compiler logs and startup INIs.

   ```powershell
   $install = Read-Host 'MT5 installation directory'
   $data = Read-Host 'Dedicated demo terminal data directory'
   .\.venv\Scripts\python -m mql5.run_synthetic "$install" --data-dir "$data" --prepare-native
   $run = Read-Host 'Printed local evidence directory'
   ```

2. For a **fresh symbol**, exit the dedicated terminal normally and launch each of the following configurations from PowerShell in order. Each operation shuts down its own terminal on completion. Verify the script journal under MQL5/Logs reports `V01IMPORT,33,33` and `V01PREROLL,128,128`. The importer refuses to replace an existing symbol. On the already provisioned research terminal, skip both imports after checking the symbol and input identity against this record.

   ```powershell
   $exe = Join-Path $install 'terminal64.exe'
   foreach ($file in 'import.ini','prehistory.ini') {
       $ini = Join-Path $run $file
       $job = Start-Process $exe -ArgumentList ('/config:"' + $ini + '"') -PassThru -Wait
       if ($job.ExitCode -ne 0) { throw "$file failed" }
   }
   ```

3. With the dedicated terminal closed, run `synthetic.ini` the same way. For a portable installation add `/portable` to its launches. Use a local agent, M1, Every tick based on real ticks (Model=4), ReplayEmbedded=false, optimization disabled, January 5 to January 13. The normal installed terminal was used for verification. An account-free portable terminal refused to launch Model=4. The research software never logs in or requests credentials.
4. Save **only this run** from the Tester journal under the terminal data folder (Tester/logs) as an ignored UTF-8 or UTF-16 local text file. Include all messages from test start through automatic testing finished. Confirm the journal names the intended custom symbol, real-tick mode, inputs and start date. Multiple runs in one input fail the comparison. Run the following, then reopen the demo terminal normally.

   ```powershell
   .\.venv\Scripts\python -m mql5.compare_trace local/native-pass.txt --native
   ```

5. For the insufficient-capital control, repeat preparation and the tester launch with `--capital 50` and pass `--capital 50` to the comparison. The default remains 10,000. Capital belongs to the simulated ledger.

## Evidence and failed attempts

The importer writes bid-based M1 OHLC and one tick-volume unit per source observation. The 33 occupied minutes each contain one source quote. Direct readback verified all 33 bar times, all OHLC fields, spread of 20 points and tick volume. Empty minutes have no bars. A first native pass using only those bars delivered zero ticks: the tester advanced the start to January 13 for history initialization and still reported successful completion. Preserve this as a failed run. A separate January 2 pre-roll contains 128 invented constant-price M1 bars and corresponding ticks. No pre-roll quote appears in the expected or delivered January 5-12 sequence. An initial importer also wrote all records but returned a nonzero default script status; the importer now returns an explicit result.

| Build 6416 run | Native deliveries | Matching ledger records | Terminal result |
| --- | ---: | ---: | --- |
| Default native, after pre-roll | 33/33 | 38/38 (33 marks, four trades, end) | Successfully finished |
| Native, starting capital 50 | 33/33 | 34/34 (33 flat marks, end) | Successfully finished |
| Embedded mathematical mode, default capital, same demo terminal | No chart dispatch | 38/38 | Agent passed; outer terminal warned |

The native comparator checks the complete ordered sequence of ordinal, raw millisecond epoch and round-trip bid and ask. It detects changed, extra, repeated, missing or reordered observations. Ledger comparison independently checks every event in order at absolute tolerance 1e-8. MT5 can generate fallback ticks from M1 history, so use both the real-tick journal and the independent delivered stream comparison. Identical observable values cannot by themselves identify the internal origin of an individual tick. The fixture has whole-second timestamps and one quote per occupied minute; sub-second bursts, concurrent tick arrival and liquidity remain untested. [MT5 real and generated ticks](https://www.metatrader5.com/en/terminal/help/algotrading/tick_generation)

The outer terminal warning "some error after pass finished" reproduced in mathematical mode with OnTester returning 33 and the independent trace passing. On the same account and build, both native cases ended successfully. The earlier account-free embedded run had the same warning. This isolates the observed warning to the embedded/math configuration among these trials. The precise platform cause remains unresolved; treat the outer status and the agent/trace assertions separately.

## Before a historical development experiment

The proposed development interval is 2016-01-01 through 2021-01-01 exclusive. This engineering pass changes none of the release gates.

- Confirm local-use rights, immutable hashes and independent session/calendar coverage. Resolve the recorded March and December 2018 discontinuities, May 2019 partial gap, October duplicate-block handling and systematic 2023 coverage exception through the existing performance-blind review. The held-out files were untouched during this work.
- Independently reconcile a lawful bid/ask source, historical venue time conventions, contract units, size/tick grids, spreads, slippage, commissions, financing, margin, liquidity and latency. Resolve or isolate the demo clock discrepancy before using that feed for cross-source alignment. Compare representative execution cases; synthetic agreement covers software behavior only.
- Freeze the dataset and calendar hashes, revision, strategies, parameter grid, seeds, cost scenarios, exposure and risk limits, scoring and uncertainty rules, incomplete-session and boundary handling. Record failed runs and null outcomes. Restrict the development runner to the prespecified folds and exclude validation and final-test access.
- Obtain review and authorization for the frozen development-only experiment. No historical performance experiment was run here. [Full readiness gates and fold definitions](EVALUATION_PLAN.md)
