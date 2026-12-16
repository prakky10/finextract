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

SELECTION_POLICY_VERSION = "sel-v26"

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


@dataclass(frozen=True)
class Selection:
    """Why a lookup did or did not return a fact. ``fact`` is set only when status == "ok"."""

    status: str  # ok | missing_concept | unit_mismatch | form_filtered | no_period | period_mismatch | conflict | suspect_restatement
    fact: Fact | None = None
    reason: str = ""
    alternatives: tuple[Fact, ...] = ()
    units_available: tuple[str, ...] = ()


_SCALE_FACTORS = (Decimal(10) ** 3, Decimal(10) ** 6, Decimal(10) ** 9)


def restatement_anomaly(new: Decimal, old: Decimal) -> str | None:
    """Name the pattern when a re-reported value looks like a tagging error rather than a restatement."""
    if new == old or new == 0 or old == 0:
        return None
    if new == -old:
        return "sign_flip"
    ratio = abs(new / old)
    for factor in _SCALE_FACTORS:
        if abs(ratio / factor - 1) <= Decimal("0.001") or abs(ratio * factor - 1) <= Decimal("0.001"):
            return "scale_shift"
    return None


def _parse_date(raw: str | None) -> date | None:
    if not isinstance(raw, str) or not raw:
        return None
    try:
        return date.fromisoformat(raw[:10])
    except ValueError:
        return None


