# Data Lab — import and replay a past session

![Data Lab](screenshots/data-lab.jpeg)

The **DATA LAB** lives in **Paper → Data**. It lets you import a past Nifty
session from a CSV/JSON/ZIP file or a direct download URL, validate it, and replay it through
the same point-in-time engine and genuine paper broker as live trading.

This is the answer to “a website gives me the whole day’s chart/stats”: if the
site provides a downloadable/exportable table, the Data Lab can consume it.

## What can be imported

A **Nifty spot/index OHLCV** series is required:

| Column | Aliases accepted |
|---|---|
| time | `timestamp`, `datetime`, `date`, `time`, `ts` |
| open/high/low/close | `o/h/l/c`, `openPrice`, … |
| volume | `vol`, `v`, `volumeTraded` |

Times can be ISO, `DD-MM-YYYY HH:MM`, `HH:MM`, or epoch. If only a time is
present, the import date is used. Data is filtered to 09:15–15:30 IST.

Optional inputs:
- **Prior high / low / close** — needed for Fibonacci pivots. If omitted, the
  Data Lab tries Yahoo daily data; if that fails, the import is rejected rather
  than using lookahead values.
- **India VIX** — optional.
- **Name** — free-form label.

Formats:
- CSV, TSV, semicolon-separated
- JSON array of row objects, or an object with a `candles` / `data` / `rows`
  array
- ZIP containing one CSV/JSON
- HTML **data tables** (first usable table is extracted)
- Direct URL to any of the above (size limit 15 MB, SSRF-safe fetch)

1m bars are ideal. Coarser bars (≈5m) are expanded to 1m so the 5m/15m engine
aggregates still reproduce the original bars; this is flagged in data quality.
If there is no option-chain file, option premiums/OI are reconstructed causally
and the dataset is labelled **RECON**. A real intraday chain can be supplied as
a second file or inside a JSON export in the normalized long format:
`ts,strike,option_type,ltp,oi,chg_oi,iv,bid,ask,volume`.
Datasets with at least two timestamped chain snapshots are labelled **CHAIN** and
use the imported real premiums/OI.

## What is NOT parsed

- **Chart screenshots/images** — OCR of candlestick charts is not reliable enough
  for trading decisions. Export the chart as CSV/JSON or use a data table.
- **Arbitrary HTML chart pages** — only actual HTML tables or direct CSV/JSON
  downloads are used. A JavaScript chart canvas has no data in the HTML.
- **Option-chain-only files without spot candles** — the replay needs the index
  OHLCV series for the engine; upload the spot file and the option-chain file
  together (or use JSON with both arrays).

## Validation

Every import produces:
- candle count, option-row count, strikes, option snapshots
- missing-bar count, duplicate removal, inconsistent OHLC count
- data-quality score 0–100
- warnings (missing prior, no option chain, coarse bars, short session)

The replay uses only rows at or before each decision minute. Importing a whole
day does **not** let the engine see the future.

## Replay / practice

From an imported dataset:
- **chart** → loads the session into the candlestick chart with signal markers
- **practice** → runs the full paper-practice engine on that day (next-minute
  fills, charges, SL/TP, configurable max open positions, daily lock)
- **Practice all N sessions** → batch run with aggregate metrics and attribution

The result is labelled `Imported dataset` and shows the dataset name, quality,
option-surface type and exact source, so imported results are never confused
with live or simulator results.

## API

```bash
# list
curl http://127.0.0.1:8010/api/datasets

# upload (base64 content)
curl -X POST http://127.0.0.1:8010/api/datasets/import \
  -H 'content-type: application/json' \
  -d '{"name":"Nifty 11 Dec","date":"2026-12-11",
       "filename":"nifty.csv","content_base64":"...",
       "prior_high":26138.22,"prior_low":25929.07,"prior_close":26050.15,
       "vix":13.73}'

# direct URL
curl -X POST http://127.0.0.1:8010/api/datasets/import-url \
  -H 'content-type: application/json' \
  -d '{"url":"https://example.com/nifty.csv","date":"2026-12-11","name":"Nifty"}'

# free Yahoo Nifty 1m (last ~7 sessions)
curl -X POST http://127.0.0.1:8010/api/datasets/fetch-yahoo \
  -H 'content-type: application/json' -d '{"date":"2026-12-10"}'

# chart / practice
curl "http://127.0.0.1:8010/api/replay?dataset_id=<id>&tf=5m"
curl -X POST http://127.0.0.1:8010/api/practice/run \
  -H 'content-type: application/json' \
  -d '{"dataset_ids":["<id>"],"starting_cash":100000}'

# research profile: multi-timeframe confluence + 25% target / 10% stop
curl -X POST http://127.0.0.1:8010/api/practice/run \
  -H 'content-type: application/json' \
  -d '{"dataset_ids":["<id>"],"starting_cash":100000,
       "constraints":{"context_mode":true,"min_confluence":8,"sl_pct":10,"target_pct":25}}'
```

## Example

The Data Lab was verified with a real 375-bar Nifty session export:
- imported as **90/100** quality
- loaded into the chart with four signal markers
- paper practice completed in ~4 seconds
- a second JSON file with 73 real intraday chain snapshots + 3,066 option rows
  imported as **100/100**, labelled **CHAIN**, and replayed with the real OI/PCR
- exact data-quality warnings were shown
- the result was labelled `Imported dataset · …`, not live or simulator

## Limitations

- The free public sources are not uniform. Export from your charting site in a
  tabular format; generic scraping of every site is intentionally not attempted.
- No intraday option OI in a spot-only export → reconstructed options.
- Wide option-chain tables (one row per strike with CE/PE columns) need reshaping
  into the long format; the importer accepts long rows. Historical option stats
  can come from a normalized file or a free/paid broker history API.
- A chart image is not a dataset. Use the site's CSV/JSON export.
