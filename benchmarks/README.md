# Offline benchmark

Run `python benchmarks/evaluate.py` after installing the project. The initial synthetic fixtures test the evaluator only; the 100% synthetic baseline is not a real-filing accuracy claim. Report correct, missing, wrong, correct abstention and false values separately. For real data, use independently checked filing statement values, exact periods and units, source accessions and explicit precision; keep discovery and issuer-level holdout sets separate. Use a separate baseline for a newly expanded real-filing corpus, not the synthetic baseline. No network requests are needed.

Run `python benchmarks/evaluate_validation.py` for twelve synthetic end-to-end validation cases. This is a separate state/behavior regression gate, not a financial accuracy metric. Keep synthetic and real-filing results separate. Before release, verify SEC instance discovery on annual, quarterly and legacy filings; check FSDS unit/precision behavior against actual archives; and manually review filing-backed gold values across issuer-level holdouts.

For a separate real-filing pilot with independently sourced extraction inputs, see [real/README.md](real/README.md). Reference rows are pending independent review and must not be interpreted as a measured accuracy score.