class FactIndex:
    """Index over a companyfacts JSON document.

    Select the most recent allowed filing for an exact concept/unit/period,
    subject to duplicate, taxonomy and restatement guards. Specify taxonomy
    explicitly for an isolated US-GAAP, IFRS or DEI view.
    """

    def __init__(self, companyfacts: dict[str, Any], *, as_of: date | None = None,
                 anomaly_policy: str = "withhold", taxonomy: str | None = None):
        if anomaly_policy not in {"withhold", "allow"}:
            raise ValueError("Unknown anomaly policy")
        self.entity_name: str = companyfacts.get("entityName", "")
        self.as_of = as_of
        if taxonomy is not None and (not isinstance(taxonomy, str) or not taxonomy.strip()):
            raise ValueError("taxonomy must be a non-empty string")
        self.taxonomy = taxonomy
        self.anomaly_policy = anomaly_policy
        self._suspects: dict[tuple[str, str, frozenset[str]], tuple[Fact, ...]] = {}
        self._facts: dict[tuple[str, str], list[Fact]] = {}
        self._resolved: dict[tuple[str, str, frozenset[str]], tuple[Fact, ...]] = {}
        self._conflicts: dict[tuple[str, str, frozenset[str]], tuple[Fact, ...]] = {}
        all_facts = companyfacts.get("facts", {})
        for taxonomy, concepts in all_facts.items():
            if self.taxonomy is not None and taxonomy != self.taxonomy:
                continue
            for concept, body in concepts.items():
                for unit, items in body.get("units", {}).items():
                    parsed = [f for f in (self._parse(taxonomy, concept, unit, i) for i in items)
                              if f and (as_of is None or f.filed <= as_of)]
                    if parsed:
                        self._facts.setdefault((concept, unit), []).extend(parsed)
        self.forms_seen = {f.form for facts in self._facts.values() for f in facts}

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
        history: dict[tuple[date | None, date], list[Fact]] = {}
        for fact in self._facts.get((concept, unit), []):
            if fact.form not in allowed:
                continue
            key = (fact.start, fact.end)
            history.setdefault(key, []).append(fact)
            current = latest.get(key)
            if current is None or fact.filed > current[0].filed:
                latest[key] = [fact]
            elif fact.filed == current[0].filed:
                current.append(fact)
        # A date does not order two filings submitted on the same day. Neither their accession numbers nor
        # JSON order establishes which conflicting figure is correct. Never fall back to an older value.
        ambiguous = {period for period, rows in history.items() if len({f.taxonomy for f in rows}) > 1}
        best = [min(group, key=lambda f: (f.accession, f.taxonomy, f.form)) for period, group in latest.items()
                if period not in ambiguous and len({(f.taxonomy, f.value) for f in group}) == 1]
        self._conflicts[cache_key] = tuple(f for period, group in latest.items()
            for f in (history[period] if period in ambiguous else group if len({(f.taxonomy, f.value) for f in group}) > 1 else []))
        # A re-reported value that is exactly negated, or off by 10^3/10^6/10^9, and that no earlier filing
        # ever reported, is a likely sign or scale tagging error in one of the two filings. Which one is
        # wrong cannot be decided here, so the period is withheld and both filings stay visible.
        suspects: list[Fact] = []
        if self.anomaly_policy == "withhold":
            kept = []
            for fact in best:
                earlier = [f for f in history[(fact.start, fact.end)] if f.filed < fact.filed]
                odd = [f for f in earlier if restatement_anomaly(fact.value, f.value)]
                if odd and not any(f.value == fact.value for f in earlier):
                    suspects.extend([fact, *odd])
                else:
                    kept.append(fact)
            best = kept
        self._suspects[cache_key] = tuple(suspects)
        resolved = tuple(sorted(best, key=lambda f: (f.end, f.start or f.end)))
        self._resolved[cache_key] = resolved
        return list(resolved)

    def conflicts(self, concept: str, unit: str = "USD", forms: Iterable[str] = PERIODIC_FORMS) -> list[Fact]:
        """Latest same-period conflicts, including their accessions; identical duplicates are not conflicts."""
        forms = frozenset(forms)
        self.facts(concept, unit, forms)
        return list(self._conflicts[(concept, unit, forms)])

    def suspects(self, concept: str, unit: str = "USD", forms: Iterable[str] = PERIODIC_FORMS) -> list[Fact]:
        """Withheld latest values and the earlier filings they contradict by sign or scale."""
        forms = frozenset(forms)
        self.facts(concept, unit, forms)
        return list(self._suspects[(concept, unit, forms)])

    def select(self, concept: str, end: date, start: date | None = None, unit: str = "USD",
               forms: Iterable[str] = PERIODIC_FORMS, tolerance_days: int = 0) -> Selection:
        """Like ``get`` but says why nothing was returned, so coverage loss can be measured by cause."""
        forms = frozenset(forms)
        units = tuple(sorted({u for c, u in self._facts if c == concept}))
        if not units:
            return Selection("missing_concept", reason=f"{concept} is not in this document")
        if unit not in units:
            return Selection("unit_mismatch", reason=f"{concept} is reported in {', '.join(units)}", units_available=units)
        fact = self.get(concept, end, start, unit, forms, tolerance_days)
        if fact is not None:
            return Selection("ok", fact)
        same = lambda f: f.end == end and (f.start == start or (f.start is not None and start is not None
            and abs((f.start - start).days) <= tolerance_days))
        conflict = tuple(f for f in self.conflicts(concept, unit, forms) if same(f))
        if conflict:
            reason = "Multiple taxonomies for requested period; select a taxonomy" if len({f.taxonomy for f in conflict}) > 1 else "Same-day filings disagree"
            return Selection("conflict", reason=reason, alternatives=conflict)
        suspect = tuple(f for f in self.suspects(concept, unit, forms) if same(f))
        if suspect:
            return Selection("suspect_restatement", reason="Latest value differs from an earlier filing by sign or scale",
                             alternatives=suspect)
        if not any(f.form in forms for f in self._facts[(concept, unit)]):
            return Selection("form_filtered", reason="Reported only in forms outside the requested set")
        other = tuple(f for f in self.facts(concept, unit, forms) if f.end == end)
        if other:
            return Selection("period_mismatch", reason="Reported for this end date with a different start", alternatives=other)
        return Selection("no_period", reason="No fact ends on this date")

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
        def unsafe_period(f):
            return f.end == end and (f.start == start or (start is not None and f.start is not None
                and abs((f.start - start).days) <= tolerance_days))
        if any(unsafe_period(f) for f in [*self.conflicts(concept, unit, forms), *self.suspects(concept, unit, forms)]):
            return None
        exact = [f for f in candidates if f.start == start]
        if exact:
            return exact[0]
        nearby = [f for f in candidates if start is not None and f.start is not None
                  and abs((f.start - start).days) <= tolerance_days]
        return nearby[0] if len(nearby) == 1 else None

    def instants_on(self, concept: str, end: date, unit: str = "shares",
                    forms: Iterable[str] | None = None) -> list[Fact]:
        """Instant facts on a date from the most recently filed filing only.

        Every filing that mentions the date repeats the number, so rows from different
        filings are the same quantity and must never be added together.
        """
        allowed = None if forms is None else frozenset(forms)
        rows = [f for f in self._facts.get((concept, unit), [])
                if f.start is None and f.end == end and (allowed is None or f.form in allowed)]
        if not rows:
            return []
        newest = max(f.filed for f in rows)
        accessions = {f.accession for f in rows if f.filed == newest}
        if len(accessions) != 1:
            return []  # two filings on the same day: not ordered, so not summable
        latest = [f for f in rows if f.filed == newest]
        if len({(f.taxonomy, f.value) for f in latest}) != 1:
            return []  # Company Facts cannot establish distinct share-class contexts.
        selected = self.get(concept, end, unit=unit, forms=allowed if allowed is not None else self.forms_seen)
        return [selected] if selected is not None else []
