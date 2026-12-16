import hashlib
import json
from pathlib import Path
import pytest
from finextract import audit_filing
from finextract.cli import main

FIX=Path(__file__).parent/"fixtures"
ROOT=Path(__file__).resolve().parents[1]
ACCESSION="0000000001-26-000001"

def secondary():
    return json.dumps({"cik":1,"facts":{"us-gaap":{"Assets":{"units":{"USD":[
        {"val":5000000000,"end":"2025-12-31","accn":ACCESSION,"form":"10-K","filed":"2026-02-01"}]}}}}}).encode()

def test_audit_report_and_hashes():
    raw=(FIX/"instance.xml").read_bytes()
    report=audit_filing(raw,cik="1",accession=ACCESSION,companyfacts=secondary(),
                        calculation=(FIX/"calculation.xml").read_bytes())
    assert report["inputs_sha256"]["instance"]==hashlib.sha256(raw).hexdigest()
    assets=next(x for x in report["facts"] if x["concept"]=="Assets" and x["dimensions"]==[])
    assert assets["state"]=="corroborated" and assets["value"]=="5000000000"
    assert assets["semantic_verified"] is False
    assert report["summary"]["calculation_states"]["incomplete"]==1
    assert json.loads(json.dumps(report))==report

def test_audit_wrong_issuer_and_missing_secondary():
    raw=(FIX/"instance.xml").read_bytes()
    with pytest.raises(ValueError,match="issuer"):
        audit_filing(raw,cik="2",accession=ACCESSION)
    with pytest.raises(ValueError,match="issuer"):
        audit_filing(raw,cik="1",accession=ACCESSION,companyfacts=b'{"cik":2}')
    report=audit_filing(raw,cik="1",accession=ACCESSION)
    assert report["summary"]["fact_states"].get("corroborated",0)==0

def test_cli_fact_and_missing(capsys):
    file=str(ROOT/"benchmarks/fixtures/synthetic_0000000001.json")
    assert main(["fact",file,"--concept","Assets","--end","2025-12-31","--taxonomy","us-gaap"])==0
    assert json.loads(capsys.readouterr().out)["fact"]["value"]=="5000000000"
    assert main(["fact",file,"--concept","Nope","--end","2025-12-31"])==1
    assert json.loads(capsys.readouterr().out)["status"]=="missing_concept"

def test_cli_audit_json_and_invalid_input(tmp_path,capsys):
    dest=tmp_path/"audit.json"
    assert main(["audit",str(FIX/"instance.xml"),"--cik","1","--accession",ACCESSION,"--output",str(dest)])==0
    assert json.loads(dest.read_text())["summary"]["primary_rows"]>0
    assert main(["audit",str(FIX/"instance.xml"),"--cik","2","--accession",ACCESSION])==2
    assert "issuer" in capsys.readouterr().err
