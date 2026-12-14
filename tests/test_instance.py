from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from finextract.xbrl import corroborate_all
from finextract.xbrl.companyfacts import candidates
from finextract.xbrl.instance import instance_candidates

END = date(2025, 12, 31)
INSTANCE = (Path(__file__).parent / "fixtures" / "instance.xml").read_bytes()


def test_instance_candidates():
    c = instance_candidates(INSTANCE, cik="1", accession="0000000001-26-000001", form="10-K")
    by = {(x.concept, x.context_id): x for x in c}
    assets = by[("Assets", "i")]
    assert (assets.value, assets.decimals, assets.dimensions, assets.entity, assets.unit, assets.taxonomy) == \
        (Decimal("5000000000"), "-6", (), "0000000001", "USD", "us-gaap")
    assert assets.start is None and assets.end == END and assets.document_period == END
    assert by[("Assets", "seg")].dimensions == (("{http://fasb.org/us-gaap/2025}StatementBusinessSegmentsAxis", "{http://example.com/20251231}RetailMember"),)
    eps = by[("EarningsPerShareDiluted", "d")]
    assert (eps.unit, eps.value, eps.start) == ("USD/shares", Decimal("-1.25"), date(2025, 1, 1))
    assert by[("AdjustedThing", "d")].taxonomy == "exm"
    assert ("PaymentsOfDividends", "d") not in by  # nil is absent, not zero
    with pytest.raises(ValueError):
        instance_candidates(b'<!DOCTYPE x [<!ENTITY a "b">]>' + INSTANCE, cik="1", accession="a")


def test_instance_corroborates_with_companyfacts():
    accession = "0000000001-26-000001"
    primary = instance_candidates(INSTANCE, cik="1", accession=accession)
    secondary = candidates({"cik": 1, "facts": {"us-gaap": {"Assets": {"units": {"USD": [
        dict(val=5000000000, end="2025-12-31", filed="2026-02-01", accn=accession, form="10-K")]}}}}}, {accession})
    results = corroborate_all([*primary, *secondary])
    by = {(key[3], key[7]): value for key, value in results.items()}
    assert by[("Assets", ())]["state"] == "corroborated"
    assert by[("Assets", ())]["sources"] == ["instance", "companyfacts"]
    assert by[("Liabilities", ())]["state"] == "withheld"  # Company Facts row not supplied: nothing vouches for it


def test_filing_file_discovery(monkeypatch, tmp_path):
    from finextract import SECEdgarClient
    from finextract.sec import pick_instance
    assert pick_instance(["x-20251231.htm", "x-20251231_htm.xml", "x-20251231_cal.xml", "FilingSummary.xml", "R2.xml"]) == "x-20251231_htm.xml"
    assert pick_instance(["x-20181231.xml", "x-20181231_lab.xml", "x-20181231.xsd"]) == "x-20181231.xml"
    with pytest.raises(LookupError):
        pick_instance(["a.xml", "b.xml"])
    client = SECEdgarClient(cache_dir=tmp_path)
    urls = []
    def download(url, accept="application/json"):
        urls.append(url)
        if url.endswith("index.json"):
            return b'{"directory": {"item": [{"name": "x_htm.xml"}, {"name": "x_cal.xml"}, {"name": "x.htm"}]}}'
        return b"<xbrl/>"
    monkeypatch.setattr(client, "_download", download)
    assert client.get_instance(320193, "0000320193-25-000079") == b"<xbrl/>"
    assert client.get_instance(320193, "0000320193-25-000079") == b"<xbrl/>"
    assert urls == ["https://www.sec.gov/Archives/edgar/data/320193/000032019325000079/index.json",
                    "https://www.sec.gov/Archives/edgar/data/320193/000032019325000079/x_htm.xml"]
    assert client.get_calculation(320193, "0000320193-25-000079") == b"<xbrl/>"
    with pytest.raises(ValueError):
        client.get_instance(320193, "../../etc")
    with pytest.raises(ValueError):
        client._filing_file(320193, "0000320193-25-000079", "../x.xml", False)


def test_encoded_dtd_refused():
    raw = '<?xml version="1.0" encoding="UTF-16"?><!DOCTYPE x [<!ENTITY a "b">]><x/>'.encode("utf-16")
    with pytest.raises(ValueError):
        instance_candidates(raw,cik="1",accession="a")

def test_non_dimensional_scenario_not_entity_wide():
    raw = INSTANCE.replace(b"<period><instant>2025-12-31</instant></period></context>", b"<period><instant>2025-12-31</instant></period><scenario><exm:Other>scope</exm:Other></scenario></context>",1)
    c = instance_candidates(raw,cik="1",accession="a")
    assert next(x for x in c if x.concept=="Assets" and x.context_id=="i").dimensions != ()
