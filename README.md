# FinExtract

An early-stage, open-source Python library for extracting financial facts with reproducible evidence. Its goal is to make financial data suitable for downstream analytics without treating a plausible number as a verified number.

## Current capabilities

- Read downloaded SEC EDGAR Company Facts JSON, retaining exact periods, units, accession numbers and filing dates.
- Select the latest periodic filing for each period; quarantine conflicting latest-day facts rather than silently falling back.
- Preserve decimal precision and distinguish missing values from reported zero.
- Model source-level XBRL candidates and compare primary-filing candidates with secondary representations using declared rounding precision.

No paid API, LLM, or network connection is needed for these primitives. This development snapshot does **not** yet include an SEC downloader, primary-filing parser, full financial statement construction, or production accounting validation. Corroboration of extraction does not prove the financial meaning, completeness or accounting correctness of a value.

## Install from source

```sh
git clone https://github.com/prakky10/finextract.git
cd finextract
python -m pip install -e ".[dev]"
python -m pytest
```

## Example

Obtain a Company Facts JSON document from SEC EDGAR (follow its fair-access guidance). Save it locally as `companyfacts.json`.

```python
import json
from datetime import date
from pathlib import Path
from finextract import FactIndex

document = json.loads(Path("companyfacts.json").read_text(), parse_float=str)
index = FactIndex(document)
fact = index.get("Assets", end=date(2025, 12, 31), unit="USD")
if fact is not None:
    print(fact.value, fact.accession, fact.filed)
else:
    print("Missing or conflicting fact")
```

The date and concept are examples; adapt them to the issuer's actual fiscal period and reporting taxonomy. This API selects latest-reported history, not a historical as-of snapshot. A concept match is not automatically a consolidated statement total.

## Development roadmap

1. SEC ingestion, explicit as-of selection, and source provenance.
2. Primary iXBRL parsing and SEC Financial Statement Data Sets adapters.
3. Statement-aware concept mapping, fiscal-period and unit normalization.
4. Accounting checks, bounded reconciliation, and explicit uncertainty.
5. Reproducible, independently reviewed benchmarks with accuracy **and** coverage.
6. Stable SDK, CLI and packaging.

See [architecture](docs/architecture.md), [contributing](CONTRIBUTING.md) and [security](SECURITY.md).

## License

Apache-2.0. This library provides data-processing tools, not accounting certification or investment advice.
