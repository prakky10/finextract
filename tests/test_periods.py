from datetime import date

from finextract import FactIndex
from finextract.periods import fiscal_years, quarters

END = date(2025, 12, 31)


def row(value, filed="2026-02-01", accn="a1", form="10-K", **kw):
    return dict(val=value, end=END.isoformat(), filed=filed, accn=accn, form=form) | kw


def doc(concept, rows, unit="USD", taxonomy="us-gaap"):
    return {"cik": 1, "facts": {taxonomy: {concept: {"units": {unit: rows}}}}}


def flow(v, start, end, accn, form="10-Q", filed="2026-02-01"):
    return dict(val=v, start=start, end=end, filed=filed, accn=accn, form=form)

CFO = [flow(10, "2025-01-01", "2025-03-31", "q1"), flow(25, "2025-01-01", "2025-06-30", "q2"),
       flow(45, "2025-01-01", "2025-09-30", "q3"), flow(70, "2025-01-01", "2025-12-31", "k", form="10-K")]

def test_quarters_from_year_to_date():
    i = FactIndex(doc("NetCashProvidedByUsedInOperatingActivities", CFO))
    (year,) = fiscal_years(i, "NetCashProvidedByUsedInOperatingActivities")
    q = quarters(i, "NetCashProvidedByUsedInOperatingActivities", year)
    assert [q[k].value for k in ("Q1", "Q2", "Q3", "Q4")] == [10, 15, 20, 25]
    assert [q[k].basis for k in ("Q1", "Q2", "Q3", "Q4")] == ["reported", "derived", "derived", "derived"]
    assert (q["Q4"].start, q["Q4"].end) == (date(2025, 10, 1), END)
    assert [f.accession for f in q["Q4"].sources] == ["k", "q3"]

def test_reported_quarter_preferred_and_missing_stays_missing():
    rows = [r for r in CFO if r["accn"] != "q3"] + [flow(16, "2025-04-01", "2025-06-30", "q2")]
    i = FactIndex(doc("Revenues", rows))
    q = quarters(i, "Revenues", fiscal_years(i, "Revenues")[0])
    assert q["Q2"] is None  # conflicting reported and derived values are withheld
    assert q["Q3"] is None and q["Q4"] is None  # no nine-month figure: never guess

def test_per_share_values_are_never_derived():
    i = FactIndex(doc("EarningsPerShareDiluted", CFO, unit="USD/shares"))
    q = quarters(i, "EarningsPerShareDiluted", fiscal_years(i, "EarningsPerShareDiluted", "USD/shares")[0], unit="USD/shares")
    assert q["Q1"].value == 10 and q["Q2"] is None and q["Q4"] is None

def test_53_week_year_and_16_week_first_quarter():
    rows = [flow(16, "2025-02-02", "2025-05-24", "q1"), flow(28, "2025-02-02", "2025-08-16", "q2"),
            flow(40, "2025-02-02", "2025-11-08", "q3"), flow(53, "2025-02-02", "2026-02-07", "k", form="10-K")]
    i = FactIndex(doc("Revenues", rows))
    q = quarters(i, "Revenues", fiscal_years(i, "Revenues")[0])
    assert [q[k].value for k in ("Q1", "Q2", "Q3", "Q4")] == [16, 12, 12, 13]


def test_mixed_restatement_vintages_withheld():
    rows = [r | {"filed":"2025-05-01"} if r["accn"] == "q1" else r for r in CFO]
    rows.append(flow(8,"2025-01-01","2025-03-31","q1a",form="10-Q/A",filed="2025-07-01"))
    i = FactIndex(doc("NetCashProvidedByUsedInOperatingActivities", rows))
    q = quarters(i, "NetCashProvidedByUsedInOperatingActivities", fiscal_years(i,"NetCashProvidedByUsedInOperatingActivities")[0])
    assert q["Q2"] is None

def test_unknown_monetary_concept_is_not_automatically_additive():
    i = FactIndex(doc("AverageBalance", CFO))
    q = quarters(i,"AverageBalance",fiscal_years(i,"AverageBalance")[0])
    assert q["Q2"] is None
