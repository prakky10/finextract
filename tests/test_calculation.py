from dataclasses import replace
from decimal import Decimal
from pathlib import Path

from finextract import corroborate
from finextract.xbrl.calculation import check_calculations, parse_calculation
from finextract.xbrl.instance import instance_candidates

FIXTURES = Path(__file__).parent / "fixtures"
INSTANCE = (FIXTURES / "instance.xml").read_bytes()
CAL = (FIXTURES / "calculation.xml").read_bytes()


def test_calculation_linkbase():
    c = instance_candidates(INSTANCE, cik="1", accession="0000000001-26-000001")
    annotated, results = check_calculations(c, parse_calculation(CAL))
    by = {(r.total, r.context_id): r for r in results}
    assert by[("us-gaap_Assets", "i")].state == "passed"          # 1,999 + 3,000 within rounding of 5,000
    le = by[("us-gaap_LiabilitiesAndStockholdersEquity", "i")]
    assert le.state == "incomplete" and le.missing == ("us-gaap_MinorityInterest",)  # 4,500 vs 5,000, one part absent
    state = {(x.concept, x.context_id): x.calculation for x in annotated}
    assert state[("Assets", "i")] == "passed" and state[("Liabilities", "i")] == "incomplete"
    assert state[("Assets", "seg")] == "not_available"
    broken = [replace(x, value=Decimal("2500000000")) if x.concept == "AssetsCurrent" else x for x in c]
    annotated, results = check_calculations(broken, parse_calculation(CAL))
    assert {(x.concept, x.context_id): x.calculation for x in annotated}[("Assets", "i")] == "failed"
    assert corroborate([x for x in annotated if x.concept == "Assets" and x.dimensions == ()])["state"] == "quarantined"


def test_partial_sum_is_never_passed():
    rows = instance_candidates(INSTANCE, cik="1", accession="a")
    # Even if the remaining two values add to the total, an absent arc child means incomplete.
    rows = [replace(c,value=Decimal("2000000000")) if c.concept=="StockholdersEquity" else c for c in rows]
    _, results = check_calculations(rows,parse_calculation(CAL))
    assert next(r for r in results if r.total=="us-gaap_LiabilitiesAndStockholdersEquity").state == "incomplete"
