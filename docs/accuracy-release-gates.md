# Accuracy release gates

The eight accuracy tasks add synthetic checks and conservative extraction guards. Before publishing a real-world accuracy claim or adopting this branch as EquityLens's production financial engine:

- Run all supported Python CI jobs and both offline benchmark gates.
- Verify real recent 10-K, 10-Q and legacy non-inline instance retrieval using an operator's own local SEC contact. Do not put that identity into the repository.
- Inspect real SEC Financial Statement Data Sets for per-share unit spelling and rounding/truncation behavior. No implicit unit alias is enabled.
- Build an initial independently reviewed corpus of about 500 values across at least ten varied issuers, including standalone cash-flow quarters, multi-class shares, stock splits and restatements. Track false values as well as missing ones.
- Expand to issuer-disjoint holdouts and approximately 100 issuers / 300 filings. Report coverage and accuracy on each distinct extraction path, not just returned values.
- Validate semantic definitions, reporting vintages, extension taxonomy and foreign issuer handling before a full statement or valuation integration. Complete taxonomies and sophisticated XBRL checks may need an optional Arelle adapter; standard-library core remains dependency-free.

Historical EquityLens results are not a FinExtract benchmark. Do not claim a real-filing accuracy percentage based on synthetic tests.
