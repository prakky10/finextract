# Real-filing benchmark: pilot

This is a **staged reference set**, not a published accuracy result. The first 14 values were transcribed from the consolidated statements in [Apple's FY2025 Form 10-K](https://www.sec.gov/Archives/edgar/data/320193/000032019325000079/aapl-20250927.htm) (pp. 29, 31 and 33), filed October 31, 2025. A second reviewer must independently check every value, unit, period, definition and evidence reference before these rows become approved gold. The revenue row intentionally tests the named metric rather than guessing a tag from the expected value.

The extraction inputs must come separately from the actual SEC Company Facts endpoint, never from the reference rows. This setup scopes the input to the exact accession and records byte hashes. It tests filing-specific extraction, not restatement selection across all filings.

1. Obtain `https://data.sec.gov/api/xbrl/companyfacts/CIK0000320193.json` via your own compliant SEC client. Save the original response as `CIK0000320193.json` in a local source folder. Configure your own contact identity locally; do not publish it.
2. Prepare exact-accession fixtures:
   ```sh
   python benchmarks/prepare_real.py --source-dir /path/to/sec-inputs --output .finextract-benchmark/fixtures
   ```
3. Evaluate separately from synthetic CI:
   ```sh
   python benchmarks/evaluate.py --gold benchmarks/real/gold --fixtures .finextract-benchmark/fixtures --baseline .finextract-benchmark/real-baseline.json
   ```
   Do not reuse the synthetic accuracy floor. Missing values and incorrect values must be reported honestly.
4. Independently verify the gold and expand to diverse issuers, filings, quarters and accounting edge cases. Establish a versioned real-data baseline only after review.

No real SEC Company Facts response is bundled and the pilot has not been executed against SEC inputs. The public filing text was inspected, but Company Facts retrieval was not available in the development environment. No accuracy percentage is claimed.
