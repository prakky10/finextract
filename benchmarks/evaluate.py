"""Field-level accuracy and coverage against hand-checked gold values. Offline only.

Usage: python benchmarks/evaluate.py [--gold benchmarks/gold] [--baseline benchmarks/baseline.json]
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path

from finextract import FactIndex
from finextract.xbrl.models import half_unit

ROOT = Path(__file__).resolve().parent


def load_gold(folder: Path) -> list[dict]:
    rows = []
    for path in sorted(folder.glob("*.jsonl")):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if line.strip() and not line.startswith("#"):
                row = json.loads(line, parse_float=Decimal)
                missing = {"id", "fixture", "target", "end", "unit", "expected", "evidence"} - row.keys()
                if missing:
                    raise ValueError(f"{path.name}:{number} lacks {sorted(missing)}")
                rows.append(row)
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Gold ids must be unique")
    if not rows:
        raise ValueError("Gold set must not be empty")
    return rows


def extract(index: FactIndex, row: dict) -> Decimal | None:
    end = date.fromisoformat(row["end"])
    start = date.fromisoformat(row["start"]) if row.get("start") else None
    kind, name = row["target"].split(":", 1)
    if kind == "metric":
        from finextract.metrics import METRICS, resolve
        if METRICS[name].unit != row["unit"]:
            raise ValueError("Metric benchmark unit does not match metric definition")
        return getattr(resolve(index, name, end, start).fact, "value", None)
    if kind == "quarter":
        from finextract.periods import fiscal_years, quarters
        concept, label = name.rsplit(":", 1)
        years = [y for y in fiscal_years(index, concept, row["unit"]) if y.end == date.fromisoformat(row["year_end"])]
        if len(years) != 1:
            return None
        q = quarters(index, concept, years[0], row["unit"]).get(label)
        return q.value if q is not None and q.start == start and q.end == end else None
    if kind != "concept":
        raise ValueError(f"Unknown benchmark target kind: {kind}")
    return getattr(index.get(name, end, start, row["unit"]), "value", None)


def outcome(expected: str | None, got: Decimal | None, rounding: str | None) -> str:
    if expected is None:
        return "correct_abstain" if got is None else "false_value"
    if got is None:
        return "missing"
    return "correct" if abs(got - Decimal(str(expected))) <= half_unit(rounding) else "wrong"


def evaluate(rows: list[dict], fixtures: Path) -> dict:
    indexes: dict[tuple[str, str | None], FactIndex] = {}
    counts, groups, details = Counter(), defaultdict(Counter), []
    for row in rows:
        if Path(row["fixture"]).name != row["fixture"]:
            raise ValueError("Fixture must be a file name, not a path")
        key = (row["fixture"], row.get("as_of"))
        if key not in indexes:
            document = json.loads((fixtures / row["fixture"]).read_text(encoding="utf-8"), parse_float=Decimal)
            indexes[key] = FactIndex(document, as_of=date.fromisoformat(row["as_of"]) if row.get("as_of") else None)
        got = extract(indexes[key], row)
        result = outcome(row["expected"], got, row.get("rounding"))
        counts[result] += 1
        groups[row.get("group", "all")][result] += 1
        if result in {"wrong", "false_value", "missing"}:
            details.append({"id": row["id"], "outcome": result, "expected": row["expected"],
                            "got": None if got is None else str(got)})
    return {"summary": summarize(counts), "groups": {g: summarize(c) for g, c in sorted(groups.items())},
            "failures": details}


def summarize(c: Counter) -> dict:
    answerable = c["correct"] + c["wrong"] + c["missing"]
    answered = c["correct"] + c["wrong"]
    ratio = lambda a, b: None if b == 0 else round(a / b, 4)
    return {"fields": sum(c.values()), "correct": c["correct"], "wrong": c["wrong"], "missing": c["missing"],
            "correct_abstain": c["correct_abstain"], "false_value": c["false_value"],
            "coverage": ratio(answered, answerable),            # share of reportable fields that got a value
            "accuracy_when_answered": ratio(c["correct"], answered),
            "field_accuracy": ratio(c["correct"], answerable),  # the single headline number
            "wrong_values": c["wrong"] + c["false_value"]}      # must be 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gold", type=Path, default=ROOT / "gold")
    parser.add_argument("--fixtures", type=Path, default=ROOT / "fixtures")
    parser.add_argument("--baseline", type=Path, default=ROOT / "baseline.json")
    args = parser.parse_args(argv)
    report = evaluate(load_gold(args.gold), args.fixtures)
    print(json.dumps(report, indent=2))
    summary = report["summary"]
    if summary["wrong_values"]:
        print("FAIL: wrong values returned", file=sys.stderr)
        return 1
    if args.baseline.exists():
        floor = json.loads(args.baseline.read_text(encoding="utf-8"))["field_accuracy"]
        if (summary["field_accuracy"] or 0) < floor:
            print(f"FAIL: field accuracy fell below baseline {floor}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
