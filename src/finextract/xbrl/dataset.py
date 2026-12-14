"""Optional quarterly FSDS corroboration. Rounded periods are never silently exact.

NUM has no exact duration start or full dimensions. Bind only to a unique Arelle
context by concept, period length, rounded end and unit. PRE proves a face line,
not that an arbitrary tag represents the requested accounting metric.
"""
import calendar
import csv
import io
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
import zipfile

from .models import Candidate


def rounded_end(d: date) -> str:
    lower = d.replace(day=1) - timedelta(days=1)
    upper = d.replace(day=calendar.monthrange(d.year, d.month)[1])
    return min((lower, upper), key=lambda x: abs((x - d).days)).strftime("%Y%m%d")


def _quarters(c: Candidate) -> int:
    return 0 if c.start is None else round(((c.end - c.start).days + 1) / 91)


# Do not assume unit aliases or rounding mode until verified on real archives.
_UOM_ALIASES: dict[str, str] = {}
_FSDS_DECIMALS = None


def dataset_candidates(num: list[dict], pre: list[dict], anchors: list[Candidate]) -> list[Candidate]:
    result = []
    for row in num:
        if row.get("coreg") or row.get("segments") or row.get("value") in (None, ""):
            continue
        matches = [c for c in anchors if c.accession == row.get("adsh") and c.concept == row.get("tag")
                   and row.get("uom") == c.unit and c.dimensions == () and rounded_end(c.end) == row.get("ddate")
                   and str(_quarters(c)) == str(row.get("qtrs"))
                   and (row.get("version", "").split("/")[0] == c.taxonomy
                        or row.get("version") == c.accession and c.taxonomy not in {"us-gaap", "dei", "srt", "ifrs-full"})]
        if len({c.identity for c in matches}) != 1:
            continue
        anchor = matches[0]
        presentation = tuple(sorted({r.get("plabel", "") for r in pre
                                     if r.get("adsh") == row.get("adsh") and r.get("tag") == row.get("tag")
                                     and r.get("version") == row.get("version") and r.get("inpth") == "0"
                                     and r.get("stmt") in {"BS", "IS", "CF"}}))
        if not presentation:
            continue
        try:
            result.append(replace(anchor, source="dataset", value=Decimal(row["value"]), decimals=_FSDS_DECIMALS,
                                  context_id=None, calculation="not_available", dimensions=None,
                                  presentation=presentation))
        except (InvalidOperation, ValueError):
            continue
    return result


def from_archives(paths: list[Path], anchors: list[Candidate]) -> list[Candidate]:
    """Read cached archives only. Missing quarters are a coverage limit, never a vote."""
    result = []
    accessions = {c.accession for c in anchors}
    for path in paths:
        with zipfile.ZipFile(path) as archive:
            def rows(name: str) -> list[dict]:
                with archive.open(name) as stream:
                    return [r for r in csv.DictReader(io.TextIOWrapper(stream, encoding="utf-8-sig"), delimiter="\t")
                            if r.get("adsh") in accessions]
            # Require submission membership too, so malformed/unrelated NUM rows cannot become evidence.
            subs = {r["adsh"] for r in rows("sub.txt")}
            result.extend(dataset_candidates([r for r in rows("num.txt") if r["adsh"] in subs], rows("pre.txt"), anchors))
    return result
