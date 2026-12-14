"""Typed access to SEC companyfacts with an explicit, versioned selection policy.

Why this exists: the v1 extractor keyed facts only by period end, accepted any
form (including proxy statements with rounded numbers) and turned missing
values into 0. Here every fact keeps its full period (start, end), unit, form
and accession, and missing data stays absent (callers get ``None``).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable

SELECTION_POLICY_VERSION = "sel-v24"

# Default to domestic periodic filings; other forms may repeat rounded figures.
ANNUAL_FORMS = frozenset({"10-K", "10-K/A", "10-KT", "10-KT/A"})
QUARTERLY_FORMS = frozenset({"10-Q", "10-Q/A"})
PERIODIC_FORMS = ANNUAL_FORMS | QUARTERLY_FORMS
FOREIGN_FORMS = frozenset({"20-F", "20-F/A", "40-F", "40-F/A"})


@dataclass(frozen=True)
class Fact:
    """One reported XBRL value for one concept and one period."""

    concept: str
    taxonomy: str
    unit: str
    value: Decimal
    start: date | None
    end: date
    form: str
    accession: str
    filed: date
    decimals: str | None = None
    fiscal_year: int | None = None  # filing focus, NOT automatically the year of each comparative fact
    fiscal_period: str | None = None

    @property
    def is_instant(self) -> bool:
        return self.start is None

    @property
    def days(self) -> int | None:
        if self.start is None:
            return None
        return (self.end - self.start).days + 1


def _parse_date(raw: str | None) -> date | None:
    if not isinstance(raw, str) or not raw:
        return None
    try:
        return date.fromisoformat(raw[:10])
    except ValueError:
        return None


class FactIndex:
    """Index over a companyfacts JSON document.

    Selection rule (sel-v3, unchanged since): for a given concept, unit and exact period
    (start, end), keep only facts from periodic forms and pick the one filed
    most recently. A later 10-K that restates a prior year therefore wins,
    which gives "as most recently reported" history.
    """

    def __init__(self, companyfacts: dict[str, Any], *, as_of: date | None = None):
        self.entity_name: str = companyfacts.get("entityName", "")
        self.as_of = as_of
        self._facts: dict[tuple[str, str], list[Fact]] = {}
        self._resolved: dict[tuple[str, str, frozenset[str]], tuple[Fact, ...]] = {}
        self._conflicts: dict[tuple[str, str, frozenset[str]], tuple[Fact, ...]] = {}
        all_facts = companyfacts.get("facts", {})
        for taxonomy, concepts in all_facts.items():
            for concept, body in concepts.items():
                for unit, items in body.get("units", {}).items():
                    parsed = [f for f in (self._parse(taxonomy, concept, unit, i) for i in items)
                              if f and (as_of is None or f.filed <= as_of)]
                    if parsed:
                        self._facts.setdefault((concept, unit), []).extend(parsed)
        self.forms_seen: set[str] = {
            item.get("form", "")
            for concepts in all_facts.values()
            for body in concepts.values()
            for items in body.get("units", {}).values()
            for item in items
        }

    @staticmethod
    def _parse(taxonomy: str, concept: str, unit: str, item: dict[str, Any]) -> Fact | None:
        end = _parse_date(item.get("end"))
        filed = _parse_date(item.get("filed"))
        start = _parse_date(item.get("start"))
        if (end is None or filed is None or item.get("val") is None or isinstance(item["val"], bool)
                or (item.get("start") and start is None) or (start is not None and start > end)):
            return None
        try:
            value = Decimal(str(item["val"]))
        except InvalidOperation:
            return None
        if not value.is_finite():
            return None
        return Fact(
            concept=concept,
            taxonomy=taxonomy,
            unit=unit,
            value=value,
            start=start,
            end=end,
            form=str(item.get("form", "")),
            accession=str(item.get("accn", "")),
            filed=filed,
            decimals=str(item["decimals"]) if item.get("decimals") is not None else None,
            fiscal_year=item["fy"] if type(item.get("fy")) is int and 1900 <= item["fy"] <= 2200 else None,
            fiscal_period=str(item["fp"]) if item.get("fp") is not None else None,
        )

    def has(self, concept: str) -> bool:
        return any(key[0] == concept for key in self._facts)

    def latest_filed(self, forms: Iterable[str]) -> date | None:
        """Most recent filing date among facts from the given forms."""
        allowed = frozenset(forms)
        return max((f.filed for facts in self._facts.values() for f in facts if f.form in allowed), default=None)

    def every_filing(self, concept: str, unit: str) -> list[Fact]:
        """Every reported value, including older filings of the same period (used to spot restatements)."""
        return list(self._facts.get((concept, unit), []))

    def facts(self, concept: str, unit: str = "USD", forms: Iterable[str] = PERIODIC_FORMS) -> list[Fact]:
        """All facts for a concept/unit from the given forms, latest filing per period."""
        allowed = frozenset(forms)
        cache_key = (concept, unit, allowed)
        if cache_key in self._resolved:
            return list(self._resolved[cache_key])
        latest: dict[tuple[date | None, date], list[Fact]] = {}
        for fact in self._facts.get((concept, unit), []):
            if fact.form not in allowed:
                continue
            key = (fact.start, fact.end)
            current = latest.get(key)
            if current is None or fact.filed > current[0].filed:
                latest[key] = [fact]
            elif fact.filed == current[0].filed:
                current.append(fact)
        # A date does not order two filings submitted on the same day. Neither their accession numbers nor
        # JSON order establishes which conflicting figure is correct. Never fall back to an older value.
        best = [min(group, key=lambda f: (f.accession, f.taxonomy, f.form)) for group in latest.values()
                if len({(f.taxonomy, f.value) for f in group}) == 1]
        self._conflicts[cache_key] = tuple(f for group in latest.values() if len({(f.taxonomy, f.value) for f in group}) > 1 for f in group)
        resolved = tuple(sorted(best, key=lambda f: (f.end, f.start or f.end)))
        self._resolved[cache_key] = resolved
        return list(resolved)

    def conflicts(self, concept: str, unit: str = "USD", forms: Iterable[str] = PERIODIC_FORMS) -> list[Fact]:
        """Latest same-period conflicts, including their accessions; identical duplicates are not conflicts."""
        forms = frozenset(forms)
        self.facts(concept, unit, forms)
        return list(self._conflicts[(concept, unit, forms)])

    def get(
        self,
        concept: str,
        end: date,
        start: date | None = None,
        unit: str = "USD",
        forms: Iterable[str] = PERIODIC_FORMS,
        tolerance_days: int = 0,
    ) -> Fact | None:
        """Fact for an exact period. ``tolerance_days`` allows 52/53-week drift on start."""
        forms = frozenset(forms)
        candidates = [f for f in self.facts(concept, unit, forms) if f.end == end]
        if any(f.end == end and f.start == start for f in self.conflicts(concept, unit, forms)):
            return None
        exact = [f for f in candidates if f.start == start]
        if exact:
            return exact[0]
        nearby = [f for f in candidates if start is not None and f.start is not None
                  and abs((f.start - start).days) <= tolerance_days]
        return nearby[0] if len(nearby) == 1 else None

    def instants_on(self, concept: str, end: date, unit: str = "shares") -> list[Fact]:
        """All instant facts on a date (used for multi-class share counts)."""
        return [
            f
            for f in self._facts.get((concept, unit), [])
            if f.start is None and f.end == end
        ]
