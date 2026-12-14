from datetime import date

from finextract import FactIndex
from finextract.metrics import resolve

END = date(2025, 12, 31)


def row(value, filed="2026-02-01", accn="a1", form="10-K", **kw):
    return dict(val=value, end=END.isoformat(), filed=filed, accn=accn, form=form) | kw


def doc(concept, rows, unit="USD", taxonomy="us-gaap"):
    return {"cik": 1, "facts": {taxonomy: {concept: {"units": {unit: rows}}}}}


def test_metric_resolution():
    d = {"cik": 1, "facts": {"us-gaap": {
        "RevenueFromContractWithCustomerExcludingAssessedTax": {"units": {"USD": [row(90, start="2025-01-01")]}}}}}
    r = resolve(FactIndex(d), "revenue", END, date(2025, 1, 1))
    assert (r.status, r.relation, r.fact) == ("candidate_only", "narrower", None)
    r = resolve(FactIndex(d), "revenue", END, date(2025, 1, 1), allow_substitution=True)
    assert (r.status, r.relation, r.fact.value) == ("substituted", "narrower", 90)
    d["facts"]["us-gaap"]["Revenues"] = {"units": {"USD": [row(100, start="2025-01-01")]}}
    r = resolve(FactIndex(d), "revenue", END, date(2025, 1, 1))
    assert (r.status, r.fact.concept, len(r.seen)) == ("ok", "Revenues", 2)
    d["facts"]["us-gaap"]["SalesRevenueNet"] = {"units": {"USD": [row(101, start="2025-01-01")]}}
    assert resolve(FactIndex(d), "revenue", END, date(2025, 1, 1)).status == "ambiguous"
    assert resolve(FactIndex(d), "total_assets", END).status == "missing"


def test_conflicting_exact_tag_is_not_bypassed():
    d = {"cik": 1, "facts": {"us-gaap": {"Revenues": {"units":{"USD":[row(100,start="2025-01-01"),row(110,start="2025-01-01",accn="a2")]}}, "SalesRevenueNet":{"units":{"USD":[row(100,start="2025-01-01")]}}}}}
    r = resolve(FactIndex(d), "revenue", END, date(2025,1,1))
    assert r.status == "ambiguous" and r.fact is None
