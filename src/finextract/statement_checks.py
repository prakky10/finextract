"""Standard statement identities run on one filing's primary candidates.

These complement the filer's calculation linkbase: a few identities that commercial-company
filings should satisfy, checked on entity-wide contexts only. A check is "failed" only when
every component it could need was present; otherwise the difference is reported as skipped.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal

from .validation import CheckResult, check_rollforward, check_sum
from .xbrl.models import Candidate, overlaps, precision_rank, PRIMARY_SOURCES

EQUITY_TOTAL = "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"
CASH = "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"
CASH_CHANGE = CASH + "PeriodIncreaseDecreaseIncludingExchangeRateEffect"
# name -> (total, required parts, optional parts). All weights are +1.
SUM_IDENTITIES = {
    "balance_sheet_balances": ("Assets", ("LiabilitiesAndStockholdersEquity",), ()),
    "liabilities_and_equity": ("LiabilitiesAndStockholdersEquity", ("Liabilities", EQUITY_TOTAL),
                               ("TemporaryEquityCarryingAmountAttributableToParent",
                                "RedeemableNoncontrollingInterestEquityCarryingAmount")),
    "cash_flow_sums": (CASH_CHANGE, ("NetCashProvidedByUsedInOperatingActivities",
                                     "NetCashProvidedByUsedInInvestingActivities",
                                     "NetCashProvidedByUsedInFinancingActivities"),
                       ("EffectOfExchangeRateOnCashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",)),
}


def _pick(candidates: list[Candidate], concept: str, start: date | None, end: date) -> Candidate | None:
    rows = [c for c in candidates if c.taxonomy == "us-gaap" and c.concept == concept and c.dimensions == ()
            and c.start == start and c.end == end]
    if not rows or any(not overlaps(a, b) for a in rows for b in rows):
        return None
    return min(rows, key=precision_rank)


def run_statement_checks(candidates: list[Candidate]) -> dict[tuple[str, date | None, date], CheckResult]:
    """Run every identity for every period in the filing. Key: (identity name, start, end)."""
    candidates = [c for c in candidates if c.source in PRIMARY_SOURCES and c.dimensions == () and c.entity and c.entity.lstrip("0") == c.cik.lstrip("0")]
    if len({(c.cik.lstrip("0"), c.accession) for c in candidates}) > 1:
        raise ValueError("Statement checks require exactly one filing identity")
    results: dict[tuple[str, date | None, date], CheckResult] = {}
    periods = {(c.start, c.end) for c in candidates if c.dimensions == ()}
    for name, (total, required, optional) in SUM_IDENTITIES.items():
        for start, end in periods:
            top = _pick(candidates, total, start, end)
            if top is None:
                continue
            needed = [_pick(candidates, concept, start, end) for concept in required]
            extra = [_pick(candidates, concept, start, end) for concept in optional]
            if name == "liabilities_and_equity" and needed[1] is None:
                # No total-equity tag: parent equity plus any noncontrolling interest is the same quantity.
                needed[1] = _pick(candidates, "StockholdersEquity", start, end)
                extra.append(_pick(candidates, "MinorityInterest", start, end))
            parts = [*needed, *(c for c in extra if c is not None)]
            check = check_sum(top, parts, [Decimal(1)] * len(parts))
            if check.status == "failed" and any(c is None for c in extra):
                check = replace(check, status="skipped", reason="Sum differs and an optional component is unproven")
            elif check.status == "passed" and any(c is None for c in extra):
                check = replace(check, reason="Disclosed components balance; untagged optional components not independently verified")
            results[(name, start, end)] = check
    for start, end in periods:
        change = _pick(candidates, CASH_CHANGE, start, end) if start is not None else None
        if change is None:
            continue
        opening = start - timedelta(days=1)
        results[("cash_rollforward", start, end)] = check_rollforward(
            _pick(candidates, CASH, None, opening) if opening else None, _pick(candidates, CASH, None, end), change)
    return results
