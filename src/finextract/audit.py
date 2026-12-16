"""Integrated, offline-first audit of one filing's supported numeric facts."""
from __future__ import annotations

import hashlib
from collections import Counter
from dataclasses import asdict
from datetime import date
from decimal import Decimal
from typing import Any
from .facts import FOREIGN_FORMS, PERIODIC_FORMS, SELECTION_POLICY_VERSION
from .xbrl.models import SHADOW_VERSION, corroborate_all
from .xbrl.instance import instance_candidates
from .xbrl.companyfacts import candidates
from .xbrl.calculation import check_calculations, parse_calculation
from .statement_checks import run_statement_checks

AUDIT_SCHEMA_VERSION = "1"

def json_value(value: Any) -> Any:
    """JSON-ready representation with lossless Decimal strings and ISO dates."""
    if isinstance(value, (Decimal,date)):
        return str(value)
    if isinstance(value, dict):
        return {k:json_value(v) for k,v in value.items()}
    if isinstance(value,(tuple,list)):
        return [json_value(v) for v in value]
    return value

def _digest(raw: bytes | None) -> str | None:
    return hashlib.sha256(raw).hexdigest() if raw is not None else None

def audit_filing(instance: bytes, *, cik: str, accession: str,
                 companyfacts: bytes | None = None, calculation: bytes | None = None,
                 form: str = "", filed: str = "") -> dict:
    """Return provenance, corroboration and statement diagnostics, not normalized totals.

    All supplied evidence must refer to one issuer and filing. Numerical corroboration
    is not proof of financial semantics. Missing secondary evidence is not agreement.
    """
    import json
    import re
    if not re.fullmatch(r"[0-9]{1,10}",str(cik)) or int(cik)==0:
        raise ValueError("Invalid issuer CIK")
    if not re.fullmatch(r"[0-9]{10}-[0-9]{2}-[0-9]{6}",accession):
        raise ValueError("Invalid filing accession")
    if filed:
        date.fromisoformat(filed)
    primary = instance_candidates(instance,cik=str(cik),accession=accession,form=form,filed=filed)
    if not primary or not any(c.entity and c.entity.lstrip("0")==str(cik).lstrip("0") for c in primary):
        raise ValueError("No supported primary numeric facts with matching issuer")
    # Reject conflicting registrant evidence instead of presenting a mixed entity as a verified filing.
    calculation_checks = []
    calculation_status = "not_supplied"
    if calculation is not None:
        primary, calculation_checks = check_calculations(primary,parse_calculation(calculation))
        calculation_status = "evaluated" if calculation_checks else "no_applicable_relationships"
    secondary = []
    if companyfacts is not None:
        doc = json.loads(companyfacts,parse_float=Decimal)
        if not isinstance(doc,dict) or str(doc.get("cik","")).lstrip("0") != str(cik).lstrip("0"):
            raise ValueError("Company Facts issuer differs from requested CIK")
        secondary = candidates(doc,{accession},PERIODIC_FORMS|FOREIGN_FORMS)
    results = corroborate_all([*primary,*secondary])
    facts = []
    for identity,result in results.items():
        _,_,taxonomy,concept,start,end,unit,dimensions = identity
        facts.append({"taxonomy":taxonomy,"concept":concept,"start":start,"end":end,
                      "unit":unit,"dimensions":dimensions,**result})
    facts.sort(key=lambda r:(r["taxonomy"],r["concept"],r["end"],r["start"] or date.min,r["unit"],repr(r["dimensions"])))
    statements = [{"check":name,"start":start,"end":end,**asdict(check)}
                  for (name,start,end),check in run_statement_checks(primary).items()]
    statements.sort(key=lambda r:(r["check"],r["end"],r["start"] or date.min))
    counts=Counter(r["state"] for r in facts)
    return json_value({
        "schema_version":AUDIT_SCHEMA_VERSION,"selection_policy":SELECTION_POLICY_VERSION,
        "corroboration_policy":SHADOW_VERSION,"cik":str(cik).zfill(10),"accession":accession,
        "form":form,"filed":filed,
        "inputs_sha256":{"instance":_digest(instance),"companyfacts":_digest(companyfacts),"calculation":_digest(calculation)},
        "summary":{"primary_rows":len(primary),"secondary_rows":len(secondary),
                   "fact_states":dict(sorted(counts.items())),
                   "calculation_status":calculation_status,
                   "calculation_states":dict(sorted(Counter(r.state for r in calculation_checks).items())),
                   "statement_states":dict(sorted(Counter(r["status"] for r in statements).items()))},
        "facts":facts,"calculation_checks":[asdict(r) for r in calculation_checks],
        "statement_checks":statements,
        "limitations":["Corroboration compares representations of the same issuer disclosure.",
                       "Semantic verification and full taxonomy/statement interpretation remain separate.",
                       "Filing identity is supplied by the caller; byte hashes establish reproducibility, not authenticity."]})
