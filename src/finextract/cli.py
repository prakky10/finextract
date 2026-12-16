"""FinExtract command-line interface. All extraction and audit commands are offline."""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from datetime import date
from decimal import Decimal
from pathlib import Path
from . import __version__
from .facts import FactIndex, FOREIGN_FORMS, PERIODIC_FORMS
from .audit import audit_filing,json_value
from .metrics import METRICS, resolve

def _date(value):
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Expected YYYY-MM-DD") from exc

def _emit(result,output):
    text=json.dumps(json_value(result),indent=2,allow_nan=False)+"\n"
    if output:
        Path(output).write_text(text,encoding="utf-8")
    else:
        sys.stdout.write(text)

def main(argv=None):
    parser=argparse.ArgumentParser(prog="finextract",description="Evidence-first financial fact tools")
    parser.add_argument("--version",action="version",version=__version__)
    sub=parser.add_subparsers(dest="command",required=True)
    fact=sub.add_parser("fact",help="Select an exact-period fact or named metric from local JSON")
    fact.add_argument("file",type=Path)
    group=fact.add_mutually_exclusive_group(required=True)
    group.add_argument("--concept")
    group.add_argument("--metric",choices=sorted(METRICS))
    fact.add_argument("--end",required=True,type=_date)
    fact.add_argument("--start",type=_date)
    fact.add_argument("--as-of",type=_date)
    fact.add_argument("--taxonomy")
    fact.add_argument("--unit",default=None)
    fact.add_argument("--include-foreign",action="store_true")
    fact.add_argument("--output",type=Path)
    audit=sub.add_parser("audit",help="Audit local XBRL instance and optional secondary/linkbase files")
    audit.add_argument("instance",type=Path)
    audit.add_argument("--cik",required=True)
    audit.add_argument("--accession",required=True)
    audit.add_argument("--companyfacts",type=Path)
    audit.add_argument("--calculation",type=Path)
    audit.add_argument("--form",default="")
    audit.add_argument("--filed",default="")
    audit.add_argument("--output",type=Path)
    args=parser.parse_args(argv)
    try:
        if args.command=="fact":
            doc=json.loads(args.file.read_bytes(),parse_float=Decimal)
            index=FactIndex(doc,as_of=args.as_of,taxonomy=args.taxonomy)
            forms=PERIODIC_FORMS|FOREIGN_FORMS if args.include_foreign else PERIODIC_FORMS
            if args.metric:
                if args.unit is not None and args.unit!=METRICS[args.metric].unit:
                    raise ValueError("Metric unit conflicts with registry")
                selected=resolve(index,args.metric,args.end,args.start,forms)
            else:
                selected=index.select(args.concept,args.end,args.start,args.unit or "USD",forms)
            result=asdict(selected)
            result["as_of"]=args.as_of
            result["taxonomy_filter"]=args.taxonomy
            result["source_file"]=str(args.file)
            _emit(result,args.output)
            return 0 if selected.fact is not None else 1
        report=audit_filing(args.instance.read_bytes(),cik=args.cik,accession=args.accession,
            companyfacts=args.companyfacts.read_bytes() if args.companyfacts else None,
            calculation=args.calculation.read_bytes() if args.calculation else None,
            form=args.form,filed=args.filed)
        _emit(report,args.output)
        summary=report["summary"]
        failed=(summary["fact_states"].get("quarantined",0) or
                summary["calculation_states"].get("failed",0) or
                summary["statement_states"].get("failed",0))
        return 1 if failed else 0
    except (OSError,ValueError,TypeError,KeyError,AttributeError,ArithmeticError) as exc:
        print(f"finextract: {exc}",file=sys.stderr)
        return 2
