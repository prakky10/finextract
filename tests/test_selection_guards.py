from datetime import date
from decimal import Decimal

from finextract import FactIndex
from finextract.facts import restatement_anomaly

END = date(2025, 12, 31)


def row(value, filed="2026-02-01", accn="a1", form="10-K", **kw):
    return dict(val=value, end=END.isoformat(), filed=filed, accn=accn, form=form) | kw


def doc(concept, rows, unit="USD", taxonomy="us-gaap"):
    return {"cik": 1, "facts": {taxonomy: {concept: {"units": {unit: rows}}}}}


def test_anomaly_patterns():
    assert restatement_anomaly(Decimal(352583000), Decimal(352583000000)) == "scale_shift"
    assert restatement_anomaly(Decimal(-500), Decimal(500)) == "sign_flip"
    assert restatement_anomaly(Decimal(510), Decimal(500)) is None
    assert restatement_anomaly(Decimal(0), Decimal(500)) is None

def test_scale_shift_is_withheld_and_visible():
    i = FactIndex(doc("Assets", [row(352583000000), row(352583000, filed="2026-11-01", accn="a2")]))
    assert i.get("Assets", END) is None
    assert i.select("Assets", END).status == "suspect_restatement"
    assert {f.accession for f in i.suspects("Assets")} == {"a1", "a2"}

def test_ordinary_restatement_still_wins():
    i = FactIndex(doc("Assets", [row(1000), row(1040, filed="2026-11-01", accn="a2")]))
    assert i.get("Assets", END).value == Decimal(1040)

def test_value_confirmed_by_an_earlier_filing_is_kept():
    i = FactIndex(doc("Assets", [row(5000), row(5, filed="2026-03-01", accn="a2"), row(5000, filed="2026-11-01", accn="a3")]))
    assert i.get("Assets", END).value == Decimal(5000)

def test_anomaly_policy_allow():
    i = FactIndex(doc("Assets", [row(5000), row(-5000, filed="2026-03-01", accn="a2")]), anomaly_policy="allow")
    assert i.get("Assets", END).value == Decimal(-5000)


def test_select_reasons():
    i = FactIndex(doc("Assets", [row(5)], unit="EUR"))
    assert i.select("Nope", END).status == "missing_concept"
    s = i.select("Assets", END)
    assert s.status == "unit_mismatch" and s.units_available == ("EUR",)
    i = FactIndex(doc("Assets", [row(5, form="8-K")]))
    assert i.select("Assets", END).status == "form_filtered"
    i = FactIndex(doc("Revenues", [row(5, start="2025-01-01")]))
    assert i.select("Revenues", END, date(2025, 10, 1)).status == "period_mismatch"
    assert i.select("Revenues", date(2024, 12, 31)).status == "no_period"
    assert i.select("Revenues", END, date(2025, 1, 1)).fact.value == Decimal(5)
    i = FactIndex(doc("Assets", [row(1), row(2, accn="a2")]))
    assert i.select("Assets", END).status == "conflict"


def test_instants_on_latest_filing_only():
    rows = [row(1000), row(1000, filed="2026-03-01", accn="a2", form="10-K/A"), row(1000, filed="2026-04-01", accn="a3", form="8-K")]
    i = FactIndex(doc("EntityCommonStockSharesOutstanding", rows, unit="shares", taxonomy="dei"))
    assert [f.accession for f in i.instants_on("EntityCommonStockSharesOutstanding", END)] == ["a3"]
    assert [f.accession for f in i.instants_on("EntityCommonStockSharesOutstanding", END, forms={"10-K", "10-K/A"})] == ["a2"]


def test_duplicate_instant_within_filing_not_summed():
    i = FactIndex(doc("EntityCommonStockSharesOutstanding", [row(1000), row(1000)], unit="shares"))
    assert len(i.instants_on("EntityCommonStockSharesOutstanding", END)) == 1

def test_nearby_suspect_cannot_be_bypassed():
    rows = [row(1000, start="2025-01-01"), row(1, start="2025-01-01", filed="2026-03-01", accn="a2"), row(1000, start="2025-01-02")]
    i = FactIndex(doc("Revenues", rows))
    assert i.get("Revenues", END, date(2025,1,1), tolerance_days=2) is None
