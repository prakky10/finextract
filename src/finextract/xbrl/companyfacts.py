"""Company Facts is a secondary extraction path, with unavailable context explicit."""
from datetime import date
from decimal import Decimal, InvalidOperation
from .models import Candidate
from ..facts import PERIODIC_FORMS


def candidates(document: dict, accessions: set[str], forms: frozenset[str] = PERIODIC_FORMS) -> list[Candidate]:
    if "cik" not in document:
        raise ValueError("Company Facts document has no cik; refusing to return an empty result")
    result = []
    for taxonomy, concepts in document.get("facts", {}).items():
        for concept, body in concepts.items():
            for unit, rows in body.get("units", {}).items():
                for row in rows:
                    if row.get("accn") not in accessions or row.get("form") not in forms:
                        continue
                    # An earlier inline fallback is not a second SEC extraction path.
                    if row.get("source") == "inline_fallback" or isinstance(row.get("val"), bool):
                        continue
                    try:
                        result.append(Candidate(
                            source="companyfacts", cik=str(document["cik"]), accession=row["accn"],
                            concept=concept, taxonomy=taxonomy, unit=unit, value=Decimal(str(row["val"])),
                            start=date.fromisoformat(row["start"]) if row.get("start") else None,
                            end=date.fromisoformat(row["end"]), decimals=str(row["decimals"]) if row.get("decimals") is not None else None,
                            form=row["form"], filed=row.get("filed", "")))
                    except (KeyError, ValueError, InvalidOperation):
                        continue
    return result
