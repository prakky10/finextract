"""Fiscal-year discovery and standalone-quarter values.

10-Q cash-flow statements report year-to-date amounts only, and no filing reports the
fourth quarter on its own. A standalone quarter is therefore either a reported fact or
the difference of two cumulative facts of the same fiscal year. Derived values are
labelled and keep both source facts. Nothing is derived for units that do not add up
over time (per-share amounts, share counts, ratios).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Iterable
import re

from .xbrl.models import half_unit

from .facts import ANNUAL_FORMS, PERIODIC_FORMS, Fact, FactIndex

QUARTERS = ("Q1", "Q2", "Q3", "Q4")


@dataclass(frozen=True)
class PeriodValue:
    value: Decimal
    start: date
    end: date
    basis: str  # "reported" | "derived"
    sources: tuple[Fact, ...]  # one fact when reported; (cumulative, earlier cumulative) when derived
    delta: Decimal | None = None  # reported minus derived when both exist; rounding shows up here


def is_additive(unit: str) -> bool:
    """True for plain currency amounts. Per-share, share-count and ratio units cannot be subtracted across periods."""
    return re.fullmatch(r"[A-Z]{3}", unit) is not None


def fiscal_years(index: FactIndex, concept: str, unit: str = "USD",
                 forms: Iterable[str] = ANNUAL_FORMS) -> list[Fact]:
    """Full-year duration facts from annual forms, oldest first. 52/53-week years are 364 or 371 days."""
    return [f for f in index.facts(concept, unit, forms) if f.days is not None and 350 <= f.days <= 380]


def _quarter_number(days: int, year_days: int) -> int | None:
    position = Decimal(4 * days) / Decimal(year_days)
    number = int(position.to_integral_value())
    return number if 1 <= number <= 4 and abs(position - number) <= Decimal("0.35") else None


_ADDITIVE_CONCEPTS = frozenset({
    "Revenues", "SalesRevenueNet", "RevenueFromContractWithCustomerExcludingAssessedTax",
    "NetCashProvidedByUsedInOperatingActivities", "NetCashProvidedByUsedInInvestingActivities",
    "NetCashProvidedByUsedInFinancingActivities", "PaymentsToAcquirePropertyPlantAndEquipment",
    "NetIncomeLoss", "ProfitLoss", "OperatingIncomeLoss", "GrossProfit", "CostOfRevenue",
})

def _compatible(index: FactIndex, before: Fact, through: Fact, forms) -> bool:
    # Different accessions are normal for cumulative quarters. Never mix a revised
    # leg with an unchanged leg without explicit same-filing support.
    if before.taxonomy != through.taxonomy or before.filed > through.filed:
        return False
    if before.accession and before.accession == through.accession:
        return True
    history = index.every_filing(through.concept, through.unit)
    for leg in (before, through):
        matching = [f for f in history if f.form in forms and f.start == leg.start and f.end == leg.end
                    and f.taxonomy == leg.taxonomy]
        if not matching or len({f.value for f in matching}) != 1:
            return False
    return True

def quarters(index: FactIndex, concept: str, year: Fact, unit: str = "USD",
             forms: Iterable[str] = PERIODIC_FORMS, *, additive: bool | None = None) -> dict[str, PeriodValue | None]:
    """Standalone Q1..Q4 of the fiscal year described by ``year`` (a fact from ``fiscal_years``)."""
    forms = frozenset(forms)
    if year.start is None or year.days is None or not 350 <= year.days <= 380 or year.concept != concept or year.unit != unit:
        raise ValueError("year must be a full-year fact of the requested concept and unit")
    if index.get(concept, year.end, year.start, unit, forms) != year:
        raise ValueError("year must be the selected annual fact")
    additive = concept in _ADDITIVE_CONCEPTS if additive is None else additive
    inside = [f for f in index.facts(concept, unit, forms)
              if f.start is not None and f.start >= year.start and f.end <= year.end]
    cumulative: dict[int, Fact | None] = {}
    for fact in inside:
        if fact.start != year.start:
            continue
        number = _quarter_number(fact.days, year.days)
        if number is not None:
            cumulative[number] = None if number in cumulative else fact  # two candidates: ambiguous
    cumulative[4] = year
    result: dict[str, PeriodValue | None] = {}
    for number, label in enumerate(QUARTERS, start=1):
        through = cumulative.get(number)
        before = cumulative.get(number - 1) if number > 1 else None
        start = year.start if number == 1 else (before.end + timedelta(days=1) if before else None)
        alone = [f for f in inside if start is not None and f.start == start
                 and (through is None or f.end == through.end)
                 and _quarter_number(f.days, year.days) == 1]
        reported = alone[0] if len(alone) == 1 else (through if number == 1 else None)
        derived = None
        if number > 1 and through is not None and before is not None and additive and is_additive(unit) and _compatible(index, before, through, forms):
            derived = through.value - before.value
        if reported is not None and derived is not None and abs(reported.value - derived) > half_unit(reported.decimals) + half_unit(through.decimals) + half_unit(before.decimals):
            result[label] = None  # reported and derived values materially disagree
            continue
        if reported is not None:
            result[label] = PeriodValue(reported.value, reported.start, reported.end, "reported", (reported,),
                                        None if derived is None else reported.value - derived)
        elif derived is not None:
            result[label] = PeriodValue(derived, start, through.end, "derived", (through, before))
        else:
            result[label] = None
    return result
