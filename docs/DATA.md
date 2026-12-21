# Historical data contract

## Required normalized input

CSV columns: `timestamp,open,high,low,close`. Timestamp is the bar open in ISO 8601 UTC, with explicit `+00:00` or `Z`, on a 15-minute grid. Prices must be finite and positive, OHLC consistent, rows strictly increasing without duplicates. Baseline assumes midpoint prices; do not silently relabel bid/last bars as mid. Obtain mid prices from synchronized bid/ask ticks or use a correctly revised execution model. The simulator skips incomplete *observed* sessions and counts them, but cannot detect entirely absent days; assess calendar coverage independently first. Store source, symbol, quote currency, units, price type, timeframe, date range, timezone conversion, download date, licensing and raw/normalized SHA-256 separately. Retain the immutable raw file locally.

## Acquisition and normalization

### HistData (verified sample)

Official download: https://www.histdata.com/download-free-forex-historical-data/

Format documentation: https://www.histdata.com/f-a-q/

Select XAUUSD, Generic ASCII tick data (bid and ask), and an individual month. HistData documents timestamps in fixed EST (UTC−05:00, without daylight saving). The monthly archive boundaries consequently differ from UTC month boundaries. Review applicable permissions before acquisition/use; public free access does not imply a redistribution license. Keep archives and derived market data private. No account or API key is needed.

One-month acquisition helper (or download via the official website):

```powershell
python -m trading_lab.acquire_histdata --year 2016 --month 1 --out data/raw/histdata-xauusd-2016-01.zip --confirm-local-research
python -m trading_lab.ingest data/raw/histdata-xauusd-2016-01.zip --format histdata-tick --source "HistData XAUUSD January 2016 Generic ASCII tick archive" --rights-note "Public free download; local research only; redistribution rights not established" --start 2016-01-01 --end 2016-02-01 --out data/normalized/xauusd-2016-01
```

Preserve the downloader JSON (source URL, download time and hash) locally. For existing UTC bid/ask exports use `--format utc-tick` with CSV columns `timestamp,bid,ask`, explicitly UTC. Multiple input files must be in chronological order; include adjacent source months if needed to cover UTC boundaries. Outputs are `ticks.csv.gz`, `mid_m15.csv`, and `manifest.json`. The latter records hashes, rows, deduplication, gaps, spread summary and missing weekday/default-session coverage. The ingest command rejects non-finite, crossed, non-positive and out-of-order quotes. It does not repair or invent missing data, infer trading calendars, or certify broker-specific executable prices. One quote per bar is not proof of complete coverage.

### Real-data pilot checkpoint

A January 2016 archive was retrieved through the official form and ingested for UTC 2016-01-01 through 2016-02-01 (exclusive). The acquisition helper was subsequently verified end to end using the official site for February 2016, December 2019, and January 2020.

- Raw ZIP: 9,441,860 bytes; SHA-256 `a77664b7e39206afbe70e1a6083f6de97f37b7ed3324ea408eafabb6735055a1`.
- Raw rows: 1,952,567; 16,380 outside the UTC interval; 1,936,187 retained ticks; 1,831 midpoint bars.
- 20 of 21 weekdays meet the default-session bar-presence check; January 1 is absent. This is not a verified broker holiday calendar or completeness claim.
- 198 inter-tick gaps exceed 60 seconds, including closures. Review gaps against an independent source and trading calendar before performance analysis.
- The sample was subsequently used for an engineering smoke test of the tick simulator, not for strategy selection or performance evaluation. No source prices or vendor market-data files are published.

### Multi-year coverage audit

