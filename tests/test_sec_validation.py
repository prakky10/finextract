import json
from dataclasses import replace
from datetime import date
from decimal import Decimal
import pytest
from finextract import Candidate, FactIndex, SECEdgarClient, check_sum

def test_contact_required(monkeypatch, tmp_path):
    monkeypatch.delenv("SEC_USER_AGENT", raising=False)
    client = SECEdgarClient(cache_dir=tmp_path)
    with pytest.raises(ValueError, match="SEC_USER_AGENT"):
        client.get_company_facts(1)

def test_cache_and_offline(monkeypatch, tmp_path):
    monkeypatch.delenv("SEC_USER_AGENT", raising=False)
    client = SECEdgarClient(cache_dir=tmp_path, offline=True)
    with pytest.raises(FileNotFoundError):
        client.get_company_facts(1)
    (tmp_path / "companyfacts_0000000001.json").write_text('{"cik":1,"value":1.25}')
    assert client.get_company_facts(1)["value"] == Decimal("1.25")
    with pytest.raises(ValueError):
        client.get_company_facts("../1")

def test_download_cache(monkeypatch, tmp_path):
    client = SECEdgarClient(cache_dir=tmp_path)
    urls = []
    def download(url):
        urls.append(url)
        return b'{"cik":1,"facts":{}}'
    monkeypatch.setattr(client, "_download", download)
    assert client.get_company_facts(1)["cik"] == 1
    assert client.get_company_facts(1)["cik"] == 1
    assert len(urls) == 1

def test_as_of():
    rows = [{"val": v, "end":"2025-12-31","filed": d,"accn":"a","form":"10-K"} for v,d in
            [(100,"2026-02-01"),(200,"2026-03-01")]]
    doc = {"facts":{"us-gaap":{"Assets":{"units":{"USD":rows}}}}}
    assert FactIndex(doc, as_of=date(2026,2,15)).get("Assets",date(2025,12,31)).value == 100

def fact(concept, value):
    return Candidate(source="arelle",cik="1",accession="a",concept=concept,taxonomy="us-gaap",unit="USD",
                     value=Decimal(value),start=None,end=date(2025,12,31),dimensions=(),entity="1")

def test_validation():
    a,l,e = fact("Assets",100),fact("Liabilities",60),fact("Equity",40)
    assert check_sum(a,[l,e]).status == "passed"
    assert check_sum(a,[l,replace(e,value=Decimal(50))]).status == "failed"
    assert check_sum(a,[l,None]).status == "skipped"
    assert check_sum(a,[l,replace(e,unit="EUR")]).status == "skipped"
    assert check_sum(a,[l,l]).status == "skipped"

def test_month_end_rounding():
    from finextract.xbrl.dataset import rounded_end
    assert rounded_end(date(2026,1,2)) == "20251231"
    assert rounded_end(date(2026,1,29)) == "20260131"
