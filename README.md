# FinExtract

**Evidence-first financial data extraction and validation for financial AI.**

Financial analysis is only as reliable as the numbers underneath it. A model can write a convincing investment thesis while using the wrong fiscal period, confusing a debt component with total debt, or interpreting a missing value as zero. FinExtract aims to make those failures detectable before they propagate into analysis.

## From EquityLens to an independent open-source library

FinExtract originated as a major component of **EquityLens**, a separately developed agentic equity research platform designed to turn public company disclosures into evidence-backed financial analysis and structured research reports.

Building EquityLens exposed a recurring engineering problem: financial extraction, accounting interpretation and validation are fundamentally different tasks from generating research narratives. Improving model quality alone cannot guarantee that an input number has the right period, currency, reporting entity or accounting definition.

FinExtract separates the reusable financial data layer from the larger application so developers can use and improve it independently. The goal is to provide a transparent, deterministic foundation for investment research, financial analytics, risk systems and AI agents. EquityLens remains a separate project; its research orchestration, valuation, prompts and report generation are outside the scope of this repository.

## Design principles

- **Evidence before inference:** retain the filing accession, concept, period, unit and provenance.
- **Missing is not zero:** do not invent unavailable values or silently choose a conflicting number.
- **Deterministic first:** core extraction and validation should work without paid AI services.
- **Separate numerical agreement from accounting meaning:** two matching source representations do not establish that a metric is the correct consolidated total.
- **Reproducible evaluation:** report both accuracy and coverage; withholding every uncertain value is not success.
- **Privacy by default:** SEC contacts are provided locally by each operator, not embedded in the library.

## Architecture

```mermaid
flowchart TD
    A[SEC EDGAR Company Facts and submissions] --> B[Typed financial facts]
    D[Primary filing / iXBRL - planned parser] --> E[Source candidates]
    F[SEC Financial Statement Data Sets] --> E
    B --> E
    B --> C[Period and filing-date selection]
    E --> G[Corroboration and arithmetic checks]
    C --> H[Financial statement normalization - planned]
    G --> H
    H --> I[Downstream research and analytics]
```

## Current development snapshot

| Capability | Status |
| --- | --- |
| SEC Company Facts / submissions downloader | Implemented; offline tests included |
| Exact-period fact selection, restatement handling and conflict detection | Implemented |
| Filing-date cutoff (as-of selection) | Implemented for indexed facts |
| Typed XBRL candidates and source corroboration | Implemented |
| SEC bulk dataset adapter with primary context anchors | Implemented; limited test coverage |
| Scope-aware arithmetic checks | Initial implementation |
| Primary iXBRL parser, semantic mapping and full statement construction | Planned migration |
| Public, independently reviewed accuracy benchmark | Planned |

FinExtract is in early development. A historical filing-date cutoff applied to a current Company Facts document is not a guaranteed point-in-time historical archive. Arithmetic checks are not accounting certification. No standalone accuracy percentage is claimed yet.

## Quick start

```sh
git clone https://github.com/prakky10/finextract.git
cd finextract
python -m pip install -e ".[dev]"
python -m pytest
```

Set the environment variable SEC_USER_AGENT locally to your application name and your real contact email before making live SEC requests. Do not commit your contact configuration or credentials. No contact is needed for locally cached or downloaded data.

```python
from datetime import date
from finextract import FactIndex, SECEdgarClient

client = SECEdgarClient()
document = client.get_company_facts(320193)  # Apple CIK
index = FactIndex(document, as_of=date(2026, 1, 1))
fact = index.get("Assets", end=date(2025, 9, 27), unit="USD")
if fact is not None:
    print(fact.value, fact.accession, fact.filed)
else:
    print("Missing or conflicting fact")
```

The SEC client uses a process-wide request throttle, local caching, bounded retries, fixed SEC endpoints and no redirects. Refresh cached data explicitly when needed. Operators are responsible for SEC fair-access compliance across processes.

## Roadmap

1. Expand primary-filing and bulk-data extraction and provenance.
2. Migrate statement-aware accounting concept mapping and fiscal normalization.
3. Add full balance-sheet, income-statement and cash-flow reconciliation.
4. Build a reproducible benchmark across issuers, sectors, annual and interim periods.
5. Provide a stable Python SDK, CLI, structured exports and documentation.

The original financial engine's internal evaluations guide development, but are not yet reproduced in this standalone package. Contributions involving public filings, documented accounting edge cases, tests and source-backed corrections are welcome.

See [architecture](docs/architecture.md), [contributing](CONTRIBUTING.md), and [security](SECURITY.md).

## License

Apache-2.0. FinExtract provides data-processing tools, not accounting certification or investment advice.
