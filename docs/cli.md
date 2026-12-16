# CLI and audit API

Install from source with `python -m pip install -e .`. The CLI runs offline and requires no SEC contact. For the bundled synthetic demo:

```sh
finextract fact benchmarks/fixtures/synthetic_0000000001.json --concept Assets --end 2025-12-31 --taxonomy us-gaap
finextract audit benchmarks/fixtures/synthetic_instance.xml --cik 1 --accession 0000000001-26-000001 --calculation benchmarks/fixtures/synthetic_calculation.xml --output audit.json
```

The fact command returns JSON including selection status, evidence and alternatives. Use `--start` for duration facts, `--as-of` for filing date cutoff, and `--include-foreign` for 20-F/40-F. Taxonomy collisions are withheld unless the operator selects the intended taxonomy. The named metric registry remains US-GAAP-specific.

The audit command accepts one local instance XML, an optional Company Facts JSON (`--companyfacts`), and optional calculation linkbase. Supply the real issuer CIK and accession, not a ticker. The Python equivalent is `finextract.audit_filing(instance_bytes, cik=..., accession=..., companyfacts=..., calculation=...)`. Input SHA-256 hashes support reproducibility but do not authenticate provenance. Keep the original SEC filing URLs separately. Decimal values are exported as strings to avoid binary floating-point loss.

Exit codes: 0 = selected fact or audit completed without a detected contradiction, 1 = withheld fact or audit contradiction, 2 = invalid input/read failure. Exit 0 on an audit does not mean every fact was corroborated or every check was complete. Read the result's state counts and limitations; never treat missing checks as passed.

For live retrieval, use the Python SEC client with your own locally configured contact. Cache data is not automatically refreshed. This CLI does not make network requests.
