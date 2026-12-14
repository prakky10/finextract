"""Source-independent fact identity; corroboration is not semantic verification.

Companyfacts and FSDS are representations of the same issuer disclosure, not
independent accounting opinions. Unknown metadata never proves consolidation.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Literal

SHADOW_VERSION = "financial-shadow-v3"
# Sources parsed from the filing itself, with full contexts. Everything else is a secondary representation.
PRIMARY_SOURCES = frozenset({"arelle", "instance"})
CalculationState = Literal["passed", "failed", "incomplete", "not_available"]


@dataclass(frozen=True)
class Candidate:
    source: str
    cik: str
    accession: str
    concept: str
    taxonomy: str
    unit: str
    value: Decimal
    start: date | None
    end: date
    dimensions: tuple[tuple[str, str], ...] | None = None
    entity: str | None = None
    decimals: str | None = None
    context_id: str | None = None
    presentation: tuple[str, ...] = ()
    calculation: CalculationState = "not_available"
    document_period: date | None = None
    form: str = ""
    filed: str = ""
    namespace: str = ""
    scale: str | None = None  # original display only; value has already been normalized

    def __post_init__(self) -> None:
        if not isinstance(self.value, Decimal) or not self.value.is_finite():
            raise ValueError("Financial candidates require a finite Decimal")

    @property
    def identity(self) -> tuple:
        return (self.cik.lstrip("0"), self.accession, self.taxonomy, self.concept,
                self.start, self.end, self.unit, self.dimensions)

    def to_json(self) -> dict:
        return {k: (str(v) if isinstance(v, (Decimal, date)) else v) for k, v in asdict(self).items()}


def half_unit(decimals: str | None) -> Decimal:
    """Unknown precision permits exact equality only; never guess from trailing zeros."""
    if decimals is None or decimals.upper() == "INF":
        return Decimal(0)
    try:
        n = int(decimals)
        if not -100 <= n <= 100:
            return Decimal(0)
        return Decimal(5).scaleb(-n - 1)
    except (ValueError, InvalidOperation):
        return Decimal(0)


def precision_rank(c: Candidate) -> tuple:
    """Sort key: declared precision first (finest first); unknown precision last."""
    d = c.decimals
    try:
        known = d is not None and (d.upper() == "INF" or -100 <= int(d) <= 100)
    except (ValueError, AttributeError):
        known = False
    return (not known, half_unit(d), c.context_id or "")


def overlaps(a: Candidate, b: Candidate) -> bool:
    return abs(a.value - b.value) <= half_unit(a.decimals) + half_unit(b.decimals)


def _same_identity(primary: Candidate, other: Candidate) -> bool:
    if primary.identity[:7] != other.identity[:7]:
        return False
    if other.entity is not None and other.entity.lstrip("0") != primary.cik.lstrip("0"):
        return False
    # SEC aggregate paths lack complete contexts: they may corroborate only a proven
    # entity-only inline context, never a segment or an unexamined dimensional context.
    return other.dimensions == primary.dimensions or (other.dimensions is None and primary.dimensions == ())


def corroborate(rows: list[Candidate], *, reporting_policy: str = "latest_reported") -> dict:
    """Anchor in one exact filing identity. A secondary majority cannot override it.

    Callers partition requests by exact period/accession before calling this function.
    A passed result corroborates extraction, NOT the financial definition or scope.
    """
    if reporting_policy not in {"original", "latest_reported"}:
        raise ValueError("Unknown reporting policy")
    result = dict(state="withheld", value=None, sources=[], dissent=[], semantic_verified=False,
                  calculation="not_available", reason="No primary filing fact", candidates=[r.to_json() for r in rows])
    primary = [r for r in rows if r.source in PRIMARY_SOURCES]
    if not primary:
        return result
    if len({r.identity for r in primary}) != 1:
        return result | {"reason": "Ambiguous primary fact identity"}
    if any(r.dimensions is None for r in primary):
        return result | {"reason": "Primary context dimensions are unknown"}
    if any(r.entity is None or r.entity.lstrip("0") != r.cik.lstrip("0") for r in primary):
        return result | {"reason": "Registrant entity not proven"}
    if any(not overlaps(a, b) for a in primary for b in primary):
        return result | {"state": "quarantined", "reason": "Inconsistent primary duplicates"}
    # Choose the most precise reported primary duplicate. Never average values.
    chosen = min(primary, key=precision_rank)
    result["selected_primary"] = chosen.to_json()
    statuses = {r.calculation for r in primary}
    calculation = next((s for s in ("failed", "incomplete", "passed") if s in statuses), "not_available")
    result.update(calculation=calculation)
    if calculation == "failed":
        return result | {"state": "quarantined", "reason": "Applicable calculation contradiction"}
    if reporting_policy == "original" and chosen.document_period != chosen.end:
        return result | {"reason": "Comparative is not the original-period filing; restatement policy required"}
    peers = [r for r in rows if r.source not in PRIMARY_SOURCES and _same_identity(chosen, r)]

    def agrees(r: Candidate) -> bool:
        # A secondary path may carry any one of the filing's own duplicates (for example the
        # rounded figure from the text). Equal to a consistent primary duplicate is agreement.
        return overlaps(chosen, r) or any(p.value == r.value for p in primary)

    agreeing, dissent = [], []
    for source in sorted({r.source for r in peers}):
        candidates = [r for r in peers if r.source == source]
        if all(agrees(r) for r in candidates) and all(overlaps(a, b) or (agrees(a) and agrees(b)) for a in candidates for b in candidates):
            agreeing.append(source)
        else:
            dissent.append(source)
    result.update(sources=[chosen.source, *agreeing], dissent=dissent)
    if dissent:
        return result | {"state": "quarantined", "reason": "Unresolved secondary source disagreement"}
    if not agreeing:
        return result | {"state": "quarantined" if dissent else "withheld",
                         "reason": "Primary conflicts with secondary paths" if dissent else "No matching corroboration path"}
    return result | {"state": "corroborated", "value": str(chosen.value),
                     "reason": "Extraction corroborated; metric definition is a separate check"}


def corroborate_all(rows: list[Candidate], *, reporting_policy: str = "latest_reported") -> dict[tuple, dict]:
    """Corroborate every primary fact of a filing. Key: the primary ``identity``.

    Primary rows are partitioned by exact identity, dimensions included, so a segment value never
    makes the consolidated value ambiguous. Secondary rows with unknown dimensions join only the
    entity-wide group.
    """
    groups: dict[tuple, list[Candidate]] = {}
    for row in rows:
        if row.source in PRIMARY_SOURCES:
            groups.setdefault(row.identity, []).append(row)
    for row in rows:
        if row.source not in PRIMARY_SOURCES:
            key = row.identity[:7] + ((),) if row.dimensions is None else row.identity
            if key in groups:
                groups[key].append(row)
    return {key: corroborate(group, reporting_policy=reporting_policy) for key, group in groups.items()}
