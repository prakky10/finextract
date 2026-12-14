import importlib.util
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "benchmarks"


def load_runner():
    spec = importlib.util.spec_from_file_location("evaluate", ROOT / "evaluate.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_outcomes():
    runner = load_runner()
    assert runner.outcome("100", Decimal(140), "-2") == "correct"  # gold keyed in hundreds: +/-50
    assert runner.outcome("100", Decimal(160), "-2") == "wrong"
    assert runner.outcome("100", Decimal(100), None) == "correct"
    assert runner.outcome("1", None, None) == "missing"
    assert runner.outcome(None, None, None) == "correct_abstain"
    assert runner.outcome(None, Decimal(1), None) == "false_value"


def test_synthetic_gold_rows():
    runner = load_runner()
    rows = [r for r in runner.load_gold(ROOT / "gold") if r["id"] in
            {"syn-assets-fy2025", "syn-revenue-fy2025", "syn-goodwill-not-reported"}]
    summary = runner.evaluate(rows, ROOT / "fixtures")["summary"]
    assert (summary["correct"], summary["correct_abstain"], summary["wrong_values"]) == (2, 1, 0)
    assert summary["field_accuracy"] == 1.0 and summary["coverage"] == 1.0


def test_whole_gold_set_returns_no_wrong_value():
    runner = load_runner()
    report = runner.evaluate(runner.load_gold(ROOT / "gold"), ROOT / "fixtures")
    assert report["summary"]["wrong_values"] == 0, report["failures"]


def test_empty_gold_fails(tmp_path):
    import pytest
    with pytest.raises(ValueError, match="empty"):
        load_runner().load_gold(tmp_path)
