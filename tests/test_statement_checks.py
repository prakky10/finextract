from datetime import date
from decimal import Decimal

from finextract import Candidate

END = date(2025, 12, 31)


def test_statement_checks():
    from finextract.statement_checks import run_statement_checks
    def c(concept, value, start=None, end=END):
        return Candidate(source="instance", cik="1", accession="a", concept=concept, taxonomy="us-gaap", unit="USD",
                         value=Decimal(value), start=start, end=end, dimensions=(), entity="1", decimals="0")
    s, prior = date(2025, 1, 1), date(2024, 12, 31)
    rows = [c("Assets", 100), c("LiabilitiesAndStockholdersEquity", 100), c("Liabilities", 60),
            c("StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest", 40),
            c("CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents", 30),
            c("CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents", 20, end=prior),
            c("CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalentsPeriodIncreaseDecreaseIncludingExchangeRateEffect", 10, s),
            c("NetCashProvidedByUsedInOperatingActivities", 25, s), c("NetCashProvidedByUsedInInvestingActivities", -9, s),
            c("NetCashProvidedByUsedInFinancingActivities", -6, s)]
    r = run_statement_checks(rows)
    assert {k[0]: v.status for k, v in r.items()} == {"balance_sheet_balances": "passed", "liabilities_and_equity": "passed",
                                                     "cash_flow_sums": "passed", "cash_rollforward": "passed"}
    rows[2] = c("Liabilities", 70)
    assert run_statement_checks(rows)[("liabilities_and_equity", None, END)].status == "skipped"  # temp equity untagged: cannot call it wrong
    full = rows + [c("TemporaryEquityCarryingAmountAttributableToParent", 0), c("RedeemableNoncontrollingInterestEquityCarryingAmount", 0)]
    assert run_statement_checks(full)[("liabilities_and_equity", None, END)].status == "failed"
    parent_only = [x for x in rows if "IncludingPortion" not in x.concept] + [c("StockholdersEquity", 25), c("MinorityInterest", 5)]
    assert run_statement_checks(parent_only)[("liabilities_and_equity", None, END)].status == "passed"  # 70 + 25 + 5
    rows = [x for x in rows if x.concept != "Liabilities"]
    assert run_statement_checks(rows)[("liabilities_and_equity", None, END)].status == "skipped"  # missing is not zero


def test_statement_checks_refuse_mixed_filings():
    from finextract.statement_checks import run_statement_checks
    import pytest
    from dataclasses import replace
    a = Candidate(source="instance", cik="1", accession="a", concept="Assets",taxonomy="us-gaap",unit="USD",value=Decimal(100),start=None,end=END,dimensions=(),entity="1")
    with pytest.raises(ValueError, match="one filing"):
        run_statement_checks([a,replace(a,accession="b")])