The intended initial dataset is UTC 2016-01-01 to 2026-01-01 (end exclusive). On 2026-12-20, the official public yearly catalog pages (for example https://www.histdata.com/download-free-forex-historical-data/?/ascii/tick-data-quotes/xauusd/2016) each listed all twelve month links for 2016–2025. All 120 links are catalog evidence, **not** verified downloadable archives or verified tick coverage. HistData describes private strategy testing as a purpose of the free data: https://www.histdata.com/about-us/ . Redistribution permission is not established.

For each month, store normalized output at `data/normalized/xauusd-YYYY-MM`. Normalize with the target source month and, where needed, the previous month's source archive so UTC boundaries are included. Keep data and download/ingestion metadata local. Acquire incrementally via the official per-month flow; do not generate concurrent bulk requests or pay for convenience without approval.

```powershell
python -m trading_lab.coverage --start 2016-01-01 --end 2026-01-01 > reports/coverage-2016-2025.json
```

This checks local file hashes against manifests, exact UTC monthly intervals, bar count and timestamp validity, absent weekdays and bar presence for the 07:00–15:00 UTC default session. It enumerates missing and invalid months, lists missing default-session bar start times for each incomplete date in verified present months, and summarizes verified files per year. See [preliminary holiday evidence](CALENDAR_REVIEW.md) for independent broker notices; these are context only, not a verified source calendar. Tick counts come from the ingestion manifests; tick files are hash-checked rather than reparsed. It is not a market calendar, authenticity certificate, or performance gate.

An optional `--calendar local/reviewed-calendar.csv` must specify every weekday in the requested interval using columns `date,status,source`, with status `full`, `closed` or `partial`. Document independently verified source evidence for each day, investigate all full-session gaps and any unexpected trading on closed dates, and explicitly reconcile partial days. Do not invent a holiday list to make the data pass. Even a complete audit is only ready for independent review, not approved for performance analysis. See [evaluation plan](EVALUATION_PLAN.md).

Pilot audit checkpoint (2026-12-20): three UTC monthly datasets have verified normalized-file hashes and valid midpoint bars. The coverage auditor identified 117 missing months, zero invalid present months, and refused performance approval.

| UTC month | Tick count | M15 bars | Default session bars present (weekdays) |
| --- | ---: | ---: | ---: |
| 2016-01 | 1,936,187 | 1,831 | 20/21 |
| 2016-02 | 2,351,136 | 1,918 | 21/21 |
| 2020-01 | 4,020,833 | 2,008 | 22/23 |
| Total | 8,308,156 | 5,757 | 63/65 |

January 1, 2016 and the incomplete January 2020 session need calendar/source reconciliation, not automatic holiday labeling. Source data, hashes of derived outputs per month, and local audit outputs remain in the ignored local folders. Two development years are sampled, not fully covered. No validation/final holdout archive was downloaded for performance analysis.

### Restartable monthly preparation

Use the new planner to inspect the intended development interval without downloading or changing anything:

```powershell
python -m trading_lab.prepare_months --start 2016-01-01 --end 2021-01-01
```

With local research permission confirmed, acquire **at most one** missing source archive per invocation (no paid services, automatic retries, or concurrent provider requests):

```powershell
python -m trading_lab.prepare_months --start 2016-01-01 --end 2021-01-01 --download-next --confirm-local-research
```

Prepare up to three locally available UTC months per invocation, without making network requests:

```powershell
python -m trading_lab.prepare_months --start 2016-01-01 --end 2021-01-01 --normalize-ready 3 --confirm-local-research
```

For new preparation outputs the default gzip compression level is 3; direct ingestion retains the legacy default 9. Each new manifest records the compression level and a SHA-256 hash of decoded normalized tick CSV bytes (independent of gzip encoding), and the CLI accepts `--gzip-level 9` when reproducing older compressed files (legacy manifests without this field used level 9). The gzip byte hash is specific to the compression settings; the decompressed tick CSV and midpoint bars are unchanged. Existing verified outputs are never recompressed. The faster encoding begins with April 2017; the decoded-hash manifest field begins with July 2017. For older manifests, the comparison diagnostic calculates the decoded hash directly when a reference dataset actually exists. A single local benchmark on the real January 2016 CSV measured level 3 at 0.997 s / 11,629,873 bytes and level 9 at 9.247 s / 9,293,338 bytes for in-memory gzip compression only. These are not end-to-end ingestion timings. The faster setting uses approximately 25% more compressed storage on that sample; local disk capacity permits this trade-off.

Both preceding and target source-month archives must have acquisition JSON sidecars with source URL, filename, UTC acquisition time, byte count, SHA-256 and rights note. The planner distinguishes missing source files from incomplete provenance and verified normalized outputs. It verifies source hashes and expected ZIP members before ingestion; the ingestion engine independently checks the recorded hash before reading and rehashes afterward. Existing normalized months are independently audited and skipped, never silently overwritten. A UTC-month output is published atomically only after successful ingestion. Each individual completed month is preserved if a later month fails. The preparation lock prevents concurrent mutating preparation commands in the same raw root; after interruption, review the lock and any partial files before removing a stale lock. Do not edit archive sidecars to bypass failed integrity checks. An interrupted download between ZIP publication and record publication requires a manual provenance review. There is no continuous/background download scheduler.

The original January 2016 pilot predates the downloader sidecar workflow and lacks prior-month input provenance. The auditor now explicitly flags this and blocks independent-review readiness until reconciled; it will not be overwritten by this command. For HistData, the boundary check verifies that the preceding and target source archive names appear in the manifest; it is not raw content validation. A separate re-ingestion including December 2015 was performed on 2026-12-20 using the original January raw archive hash and a newly recorded December acquisition hash. The normalized tick and M15 hashes were exactly reproduced. The original January raw source URL/hash are documented in the pilot checkpoint, but its original download timestamp/sidecar was not captured; do not invent one. The original pilot folder was preserved under ignored data/reconciled/original-xauusd-2016-01; its byte-identical reconciled replacement was promoted only after the preparation batch finished and file integrity was independently rechecked. Calendar review remains outstanding. Existing month integrity is not proof of venue/calendar coverage. Keep the final test period separate from any strategy-performance program. The new timestamp parser avoids repeated strptime parsing, with equivalence checked on 10,000 real January rows and unit tests fixing timestamp semantics.

### Bounded multi-year preparation

For longer intervals, use the same verified single-month normalization in a bounded pipeline:

```powershell
python -m trading_lab.bulk_prepare --start 2020-02-01 --end 2026-01-01 --workers 4 --confirm-local-research
```

This acquires at most one official archive at a time, verifies the acquisition sidecar and ZIP structure, waits three seconds after each download, and runs at most four local normalization workers on distinct UTC output folders. The parent owns the preparation lock for the entire operation. Each worker verifies both required source archives, retains the original strict ingestion semantics, publishes only authenticated complete month files atomically, and independently audits them after publication. Already verified months are skipped. The pipeline does not retry or reroute rate limits, unexpected source responses, timestamp errors or other failures; on first observed failure it stops scheduling new work and cancels work not yet running. Already-running workers may finish their own atomic month. Logs are JSON events, not performance reports. Use `--repair-spec` only for documented, hash-bound exact repeats; no automatic sorting or repair. A supplied specification is reread before local task submission and may be extended atomically with independently reviewed entries; existing entries may not be changed or removed during the run. Each queued task receives a snapshot. A task already running without a needed specification still fails and can be resumed. The bulk command checks free capacity before network acquisitions and local task submissions (2 GiB floor) but that is not a storage reservation; review free space for large inputs. A forcibly terminated process can leave a stale lock and unpublished temporary output; inspect both before restarting, never delete verified months or original raw archives. Availability of completed historical periods does not authorize evaluating strategy results on validation or final-test data.

### Fixed-partition file identities

```powershell
python -m trading_lab.partition_inventory > reports/partition-inventory.json
```

This read-only inventory uses the predeclared 60-month development, 36-month validation and 24-month final-test intervals. A complete partition receives a deterministic SHA-256 identity binding the exact ordered normalized tick, bar and manifest hashes, UTC boundary provenance indicators and partition dates/name. Any missing/invalid month or missing adjacent-month manifest provenance prevents a full-partition identity. The report lists each partition's counts and uncovered default-session starts separately, not strategy results. File identities are useful later for recording the exact datasets in a preregistration; they do not prove source completeness, calendar authority, execution fidelity, or approval of strategy evaluation. Do not copy the full local inventory into the public repository or use a file identity as approval to open held-out returns.

### 2016 completion checkpoint (2026-12-20)

The full calendar year 2016 has been downloaded and normalized to twelve UTC monthly datasets; January 2020 remains the additional development-period pilot. The live preparation command acquired June through December 2016 via bounded single-month invocations and locally normalized the remaining months in batches. March–May were acquired individually and processed by the same preparation command. December 2015 was retrieved and incorporated to reconcile the January UTC boundary without changing normalized data.

| UTC period | File-integrity verified months | Retained ticks | M15 bars | Default session bar-presence (weekdays) |
| --- | ---: | ---: | ---: | ---: |
| 2016 | 12/12 | 27,234,216 | 23,641 | 258/261 |
| 2020-01 | 1/1 | 4,020,833 | 2,008 | 22/23 |
| Total | 13/120 target months | 31,255,049 | 25,649 | 280/284 |

All 13 present month files passed the audit; 107 months remain missing, none of the present files were invalid, and no existing month was missing preceding-month manifest provenance. The four incomplete weekday sessions need independent calendar/gap review. The development planner identifies January 2017 as the next missing raw source month. **No performance testing is approved.** The data files, original preserved pilot, and quote-derived reports are local only; they are not stored or backed up in the public GitHub repository.

### 2017 completion checkpoint (2026-12-20)

All twelve 2017 source archives were obtained sequentially using the restartable official-source helper and normalized in four batches. The audit rechecked the full ten-year target and all present file hashes. The six July–December 2017 manifests additionally include decoded normalized CSV hashes, which were independently recomputed locally and matched.

| UTC period | File-integrity verified months | Retained ticks | M15 bars | Default session bar-presence (weekdays) |
| --- | ---: | ---: | ---: | ---: |
| 2016 | 12/12 | 27,234,216 | 23,641 | 258/261 |
| 2017 | 12/12 | 33,495,102 | 23,590 | 257/260 |
| 2020-01 | 1/1 | 4,020,833 | 2,008 | 22/23 |
| Total | 25/120 target months | 64,750,151 | 49,239 | 537/544 |

95 target months remain missing; zero present datasets were invalid and none lacked adjacent-month manifest provenance. Development coverage is 25/60 months. Next source archive is January 2018. The seven incomplete default sessions each lacked all 33 expected 15-minute bar starts; other-venue holiday notices corroborate possible explanations in [calendar review](CALENDAR_REVIEW.md), but source/venue confirmation and the full independent calendar remain outstanding. No validation/final holdout archive has been downloaded. No strategy performance evaluation is approved or performed in this phase.

### 2018 completion checkpoint (2026-12-20)

All twelve 2018 archives were obtained sequentially using bounded single-month invocations and normalized in four batches. The full ten-year audit verified all present compressed tick and M15 hashes; all twelve new decoded tick CSV hashes were separately recomputed and matched their manifests.

| UTC period | File-integrity verified months | Retained ticks | M15 bars | Default session bar-presence (weekdays) |
| --- | ---: | ---: | ---: | ---: |
| 2016 | 12/12 | 27,234,216 | 23,641 | 258/261 |
| 2017 | 12/12 | 33,495,102 | 23,590 | 257/260 |
| 2018 | 12/12 | 20,369,148 | 23,746 | 258/261 |
| 2020-01 | 1/1 | 4,020,833 | 2,008 | 22/23 |
| Total | 37/120 target months | 85,119,299 | 72,985 | 795/805 |

83 target months remain missing; zero present datasets were invalid and none lacked adjacent-month manifest provenance. Development coverage is 37/60 months; January 2019 is the next missing source archive. Ten default weekday sessions lacked all 33 expected bar starts. Contemporary other-venue notices corroborate possible holiday explanations (see [calendar review](CALENDAR_REVIEW.md)), not verified classifications of this source. No validation/final holdout archive has been downloaded.

**New quality concern, not a performance observation:** March 2018 has 2,834,459 retained ticks across 1,940 M15 bars (1,461.1 ticks/bar), whereas April has 1,074,294 across 1,946 bars (552.1 ticks/bar), a 62.2% reduction in observed tick density. Counts of quote gaps over 60 seconds (including closures) rose from 33 to 121. Both files passed integrity checks; April still has all default-session bar starts. May and June likewise have lower tick counts than the first quarter. Cause unknown; do not assume normal market behavior, provider feed changes or an ingestion error without evidence. Compare this discontinuity and spread/gap characteristics against independently acquired bid/ask data before strategy evaluation. Do not remove the months or change evaluation splits to improve performance. Calendar, independent data and venue execution review remain blockers. No strategy performance evaluation was performed in this phase.

### 2019 completion checkpoint (2026-12-20)

Eleven missing 2019 source archives were downloaded with bounded single-month invocations; December was already available from the January 2020 pilot. January–September were normalized in three batches. October initially failed the strict timestamp-order check; December was normalized separately, followed by the reviewed hash-bound exact duplicate-block remediation for October and November below. The full audit rechecked every present compressed tick and M15 hash, and all twelve new decoded CSV hashes separately matched.

| UTC period | File-integrity verified months | Retained ticks | M15 bars | Default session bar-presence (weekdays) |
| --- | ---: | ---: | ---: | ---: |
| 2016 | 12/12 | 27,234,216 | 23,641 | 258/261 |
| 2017 | 12/12 | 33,495,102 | 23,590 | 257/260 |
| 2018 | 12/12 | 20,369,148 | 23,746 | 258/261 |
| 2019 | 12/12 | 36,782,081 | 23,578 | 257/261 |
| 2020-01 | 1/1 | 4,020,833 | 2,008 | 22/23 |
| Total | 49/120 target months | 121,901,380 | 96,563 | 1,052/1,066 |

71 target months remain missing, no present files are invalid and no present month lacks adjacent-month manifest provenance. Development coverage is 49/60 months; next missing raw source is February 2020. Fourteen default weekday sessions remain unresolved: thirteen lack all 33 expected starts, and May 27, 2019 lacks sixteen morning starts. See [calendar review](CALENDAR_REVIEW.md). The two repaired manifests record exactly 2,736 removed raw rows from the same hash-bound October source (not two separate source removals). October retains 4,608,451 UTC ticks and November retains 2,970,095 UTC ticks. Original raw files, normalized quote files and diagnostic reports remain local and ignored. No validation/final holdout archive has been downloaded. No strategy performance testing performed; independent source/calendar/venue economics and reviewed remediation remain gating concerns.

### 2020 completion checkpoint (2026-12-21)

The full development period (2016–2020) now has all 60 monthly file-integrity verified datasets. The bulk preparation pipeline introduced above completed February–December 2020; a strict timestamp-order error in October stopped the first bulk run and was independently inspected before resuming with an explicit repair. The original October 2020 ZIP (4,232,835 physical CSV rows) has one backwards timestamp at original CSV row 3,265,870. An adjacent 4,073-row block beginning at row 3,261,797 exactly repeats all original fields in order, over raw timestamps October 25 19:00–19:59 fixed UTC−05:00. The source acquisition hash remained unchanged. [Reviewed specification](../research/reviewed-2020-10-repeat.json) is hash-bound; both October and November manifests record that same source repair, not two distinct removals. No arbitrary sorting or timestamp changes.

The read-only `python -m trading_lab.inspect_repeat --month 2020-10-01` diagnostic checks a verified archive for at most one exact contiguous repeat of up to 100,000 rows. It returns a *candidate* repair specification, not approval; it refuses ambiguity, truncation, nonidentical rows, or multiple reversals. The ingest path still independently verifies the exact copy, timestamps, prices and hashes. The 2020 inspection reproduced the reviewed specification.

| UTC period | File-integrity verified months | Retained ticks | M15 bars | Default session bar-presence (weekdays) |
| --- | ---: | ---: | ---: | ---: |
| 2016–2019 | 48/48 | 117,880,547 | 94,555 | 1,030/1,043 |
| 2020 | 12/12 | 55,632,483 | 23,626 | 257/262 |
| Development total | 60/60 | 173,513,030 | 118,181 | 1,287/1,305 |

All 60 development months passed compressed-file integrity and adjacent-month manifest provenance checks. Eighteen default weekday sessions remain unresolved. August 12, 2020 lacks four bar starts (13:00–14:00 UTC), and November 30 lacks all 33 expected starts despite rows elsewhere that source date. Direct original CSV counts confirmed zero quotes in the respective missing intervals, with acquisition hashes matching. The [calendar review](CALENDAR_REVIEW.md) keeps those gaps distinct from corroborated holiday candidates. The development data remain unapproved for performance testing, pending independent source/calendar/venue reconciliation and preregistration.

### Multi-year acquisition checkpoint (2026-12-21)

The bulk pipeline acquired and normalized a continuous interval from February 2020 through August 2022, for 31 new UTC monthly datasets. In addition to completing the entire development period, it acquired the first 20 of 36 validation months. No final-test archive or held-out trading result was opened. The full audit verified compressed tick/bar hashes for all 80 present months; each of the 31 new decoded CSV hashes was independently recomputed and matched. No present month was invalid or lacked adjacent source-month manifest provenance. All raw quotes, normalized files, and reports are local only.

| UTC period | File-integrity verified months | Retained ticks | M15 bars | Default session bar-presence (weekdays) |
| --- | ---: | ---: | ---: | ---: |
| 2016–2020 development | 60/60 | 173,513,030 | 118,181 | 1,287/1,305 |
| 2021 | 12/12 | 53,021,479 | 23,562 | 257/261 |
| 2022 Jan–Aug | 8/12 | 37,282,693 | 15,768 | 172/173 |
| Total | 80/120 | 263,817,202 | 157,511 | 1,716/1,739 |

40 target months remain missing (September 2022–December 2025). The September 2022 official-download response was not a valid ZIP; the cause is unknown, and the downloader discarded the unpublished temporary response. It stopped without retrying, rerouting or publishing a false archive. Already-running workers completed valid months; a separate invocation normalized the remaining acquired April–August 2022 archives without any new source download. The final CLI completion-event serialization initially failed after publication; it was corrected and the local-only resume verified 5/5 months and emitted the completion event, with a CLI regression test. The next missing archive is September 2022. Resume only once the official response is available; preserve failure logs. The new `--normalize-only` option refuses any requested interval lacking required source archives before contacting the provider.

The second bulk run stopped on the October 2021 reversal. Independent read-only inspection found one precisely identical adjacent block of 4,758 original CSV rows, with first physical row 4,142,335 and repeat beginning row 4,147,093, raw October 31 19:00–19:59 fixed UTC−05:00. The source acquisition hash remained unchanged. [Cumulative reviewed specification](../research/reviewed-2020-2025-repeats.json) contains the two explicitly verified 2020 and 2021 repeat entries; no automatic timezone adjustment or sorting. Both affected 2021 manifests record the same repeated source block, with the original physical counts and hash preserved. This choice needs independent review before performance evaluation.

Five additional observed default weekday sessions in the validation interval lack all 33 expected starts: January 1, April 2, May 31 and December 24, 2021, and April 15, 2022. These dates have not yet been individually reconciled against an authoritative source/venue calendar; do not assume holiday status. Across present months there are 23 unresolved default sessions (18 development, five validation). Source, calendar, quote-feed regimes and execution reconciliation remain outstanding. No strategy performance testing, fitting, ranking or tuning has been performed on validation or final dates.

### Continued multi-year acquisition checkpoint (2026-12-21)

**Acquisition complete:** all 120 target UTC monthly datasets have verified compressed tick and M15 hashes, with zero missing/invalid months and zero unverified adjacent-source manifest references. All 40 newly acquired decoded normalized CSV hashes were independently recalculated and matched. The preparation plan reports no remaining archive to acquire. The January 2016 legacy sidecar limitation described above remains; file-manifest provenance checks are not independent source certification. The three fixed partitions now each have a reproducible local file identity (60/60, 36/36 and 24/24 months). All actual source data, derived monthly files and detailed reports remain private/local.

| UTC year | Verified months | Retained ticks | M15 bars | Default session bar-presence (weekdays) |
| --- | ---: | ---: | ---: | ---: |
| 2016 | 12/12 | 27,234,216 | 23,641 | 258/261 |
| 2017 | 12/12 | 33,495,102 | 23,590 | 257/260 |
| 2018 | 12/12 | 20,369,148 | 23,746 | 258/261 |
| 2019 | 12/12 | 36,782,081 | 23,578 | 257/261 |
| 2020 | 12/12 | 55,632,483 | 23,626 | 257/262 |
| 2021 | 12/12 | 53,021,479 | 23,562 | 257/261 |
| 2022 | 12/12 | 53,846,655 | 23,643 | 258/260 |
| 2023 | 12/12 | 30,624,983 | 20,600 | 141/260 |
| 2024 | 12/12 | 56,193,804 | 23,713 | 259/262 |
| 2025 | 12/12 | 71,297,799 | 23,606 | 258/261 |
| Total | 120/120 | 438,497,750 | 233,305 | 2,460/2,609 |

The full interval has 149 incomplete default weekday sessions: 18 in development, 125 in validation and 6 in final test. Most are concentrated in 2023; bar-presence is not a verified trading calendar or full quote-completeness metric. The final-test file-quality audit identifies January 1, March 29 and December 25, 2024, and January 1, April 18 and December 25, 2025 as incomplete. None is automatically classified as a holiday. No final-test trading results were inspected.

The official September 2022 download subsequently succeeded. Reviewed, unique identical adjacent raw CSV blocks in the October 2022, 2023, 2024 and 2025 archives were identified by the read-only inspector. The previously acquired bytes and acquisition hashes were verified before and after each inspection. The opt-in [cumulative specification](../research/reviewed-2020-2025-repeats.json) preserves exact block positions and hashes; no time shifts or sorting are authorized. Strict workers that had already started without a required entry stopped on reversal, and the preparation resumed with the reviewed entry. Each affected October and November manifest independently records the repair and original physical row counts. The raw archives remain unchanged. The inspector's repeated-block finding is not calendar authority or market-quality certification.

| Source archive | First physical row | Repeated rows | Second block first row |
| --- | ---: | ---: | ---: |
| October 2022 | 4,379,277 | 3,671 | 4,382,948 |
| October 2023 | 2,578,387 | 4,136 | 2,582,523 |
| October 2024 | 4,487,041 | 7,079 | 4,494,120 |
| October 2025 | 7,302,416 | 14,005 | 7,316,421 |

**Major validation-data quality blocker:** 2023 contains only 141 of 260 default weekday sessions with all 33 expected starts; the recurring missing intraday hours in February–July are present in the original archives. See [calendar and source-gap review](CALENDAR_REVIEW.md). Do not fill the missing quotes, redefine the session or discard the affected dates to improve results. Independently reconcile the quote source and calendar before formal evaluation, and record any prospective data replacement in the preregistration. The file-inventory hash is not an approval to use the partition for strategy selection. No strategy performance for validation or final-test dates has been opened.

### Reviewed October 2019 exact repeated block (2026-12-20)

Strict normalization initially stopped with a backwards timestamp in the original October archive; no partial month was published. Direct sequential inspection, with the original acquisition hash verified before and after the read, found one reversal at physical CSV row 3,947,934. Two adjacent blocks each contain 2,736 rows over the same raw timestamp interval on October 27, 19:00–19:59 fixed UTC−05:00. They have identical timestamp and complete-row sets; a separate raw-file read verified exact equality of all 2,736 rows in order. The repair implementation additionally verifies **all original CSV fields in order** at ingestion. This is a duplicate-block anomaly, not a basis for arbitrary timezone reinterpretation, sorting or interpolation. Do not repair any unrelated reversal or changed archive using this specification.

The immutable reviewed specification is [research/reviewed-2019-10-repeat.json](../research/reviewed-2019-10-repeat.json). It is explicitly supplied to the normalizer, not applied by default:

```powershell
python -m trading_lab.prepare_months --start 2019-10-01 --end 2019-12-01 --normalize-ready 2 --confirm-local-research --repair-spec research/reviewed-2019-10-repeat.json
```

October is required both for its own UTC dataset and the adjacent November boundary. The original source ZIP remains unchanged. The opt-in repair verifies the source SHA-256, buffers only the specified first block (bounded at 100,000 rows), compares every field of the adjacent second block, and skips that copy only if all rows match in order. Any mismatch, truncation, changed hash or other chronological reversal still fails atomically. No price/timestamp is modified; no generic sorting occurs. The input manifest retains the physical source row count and records the reviewed repair, its original hash, both block positions and removed row count. The removed count is a source-input count, separate from the retained-interval tick count; November consumes the October archive even though the duplicate block is outside its target interval. This is a transparent engineering choice subject to independent review before evaluation, not validation of the provider's original quote accuracy.

### Quote-density and session-gap diagnostic

Read-only, performance-blind diagnostic of normalized quotes. Run on a selected range (streaming every tick can take time):

```powershell
python -m trading_lab.quote_quality --start 2018-03-01 --end 2018-05-01 > reports/quote-quality-2018-mar-apr.json
```

The diagnostic first audits the monthly files, then checks the decoded hash (when present in the manifest), validates explicit UTC timestamps and executable bid/ask ordering, and independently recounts ticks, unique M15 bar timestamps and quote gaps over 60 seconds. It cross-checks the audited bar timestamp set and manifest counts, then rechecks the input hashes. It reports mean and dominant observed spread (the latter rounded to six decimal places), per-weekday quote counts, mean and modal spread/share during the interior session, number of observed M15 buckets, gaps strictly within the session, and leading/trailing time without a quote. Its interior interval is **07:00 inclusive to 15:00 exclusive UTC**, comprising 32 nominal M15 starts; this is intentionally distinct from the 33-bar cutoff-inclusive coverage audit. No intra-session gap is counted across day/session edges. Empty weekdays have zero quote counts and undefined edge times; they are not classified as holidays.

Adjacent-month changes in overall ticks per observed bar or median session quotes on days with all 32 interior bar starts are flagged when the absolute relative change is at least 40% (adjustable diagnostic threshold, not an acceptance criterion). Neighboring weekday sessions with all 32 starts are also compared; missing/incomplete sessions or months break the chain. Weekends are skipped; a Friday–Monday comparison is permitted. These are review indicators, not assumptions that every session has equivalent quote activity. Do not select or exclude strategy data based on the flags. The diagnostic never approves performance testing.

**March 2018 follow-up:** the independently recounted normalized data matched the audited files. The daily series locates the abrupt change between Friday March 23 (74,844 quotes in the interior session) and Monday March 26 (20,139; 73.1% fewer). Counts stayed lower March 27–29. A separate direct count from the original March archive (raw timestamp strings 02:00–10:00 fixed UTC−05:00, equivalent to 07:00–15:00 UTC) matched all five selected normalized daily counts exactly. The raw archive SHA-256 matched its acquisition sidecar and was unchanged before/after the count. The drop is present in the acquired raw file, not just the normalized output for those dates; this does not establish why the provider's recorded quote frequency changed.

| Metric | March 2018 | April 2018 |
| --- | ---: | ---: |
| Median interior-session quotes on days with all 32 starts | 63,497 | 21,606 |
| Internal session gaps over 60 seconds | 0 | 3 |
| Fraction of ticks with modal spread 0.35 (rounded to 6 decimals) | 99.76% | 99.03% |

The observed modal spread concentration is another execution-model risk to independently examine; a valid file does not establish actual fill economics or market depth. A follow-up December 2018 scan and direct count of the corresponding raw archive (acquisition hash matched) located a second regime change: on December 14 the 0.35 spread accounted for 98.35% of 23,575 interior-session quotes; on December 17 only about 0.01% of 30,740 quotes had that spread (raw counts, rounded to six decimals). The normalized scan matched the two daily quote counts; December 17's modal spread was 0.287 with a share of 11.83%, and the mean spread dropped from 0.35071 to 0.28517. The raw archive itself contains the spread-distribution change. Do not equate any of these prices with broker fill costs.

May–June 2019 follow-up scans matched the audited counts and identified a 50.6% increase in ticks per observed bar and 53.7% rise in median counts on all-32-bar weekdays. Neither implies a source defect by itself. May 27 recorded 11,742 interior quotes, all after 11:00 UTC, with 16 of 32 interior bars present; direct raw counts matched, and other-venue holiday notices do not explain this morning gap (see [calendar review](CALENDAR_REVIEW.md)). The 2019 May and June modal spread was 0.287 with shares of 10.47% and 9.73% of all monthly quotes, unlike the nearly fixed earlier spread. No independent reference quote source has been acquired. This review is not an explanation of the underlying feed change or proof of its market representativeness.

### Independent source comparison (diagnostic)

When an independently obtained, authorized XAUUSD bid/ask tick archive is available, normalize its UTC CSV separately with `trading_lab.ingest --format utc-tick`, an accurate provider/source identifier and documented local usage rights. Output to `data/reference/xauusd-YYYY-MM` using exactly the same inclusive start/exclusive end and UTC price convention as the primary dataset.

```powershell
python -m trading_lab.compare_sources --primary data/normalized --reference data/reference --start 2016-01-01 --end 2018-01-01 --flag-bps 5 > reports/source-comparison.json
```

The diagnostic checks both monthly manifests and file hashes using the coverage auditor before aligning midpoint M15 bars by UTC timestamp. It reports overlap and source-only bar counts, absolute open/high/low/close discrepancies (median, nearest-rank p95, maximum, basis points relative to primary price), median signed close difference, and the largest flagged discrepancies. The 5 bps default is an illustrative review threshold, not a validation acceptance criterion. Missing, invalid, same-source, duplicate raw/compressed or decoded tick hashes and nonoverlapping periods are explicitly distinguished. Distinct names and hashes do not independently establish vendor independence. The diagnostic only compares midpoint bars, not executable bid/ask fills, realized spreads, latency, market depth or broker costs. Source/calendar and execution review remain manual gates; this tool never approves performance testing. No reference data has yet been obtained; tests use synthetic fixtures only.

### Additional sources to evaluate

- Dukascopy publishes a historical export widget for bid/ask quotes and volume: https://www.dukascopy.com/api/data/get/historical-data-export . Its public historical export page is https://www.dukascopy.com/swiss/english/marketwatch/historical/ . Treat as a candidate independent source; a single direct XAUUSD hourly sample request returned HTTP 429 on 2026-12-20, so it was stopped without retrying. No independent XAUUSD export has been acquired or reconciled yet. Verify applicable use permissions first.
- Exness documents a public historical tick archive and bid/ask CSV format at https://www.exness.com/tick-history/ and https://get.exness.help/hc/en-us/articles/360021547851-Tick-history . A public export-page visit on 2026-12-20 redirected to its corporate homepage and did not expose the selector; no account was requested or created and no data was acquired. Verify rights and date availability before using any lawful export.
- FXCM documents free historical tick files at https://github.com/fxcm/MarketData/blob/master/TickData/README.md ; its listed instruments do not include XAUUSD, so this is not a verified source of the required gold ticks.
- MetaTrader 5: Market Watch → Symbols → Bars or Ticks → select XAUUSD and period → Request → Export. Use a demo environment for acquisition if needed, not live funds. Check broker-specific symbol suffixes and history availability. Official manual: https://www.metatrader5.com/en/terminal/help/trading/market_watch
- MetaTrader Python integration: `copy_rates_range` returns OHLC, volume and spread; verify UTC and chart history limits. Reference: https://www.mql5.com/en/docs/python_metatrader5/mt5copyratesrange_py
- MetaTrader chart data may be bid or last prices, not mid: https://www.metatrader5.com/en/terminal/help/charts_analysis/charts

Prefer several years of lawful, timestamped gold bid/ask tick data, and verify terms before use/redistribution. A second independent source helps detect broker-specific artifacts. The primary data acquisition and file-integrity audit now cover the full intended ten-year interval; independent calendar/source completeness and execution reconciliation remain pending. Redistribution permission and multi-year completeness are not established. Do not publish broker exports or account information in this public repository.

### 2023 cross-format and different-provider presence review (2026-12-21)

Acquired the public [HistData 2023 Generic ASCII M1 bid OHLC archive](https://www.histdata.com/download-free-forex-historical-data/?/ascii/1-minute-bar-quotes/xauusd/2023) through its official download form, preserving the ZIP and download metadata privately. [Format documentation](https://www.histdata.com/f-a-q/data-files-detailed-specification/) identifies the M1 prices as bid, not midpoint; the fixed UTC−05:00 conversion remains the same. The archive has 308,812 physical M1 rows, including 60 identical repeated rows and one backward timestamp. The read-only presence diagnostic counts identical duplicates, rejects conflicting duplicates, verifies SHA-256 before/after, and does not normalize or repair the file. The intended comparison interval is default weekday 07:00–15:00 UTC inclusive at M15 starts, so the fixed-offset archive year boundary does not truncate these starts.

```powershell
python -m trading_lab.compare_m1_presence --year 2023 --archive data/reference_raw/histdata-xauusd-m1-2023.zip --sha256 89a4f3f7ec2a52b29fbce8d4ca2ab650971817ae371b332f5fe471a488bcffc2 > reports/m1-presence-2023.json
```

All 1,139 missing default-session M15 starts in the 2023 tick-derived bars are also missing from the M1-derived presence set. No slot is exclusive to either format. This is same-provider corroboration, not independent validation; it cannot remedy the absent bid/ask quotes. The original source files and prior partition identities remain unchanged.

The [Forexite public archive catalog](https://www.forexite.com/free_forex_quotes/forex_history_arhiv.html) lists dated MetaStock ZIP files and GMT+1 timestamps. Five publicly linked daily archives were obtained (one request at a time, no login/payment), corresponding to the already documented raw-gap sample dates. Each contains 1,440 XAUUSD minute records. Archive bytes, source URLs and acquisition hashes are retained privately. The diagnostic validates the CSV header, chronological XAUUSD records, finite positive consistent OHLC, expected date bounds and archive hash before/after. It converts the catalog's GMT+1 to UTC and tests for a strictly nonflat high/low in the 14 interior minutes of each missing 15-minute bucket, avoiding exact boundary timestamps. Presence of flat records is not treated as proof of price activity. Reports include counts rather than prices, with no simulation or quote imputation.

```powershell
python -m trading_lab.forexite_presence --day 2023-03-01 --archive data/reference_raw/forexite-2023-03-01.zip --sha256 aea8afadebc227451b8138c70eef389bf74b17b7a6177bcc341248895e9bf7e5 > reports/forexite-2023-03-01.json
```

| UTC sample date | Missing tick M15 slots | Slots containing nonflat Forexite minutes |
| --- | ---: | ---: |
| 2023-02-20 | 12 | 12 |
| 2023-03-01 | 9 | 9 |
| 2023-03-02 | 12 | 12 |
| 2023-04-03 | 8 | 8 |
| 2023-05-01 | 8 | 8 |
| Total | 49 | 49 |

This supports source-specific gaps on the sampled dates; the archive's actual feed lineage, price side, exact minute-label convention, historical execution fidelity and redistribution rights remain unverified. It cannot replace missing synchronized bid/ask ticks or certify the unsampled 1,090 missing slots. It does not establish that all dates were full trading sessions. Do not copy the M1 OHLC prices into the primary tick files, splice in an unrelated provider, or select dates based on returns. The data blocker remains.

Other-source access review: [Exness public tick history](https://www.exness.global/tick-history/) describes indicative bid/ask data, but the page request returned HTTP 403; stopped without retrying/bypassing. Dukascopy's [official export documentation](https://wiki.dukascopy.com/en/development/data-export) describes a requester-pays S3 daily tick archive; no AWS requests, account creation or costs were authorized. Earlier public hourly request returned HTTP 429; no workaround attempted. [Forex Tester basic data](https://desktop.forextester.com/data/datasources) describes bid-only Forexite minute bars; its [service description](https://desktop.forextester.com/historyservicedescription) associates free access with a purchased software license. No download from that service. An independent authorized XAUUSD bid/ask demo export remains required, not just another bar archive. The Forexite format-information page also returned HTTP 403; the sample uses only the publicly linked archive catalog and makes no unverified price-side or bar-label assumptions.

### Demo export and readiness (2026-12-21)

See [the demo export workflow](DEMO_EXPORT.md) for the original MQL5 history utility and tested offline bundle importer. The MQL5 source has not yet been compiled or run in a terminal. No independent bid/ask data were acquired in this step. The readiness command rechecks partition integrity, records the unresolved review gates, and never approves performance evaluation.
