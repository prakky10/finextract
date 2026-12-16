import hashlib
import importlib.util
import json
from pathlib import Path
import pytest

ROOT=Path(__file__).resolve().parents[1]
def module():
    spec=importlib.util.spec_from_file_location("prepare_real",ROOT/"benchmarks/prepare_real.py")
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

def test_prepare_filters_exact_accession_and_preserves_decimal(tmp_path):
    raw=b'{"cik":1,"facts":{"us-gaap":{"Assets":{"units":{"USD":[{"accn":"a","form":"10-K","filed":"2026-02-01","val":1.123456789123456789},{"accn":"b","form":"10-K","filed":"2026-02-01","val":99}]}}}}}'
    (tmp_path/"source.json").write_bytes(raw)
    manifest={"schema_version":1,"filings":[{"cik":"0000000001","accession":"a","form":"10-K","filed":"2026-02-01","fixture":"out.json","source_file":"source.json"}]}
    path=tmp_path/"manifest.json"
    path.write_text(json.dumps(manifest))
    result=module().prepare(path,tmp_path,tmp_path/"output")
    doc=json.loads((tmp_path/"output/out.json").read_bytes())
    rows=doc["facts"]["us-gaap"]["Assets"]["units"]["USD"]
    assert len(rows)==1 and rows[0]["val"]=="1.123456789123456789"
    assert result[0]["source_sha256"]==hashlib.sha256(raw).hexdigest()
    manifest["filings"][0]["accession"]="unknown"
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError,match="No facts"):
        module().prepare(path,tmp_path,tmp_path/"output2")

def test_real_seed_has_sources_and_review_status():
    path=ROOT/"benchmarks/real/gold/apple_fy2025.jsonl"
    rows=[json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    assert len(rows)==14
    assert all(r["review_status"]=="assistant_transcribed_pending_independent_review" and "sec.gov/Archives" in r["evidence"] for r in rows)
