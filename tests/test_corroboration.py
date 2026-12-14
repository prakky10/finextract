from dataclasses import replace
from datetime import date
from decimal import Decimal
from finextract.xbrl.models import Candidate, corroborate, overlaps
from finextract.xbrl.companyfacts import candidates

def primary():
    return Candidate(source="arelle", cik="1", accession="a", concept="Assets",
                     taxonomy="us-gaap", unit="USD", value=Decimal("1000"),
                     start=None, end=date(2025,12,31), dimensions=(), entity="1", decimals="-1")

def test_agreement_not_semantic_certification():
    p = primary()
    s = replace(p, source="companyfacts", dimensions=None, entity=None)
    r = corroborate([p, s])
    assert r["state"] == "corroborated"
    assert not r["semantic_verified"]

def test_conflicting_primary_duplicates():
    p = primary()
    assert corroborate([p, replace(p, value=Decimal(2000))])["state"] == "quarantined"

def test_missing_primary_and_dimensions():
    p = primary()
    s = replace(p, source="companyfacts", dimensions=None, entity=None)
    assert corroborate([s])["state"] == "withheld"
    assert corroborate([replace(p, dimensions=(("segment","a"),)), s])["state"] == "withheld"

def test_rounding_only_if_declared():
    p = primary()
    assert overlaps(p, replace(p, value=Decimal(1009)))
    exact = replace(p, decimals=None)
    assert not overlaps(exact, replace(exact, value=Decimal(1001)))

def test_companyfacts_adapter_preserves_unknown_dimensions():
    d = {"cik": 1, "facts": {"us-gaap": {"Assets": {"units": {"USD": [
        {"accn":"a","form":"10-K","val":1000,"end":"2025-12-31","decimals":-3},
        {"accn":"a","form":"10-K","val":True,"end":"2025-12-31"},
    ]}}}}}
    result = candidates(d, {"a"})
    assert len(result) == 1
    assert result[0].dimensions is None
    assert result[0].decimals == "-3"
