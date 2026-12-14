from datetime import date
from decimal import Decimal
from finextract import FactIndex

END = date(2025, 12, 31)

def row(value, filed="2026-02-01", accession="0000000000-26-000001", **kwargs):
    return dict(val=value, end=END.isoformat(), filed=filed, accn=accession, form="10-K") | kwargs

def index(*rows):
    return FactIndex({"facts": {"us-gaap": {"Assets": {"units": {"USD": list(rows)}}}}})

def test_latest_restatement():
    result = index(row(10), row(12, filed="2026-03-01")).get("Assets", END)
    assert result.value == Decimal("12")

def test_conflict_never_falls_back():
    i = index(row(10), row(12, filed="2026-03-01"), row(13, filed="2026-03-01"))
    assert i.get("Assets", END) is None
    assert len(i.conflicts("Assets")) == 2

def test_identical_duplicates_and_zero():
    i = index(row(0), row(0))
    assert i.get("Assets", END).value == Decimal(0)
    assert not i.conflicts("Assets")

def test_missing_invalid_and_nonperiodic():
    i = index(row(True), row("NaN"), row(4, form="8-K"), row(7, start="bad"))
    assert i.get("Assets", END) is None

def test_instant_is_not_duration():
    i = index(row(10, start="2025-01-01"))
    assert i.get("Assets", END) is None
    assert i.get("Assets", END, date(2025, 1, 1)).value == Decimal(10)
