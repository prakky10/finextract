"""Check the filer's own calculation linkbase (``*_cal.xml``) against the instance facts.

The linkbase states which concepts add up to which total, with weights. Running those sums
per context turns "caller-supplied identities" into every identity the filer declared.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation
from xml.etree import ElementTree as ET

from ..validation import check_sum
from .models import Candidate, overlaps, precision_rank, PRIMARY_SOURCES
from .xml_safety import safe_root

LINK = "http://www.xbrl.org/2003/linkbase"
XLINK = "http://www.w3.org/1999/xlink"
_SEVERITY = {"not_available": 0, "passed": 1, "incomplete": 2, "failed": 3}


@dataclass(frozen=True)
class CalcResult:
    role: str
    context_id: str
    total: str
    state: str  # passed | failed | incomplete
    missing: tuple[str, ...]
    expected: Decimal | None
    actual: Decimal | None


def parse_calculation(raw: bytes) -> dict[str, dict[str, list[tuple[str, Decimal]]]]:
    """role URI -> parent key -> [(child key, weight)]. A key is the href fragment, e.g. ``us-gaap_Assets``."""
    root = safe_root(raw)
    if root.tag != f"{{{LINK}}}linkbase":
        raise ValueError("Not an XBRL linkbase")
    networks: dict[str, dict[str, list[tuple[str, Decimal]]]] = {}
    for link in root.iter(f"{{{LINK}}}calculationLink"):
        labels = {loc.get(f"{{{XLINK}}}label"): loc.get(f"{{{XLINK}}}href", "").rsplit("#", 1)[-1]
                  for loc in link.findall(f"{{{LINK}}}loc")}
        if len(labels) != len(link.findall(f"{{{LINK}}}loc")):
            raise ValueError("Ambiguous locator labels; full XBRL relationship resolution required")
        network = networks.setdefault(link.get(f"{{{XLINK}}}role", ""), {})
        for arc in link.findall(f"{{{LINK}}}calculationArc"):
            if arc.get("use", "optional") != "optional" or arc.get("priority", "0") != "0":
                raise ValueError("Calculation arc overrides require full relationship resolution")
            arcrole = arc.get(f"{{{XLINK}}}arcrole")
            if arcrole not in {None, "http://www.xbrl.org/2003/arcrole/summation-item"}:
                raise ValueError("Unsupported calculation arcrole")
            parent = labels.get(arc.get(f"{{{XLINK}}}from"))
            child = labels.get(arc.get(f"{{{XLINK}}}to"))
            try:
                weight = Decimal(arc.get("weight", ""))
            except InvalidOperation:
                continue
            if not weight.is_finite() or weight == 0 or not parent or not child:
                raise ValueError("Invalid calculation arc")
            existing = network.setdefault(parent, [])
            if any(c == child and w != weight for c, w in existing):
                raise ValueError("Conflicting calculation weights")
            if (child, weight) not in existing:
                existing.append((child, weight))
    return networks


def check_calculations(candidates: list[Candidate], networks) -> tuple[list[Candidate], list[CalcResult]]:
    """Return candidates with ``calculation`` set, and one result per total, role and context."""
    by_context: dict[tuple, dict[str, Candidate | None]] = {}
    for c in sorted(candidates, key=precision_rank):
        if c.context_id is None or c.source not in PRIMARY_SOURCES or c.dimensions is None:
            continue
        context = (c.cik.lstrip("0"), c.accession, c.context_id, c.unit, c.start, c.end, c.dimensions, c.entity)
        facts = by_context.setdefault(context, {})
        key = f"{c.taxonomy}_{c.concept}"
        if key not in facts:
            facts[key] = c  # most precise duplicate
        elif facts[key] is not None and not overlaps(facts[key], c):
            facts[key] = None  # inconsistent duplicates: unusable
    results: list[CalcResult] = []
    state: dict[tuple, str] = {}
    for role, network in networks.items():
        for parent, arcs in network.items():
            for context, facts in by_context.items():
                context_id = context[2]
                total = facts.get(parent)
                present = [(facts[child], weight) for child, weight in arcs if facts.get(child) is not None]
                if total is None or not present:
                    continue
                missing = tuple(child for child, _ in arcs if facts.get(child) is None)
                check = check_sum(total, [c for c, _ in present], [w for _, w in present])
                if check.status == "skipped":
                    continue
                outcome = "incomplete" if missing else ("passed" if check.status == "passed" else "failed")
                results.append(CalcResult(role, context_id, parent, outcome, missing, check.expected, check.actual))
                for key in (parent, *(f"{c.taxonomy}_{c.concept}" for c, _ in present)):
                    if _SEVERITY[outcome] > _SEVERITY[state.get((context, key), "not_available")]:
                        state[(context, key)] = outcome
    def annotate(c):
        context = (c.cik.lstrip("0"), c.accession, c.context_id, c.unit, c.start, c.end, c.dimensions, c.entity)
        return replace(c, calculation=state.get((context, f"{c.taxonomy}_{c.concept}"), c.calculation))
    annotated = [annotate(c) if c.source in PRIMARY_SOURCES else c for c in candidates]
    return annotated, results
