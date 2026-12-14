"""Arithmetic validation of explicitly scoped accounting identities."""
from dataclasses import dataclass
from datetime import timedelta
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


def check_rollforward(opening: Candidate | None, closing: Candidate | None, change: Candidate | None) -> CheckResult:
    """Closing balance minus opening balance equals the period change (for example cash on the cash-flow statement)."""
    if opening is None or closing is None or change is None:
        return CheckResult("skipped", "Missing input")
    def scope(c):
        return (c.cik.lstrip("0"), c.accession, c.unit, c.dimensions, c.entity.lstrip("0") if c.entity else None)
    if not closing.accession or closing.dimensions is None or not closing.entity or closing.entity.lstrip("0") != closing.cik.lstrip("0"):
        return CheckResult("skipped", "Entity or context not established")
    if scope(opening) != scope(closing) or scope(change) != scope(closing):
        return CheckResult("skipped", "Incompatible filing, unit, entity or dimensions")
    if (opening.start is not None or closing.start is not None or change.start is None
            or opening.end != change.start - timedelta(days=1) or closing.end != change.end):
        return CheckResult("skipped", "Balances do not bracket the change period")
    if (opening.taxonomy, opening.concept) != (closing.taxonomy, closing.concept):
        return CheckResult("skipped", "Opening and closing balance definitions differ")
    actual = opening.value + change.value
    tolerance = half_unit(opening.decimals) + half_unit(closing.decimals) + half_unit(change.decimals)
    passed = abs(closing.value - actual) <= tolerance
    return CheckResult("passed" if passed else "failed", "Roll-forward agreement" if passed else "Roll-forward contradiction",
                       closing.value, actual, tolerance)
