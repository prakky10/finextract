"""Named metrics as ordered XBRL concept alternatives. A substitution is never silent."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Iterable

from .facts import PERIODIC_FORMS, Fact, FactIndex


@dataclass(frozen=True)
class Alternative:
    concept: str
    relation: str = "exact"  # exact | narrower | broader than the metric's definition


@dataclass(frozen=True)
class Metric:
    name: str
    definition: str
    unit: str
    alternatives: tuple[Alternative, ...]


@dataclass(frozen=True)
class MetricValue:
    metric: str
    status: str  # ok | substituted | ambiguous | missing | candidate_only
    fact: Fact | None = None
    relation: str | None = None
    seen: tuple[Fact, ...] = ()  # every alternative that had a value for the period


def _m(name, definition, unit, *alts):
    return Metric(name, definition, unit, tuple(Alternative(*a) if isinstance(a, tuple) else Alternative(a) for a in alts))


METRICS = {m.name: m for m in (
    _m("revenue", "Total revenue of the consolidated entity", "USD",
       "Revenues", ("RevenueFromContractWithCustomerExcludingAssessedTax", "narrower"),
       ("RevenueFromContractWithCustomerIncludingAssessedTax", "narrower"), "SalesRevenueNet"),
    _m("net_income_parent", "Net income attributable to the parent", "USD", "NetIncomeLoss"),
    _m("net_income_total", "Net income including noncontrolling interests", "USD", "ProfitLoss"),
    _m("operating_income", "Operating income", "USD", "OperatingIncomeLoss"),
    _m("total_assets", "Total assets", "USD", "Assets"),
    _m("total_liabilities", "Total liabilities", "USD", "Liabilities"),
    _m("equity_parent", "Equity attributable to the parent", "USD", "StockholdersEquity"),
    _m("equity_total", "Total equity including noncontrolling interests", "USD",
       "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest", ("StockholdersEquity", "narrower")),
    _m("cash", "Cash and cash equivalents on the balance sheet", "USD",
       "CashAndCashEquivalentsAtCarryingValue",
       ("CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents", "broader")),
    _m("operating_cash_flow", "Net cash from operating activities", "USD",
       "NetCashProvidedByUsedInOperatingActivities",
       ("NetCashProvidedByUsedInOperatingActivitiesContinuingOperations", "narrower")),
    _m("capex", "Payments for property, plant and equipment", "USD",
       "PaymentsToAcquirePropertyPlantAndEquipment", ("PaymentsToAcquireProductiveAssets", "broader")),
    _m("eps_diluted", "Diluted earnings per share", "USD/shares", "EarningsPerShareDiluted"),
)}


def resolve(index: FactIndex, metric: str, end: date, start: date | None = None,
            forms: Iterable[str] = PERIODIC_FORMS, *, allow_substitution: bool = False) -> MetricValue:
    spec = METRICS[metric]
    forms = frozenset(forms)
    selections = [(alt, index.select(alt.concept, end, start, spec.unit, forms)) for alt in spec.alternatives]
    present = [(alt, selected.fact) for alt, selected in selections if selected.fact is not None and selected.fact.taxonomy == "us-gaap"]
    if any(selected.status in {"conflict", "suspect_restatement"} for alt, selected in selections if alt.relation == "exact"):
        return MetricValue(metric, "ambiguous", seen=tuple(f for _, selected in selections for f in selected.alternatives))
    seen = tuple(fact for _, fact in present)
    if not present:
        return MetricValue(metric, "missing")
    exact = [fact for alt, fact in present if alt.relation == "exact"]
    if len({fact.value for fact in exact}) > 1:
        return MetricValue(metric, "ambiguous", seen=seen)  # two "same meaning" tags disagree: withhold
    if exact:
        chosen = max(exact, key=lambda f: f.filed)
        if any(f.filed > chosen.filed for _, f in present):
            return MetricValue(metric, "ambiguous", seen=seen)
        return MetricValue(metric, "ok", chosen, "exact", seen)
    alt, fact = present[0]
    if not allow_substitution or len({f.value for _, f in present}) > 1:
        return MetricValue(metric, "candidate_only", relation=alt.relation, seen=seen)
    return MetricValue(metric, "substituted", fact, alt.relation, seen)
