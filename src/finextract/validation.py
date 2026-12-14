"""Arithmetic validation of explicitly scoped accounting identities."""
from dataclasses import dataclass
from decimal import Decimal
from typing import Sequence
from .xbrl.models import Candidate, half_unit

@dataclass(frozen=True)
class CheckResult:
    status: str
    reason: str
    expected: Decimal | None = None
    actual: Decimal | None = None
    tolerance: Decimal | None = None

def check_sum(total: Candidate | None, parts: Sequence[Candidate | None],
              weights: Sequence[Decimal] | None = None) -> CheckResult:
    """Check an explicitly supplied identity, not accounting certification."""
    if total is None or not parts or any(p is None for p in parts):
        return CheckResult("skipped", "Missing input")
    if weights is None:
        weights = [Decimal(1)] * len(parts)
    if len(weights) != len(parts) or any(not isinstance(w, Decimal) or not w.is_finite() for w in weights):
        raise ValueError("Provide one finite Decimal weight per component")
    def scope(c):
        return (c.cik.lstrip("0"), c.accession, c.start, c.end, c.unit, c.dimensions,
                c.entity.lstrip("0") if c.entity else None)
    if not total.accession or total.dimensions is None or not total.entity or total.entity.lstrip("0") != total.cik.lstrip("0"):
        return CheckResult("skipped", "Entity or context not established")
    if any(scope(p) != scope(total) for p in parts):
        return CheckResult("skipped", "Incompatible filing, period, unit, entity or dimensions")
    ids = [(p.taxonomy, p.concept) for p in parts]
    if len(set(ids)) != len(ids) or (total.taxonomy, total.concept) in ids:
        return CheckResult("skipped", "Duplicate or circular component concepts")
    actual = sum((p.value * w for p, w in zip(parts, weights)), Decimal(0))
    tolerance = half_unit(total.decimals) + sum((half_unit(p.decimals) * abs(w) for p, w in zip(parts, weights)), Decimal(0))
    passed = abs(total.value - actual) <= tolerance
    return CheckResult("passed" if passed else "failed", "Arithmetic agreement" if passed else "Arithmetic contradiction",
                       total.value, actual, tolerance)
