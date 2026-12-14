"""Synthetic end-to-end extraction and validation gate; not a real-filing accuracy score."""
from __future__ import annotations
import json
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path
from finextract.xbrl.instance import instance_candidates
from finextract.xbrl.calculation import parse_calculation, check_calculations
from finextract.xbrl.companyfacts import candidates
from finextract.xbrl.models import corroborate_all
from finextract.statement_checks import run_statement_checks

ROOT = Path(__file__).resolve().parent / "fixtures"
ACCESSION = "0000000001-26-000001"
END = date(2025,12,31)

def evaluate():
    primary = instance_candidates((ROOT/"synthetic_instance.xml").read_bytes(),cik="1",accession=ACCESSION,form="10-K")
    networks = parse_calculation((ROOT/"synthetic_calculation.xml").read_bytes())
    annotated, checks = check_calculations(primary, networks)
    values = {(c.concept,c.context_id):str(c.value) for c in primary}
    calc = {(r.total,r.context_id):r.state for r in checks}
    source = {"cik":1,"facts":{"us-gaap":{"Assets":{"units":{"USD":[{"val":5000000000,"end":"2025-12-31","accn":ACCESSION,"form":"10-K","filed":"2026-02-01"}]}}}}}
    secondary = candidates(source,{ACCESSION})
    results = corroborate_all([*annotated,*secondary])
    total = next(c for c in primary if c.concept=="Assets" and c.dimensions==())
    segment = next(c for c in primary if c.concept=="Assets" and c.dimensions!=())
    statements = run_statement_checks(primary)
    broken = [replace(c,value=Decimal("2500000000")) if c.concept=="AssetsCurrent" else c for c in primary]
    broken_annotated, _ = check_calculations(broken, networks)
    broken_results = corroborate_all([*broken_annotated,*secondary])
    conflicting = replace(secondary[0],source="dataset",value=Decimal("9000000000"))
    dissent = corroborate_all([*annotated,*secondary,conflicting])
    cases = {
        "primary_consolidated_assets": (values.get(("Assets","i")), "5000000000"),
        "primary_segment_assets": (values.get(("Assets","seg")), "2000000000"),
        "primary_negative_eps": (values.get(("EarningsPerShareDiluted","d")), "-1.25"),
        "nil_fact_not_invented": (values.get(("PaymentsOfDividends","d")), None),
        "complete_calculation": (calc.get(("us-gaap_Assets","i")), "passed"),
        "incomplete_calculation": (calc.get(("us-gaap_LiabilitiesAndStockholdersEquity","i")), "incomplete"),
        "corroborated_total": (results[total.identity]["state"], "corroborated"),
        "segment_not_corroborated_by_aggregate": (results[segment.identity]["state"], "withheld"),
        "balance_sheet_identity": (statements[("balance_sheet_balances",None,END)].status,"passed"),
        "missing_optional_equity_component": (statements[("liabilities_and_equity",None,END)].status,"skipped"),
        "broken_calculation_quarantined": (broken_results[total.identity]["state"],"quarantined"),
        "secondary_dissent_quarantined": (dissent[total.identity]["state"],"quarantined"),
    }
    return [{"id":name,"actual":actual,"expected":expected,"passed":actual==expected}
            for name,(actual,expected) in cases.items()]

def main():
    cases = evaluate()
    print(json.dumps({"synthetic":True,"cases":cases,"passed":sum(c["passed"] for c in cases),"total":len(cases)},indent=2))
    return 0 if all(c["passed"] for c in cases) else 1

if __name__=="__main__":
    raise SystemExit(main())
