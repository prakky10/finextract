from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from finextract import Candidate, corroborate
from finextract.xbrl import corroborate_all
from finextract.xbrl.companyfacts import candidates
from finextract.xbrl.dataset import dataset_candidates

END = date(2025, 12, 31)


def primary(**kw):
    base = dict(source="arelle", cik="1", accession="a", concept="Assets", taxonomy="us-gaap", unit="USD",
                value=Decimal("1234567"), start=None, end=END, dimensions=(), entity="1", decimals="0", context_id="c1")
    return Candidate(**(base | kw))

def test_unknown_precision_never_outranks_declared_precision():
    a = primary(decimals="-3")
    b = primary(value=Decimal("1235000"), decimals=None, context_id="c2")
    s = replace(a, source="companyfacts", dimensions=None, entity=None, decimals=None)
    r = corroborate([a, b, s])
    assert r["state"] == "corroborated" and r["selected_primary"]["value"] == "1234567"

def test_secondary_equal_to_rounded_primary_duplicate_agrees():
    a = primary()
    b = primary(value=Decimal("1200000"), decimals="-5", context_id="c2")
    s = replace(a, source="companyfacts", value=Decimal("1200000"), dimensions=None, entity=None, decimals=None)
    r = corroborate([a, b, s])
    assert r["state"] == "corroborated" and r["value"] == "1234567"
    wrong = replace(s, value=Decimal("1250000"))  # inside b's rounding band but equal to neither duplicate
    assert corroborate([a, b, wrong])["state"] == "quarantined"

def test_fsds_four_decimal_limit_and_per_share_unit():
    rate = primary(concept="EffectiveIncomeTaxRateContinuingOperations", unit="pure", value=Decimal("0.21456"),
                   start=date(2025, 1, 1), decimals="5")
    eps = primary(concept="EarningsPerShareBasic", unit="USD/shares", value=Decimal("6.11"), start=date(2025, 1, 1), decimals="2")
    def num(tag, uom, value):
        return dict(adsh="a", tag=tag, version="us-gaap/2025", ddate="20251231", qtrs="4", uom=uom, value=value, coreg="", segments="")
    def pre(tag):
        return dict(adsh="a", tag=tag, version="us-gaap/2025", inpth="0", stmt="IS", plabel=tag)
    d = dataset_candidates([num(rate.concept, "pure", "0.2146")], [pre(rate.concept)], [rate])
    assert corroborate([rate, *d])["state"] == "quarantined"  # rounding mode not established
    d = dataset_candidates([num(eps.concept, "USD", "6.1100")], [pre(eps.concept)], [eps])
    assert d == []  # do not equate currency and per-share units
    d = dataset_candidates([num(eps.concept, "USD/shares", "6.1100")], [pre(eps.concept)], [eps])
    assert len(d) == 1 and corroborate([eps, *d])["state"] == "corroborated"


def test_corroborate_all_keeps_segments_apart():
    total = primary()
    segment = primary(value=Decimal("400000"), dimensions=(("us-gaap:StatementBusinessSegmentsAxis", "x:RetailMember"),), context_id="c9")
    secondary = replace(total, source="companyfacts", dimensions=None, entity=None, decimals=None)
    results = corroborate_all([total, segment, secondary])
    assert results[total.identity]["state"] == "corroborated"
    assert results[segment.identity]["state"] == "withheld"  # no secondary path can vouch for a segment
    assert corroborate([total, segment, secondary])["reason"] == "Ambiguous primary fact identity"


def test_candidates_require_cik():
    with pytest.raises(ValueError):
        candidates({"facts": {}}, {"a1"})


def test_dissent_quarantines_even_with_agreement():
    a = primary()
    s = replace(a, source="companyfacts", dimensions=None, entity=None)
    d = replace(s, source="dataset", value=Decimal("2000000"))
    assert corroborate([a, s, d])["state"] == "quarantined"

def test_unknown_primary_context_withheld():
    a = primary(dimensions=None)
    assert corroborate([a])["state"] == "withheld"
