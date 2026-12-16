"""Prepare exact-accession Company Facts fixtures from separately acquired SEC JSON.

No network requests. Never create extraction inputs from expected gold values.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT=Path(__file__).resolve().parent
def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def prepare(manifest_path: Path, source_dir: Path, output: Path):
    manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema_version")!=1 or not manifest.get("filings"):
        raise ValueError("Unsupported or empty real filing manifest")
    output.mkdir(parents=True,exist_ok=True)
    provenance=[]
    seen=set()
    for item in manifest["filings"]:
        name=item["fixture"]
        source=item["source_file"]
        if Path(name).name!=name or Path(source).name!=source or name in seen:
            raise ValueError("Unsafe or duplicate fixture name")
        seen.add(name)
        raw=(source_dir/source).read_bytes()
        doc=json.loads(raw,parse_float=Decimal)
        if str(doc.get("cik","")).lstrip("0")!=item["cik"].lstrip("0"):
            raise ValueError("Source issuer mismatch")
        accession=item["accession"]
        cutoff=date.fromisoformat(item["filed"])
        filtered={}
        count=0
        for taxonomy,concepts in doc["facts"].items():
            for concept,body in concepts.items():
                units={}
                for unit,rows in body["units"].items():
                    selected=[r for r in rows if r.get("accn")==accession and r.get("form")==item["form"]
                              and r.get("filed") and date.fromisoformat(r["filed"])<=cutoff]
                    if selected:
                        units[unit]=selected
                        count+=len(selected)
                if units:
                    filtered.setdefault(taxonomy,{})[concept]={**body,"units":units}
        if not count:
            raise ValueError(f"No facts found for {accession}; refuse empty fixture")
        fixture={"cik":doc["cik"],"entityName":doc.get("entityName",""),"facts":filtered}
        def decimal_string(value):
            if isinstance(value,Decimal):
                return str(value)
            raise TypeError("Unsupported JSON type")
        encoded=(json.dumps(fixture,default=decimal_string,sort_keys=True,indent=2,allow_nan=False)+"\n").encode()
        (output/name).write_bytes(encoded)
        provenance.append({"fixture":name,"cik":item["cik"],"accession":accession,
                           "source_sha256":digest(raw),"fixture_sha256":digest(encoded),"retained_rows":count,
                           "source_url":f"https://data.sec.gov/api/xbrl/companyfacts/CIK{item['cik']}.json"})
    (output/"provenance.json").write_text(json.dumps(provenance,indent=2)+"\n",encoding="utf-8")
    return provenance

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest",type=Path,default=ROOT/"real/manifest.json")
    p.add_argument("--source-dir",required=True,type=Path)
    p.add_argument("--output",required=True,type=Path)
    a=p.parse_args(argv)
    print(json.dumps(prepare(a.manifest,a.source_dir,a.output),indent=2))
    return 0

if __name__=="__main__":
    raise SystemExit(main())
