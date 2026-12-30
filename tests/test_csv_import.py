"""Where each row of a brokerage file ends up: imported directly, matched by AI, a stand-in, or left for review."""

import json

import pytest

import brokerage_csv
import csv_import
import llm_csv
from test_app import captions, click_analyze, open_app

FILE = """Symbol,Description,Quantity,Current Value
AAPL,APPLE INC,20,"$5,000.00"
MSFT,MICROSOFT CORP,10,"$4,500.00"
,STATE STREET US BOND INDEX TRUST,300,"$4,200.00"
NVDA@,NVIDIA CORP,5,$900.00
912828XX1,US TREASURY NOTE,1000,$990.00
SPAXX,FIDELITY GOVERNMENT MONEY MARKET,500,$500.00
,Total,,"$16,090.00"
"""


def position(symbol, description, kind, qty, value, ticker=None, proxy=None, unit_price=None):
    return {"raw_symbol": symbol, "description": description, "kind": kind, "ticker": ticker, "proxy_ticker": proxy,
            "quantity": qty, "market_value": value, "unit_price": unit_price, "note": None}


BOND = position("", "STATE STREET US BOND INDEX TRUST", "no_ticker_fund", 300, 4200, proxy="BND")
NVDA = position("NVDA@", "NVIDIA CORP", "stock", 5, 900, ticker="NVDA")
NOTE = position("912828XX1", "US TREASURY NOTE", "other", 1000, 990)


@pytest.fixture
def ai(monkeypatch):
    """A fake AI: set .positions to its answer; .seen holds the text it was sent."""

    class AI:
        positions = [BOND, NVDA, NOTE]
        seen = []

    fake = AI()
    fake.seen = []

    def ask(messages, cfg):
        fake.seen.append(messages[-1]["content"])
        return json.loads(json.dumps({"positions": fake.positions, "notes": []})), cfg["model"]

    monkeypatch.setattr(llm_csv, "available", lambda: True)
    monkeypatch.setattr(llm_csv, "_ask", ask)
    return fake


def by_name(parsed):
    return {r["name"]: (r["status"], r["ticker"]) for r in parsed["records"]}


def test_fund_without_a_ticker_is_not_cash():
    parsed = brokerage_csv.parse(FILE)
    assert parsed["cash"] == 500.0
    assert [u["label"] for u in parsed["unclear"]] == ["STATE STREET US BOND INDEX TRUST", "NVIDIA CORP", "US TREASURY NOTE"]


def test_fund_without_a_ticker_or_value_is_not_lost():
    parsed = brokerage_csv.parse("Symbol,Description,Quantity\nAAPL,APPLE,20\n,PLAN BOND TRUST,300\n")
    assert [u["label"] for u in parsed["unclear"]] == ["PLAN BOND TRUST"]


def test_without_ai_unclear_rows_need_review():
    parsed, problem = csv_import.read(FILE)
    assert problem is None
    assert parsed["shares"] == {"AAPL": 20.0, "MSFT": 10.0}
    assert by_name(parsed)["STATE STREET US BOND INDEX TRUST"] == ("review", None)


def test_ai_sees_only_the_unclear_rows(ai):
    csv_import.read(FILE)
    assert "STATE STREET" in ai.seen[0] and "912828XX1" in ai.seen[0]
    assert "AAPL" not in ai.seen[0] and "SPAXX" not in ai.seen[0]


def test_ai_is_not_called_when_every_row_is_clear(ai):
    csv_import.read("Symbol,Quantity\nAAPL,20\n")
    assert ai.seen == []


def test_ai_results_are_added_to_the_regular_ones(ai):
    parsed, _ = csv_import.read(FILE)
    assert parsed["shares"] == {"AAPL": 20.0, "MSFT": 10.0, "NVDA": 5.0}
    assert parsed["cash"] == 500.0
    [fund] = parsed["estimated_funds"]
    assert (fund["label"], fund["ticker"], fund["value"]) == ("STATE STREET US BOND INDEX TRUST", "BND", 4200.0)
    assert by_name(parsed) == {
        "APPLE INC": ("direct", "AAPL"), "MICROSOFT CORP": ("direct", "MSFT"),
        "NVIDIA CORP": ("ai", "NVDA"), "US TREASURY NOTE": ("review", None),
    }


def test_ai_cannot_add_change_or_repeat_holdings(ai):
    """Made-up rows, rows it wasn't asked about and wrong numbers never reach the portfolio."""
    ai.positions = [position("TSLA", "TESLA", "stock", 5, 900, ticker="TSLA"), position("AAPL", "APPLE INC", "stock", 5, 900, ticker="AAPL"),
                    NVDA, NVDA, {**BOND, "quantity": 5}]
    parsed, _ = csv_import.read(FILE)
    assert parsed["shares"] == {"AAPL": 20.0, "MSFT": 10.0, "NVDA": 5.0}
    assert parsed["estimated_funds"] == []
    assert by_name(parsed)["STATE STREET US BOND INDEX TRUST"] == ("review", None)


def test_unclear_trades_are_left_for_review(ai):
    """A sale the AI matched must not be added as if it were a purchase."""
    parsed, _ = csv_import.read("Action,Symbol,Quantity\nBuy,AAPL,10\nSell,NVDA@,5\n")
    assert ai.seen == [] and parsed["shares"] == {"AAPL": 10.0}
    assert by_name(parsed)["NVDA@"] == ("review", None)


def test_ai_failure_keeps_the_regular_holdings(ai, monkeypatch):
    def broken(messages, cfg):
        raise ValueError("busy")

    monkeypatch.setattr(llm_csv, "_ask", broken)
    parsed, problem = csv_import.read(FILE)
    assert parsed["shares"] == {"AAPL": 20.0, "MSFT": 10.0}
    assert "busy" in problem
    assert sum(r["status"] == "review" for r in parsed["records"]) == 3


def test_ai_reads_the_whole_file_when_the_layout_is_unknown(ai):
    ai.positions = [position("Apple", "", "stock", None, 100, ticker="AAPL")]
    parsed, _ = csv_import.read("Name,Amount\nApple,100\n")
    assert parsed["value_only"] == {"AAPL": 100.0}
    assert by_name(parsed) == {"Apple": ("ai", "AAPL")}


def test_unpriced_holding_keeps_its_file_name():
    records = [csv_import.record("OLD PLAN FUND", "OLDX", "direct")]
    swapped = csv_import.replace(records, "OLDX", [csv_import.record("OLDX", "BND", "stand-in", "About $5")])
    assert (swapped[0]["name"], swapped[0]["ticker"]) == ("OLD PLAN FUND", "BND")
    assert csv_import.replace(records, "OLDX", [])[0]["status"] == "review"


@pytest.mark.slow
def test_page_from_upload_to_results(ai):
    at = open_app()
    at.file_uploader[0].upload("sample.csv", FILE.encode(), "text/csv")
    at.run()
    assert not at.exception
    md = [m.value for m in at.markdown]
    for heading in ("**Imported directly (2)**", "**Ticker matched by AI (1)**", "**Using a stand-in (1)**", "**Needs review (1)**"):
        assert heading in md
    stand_in = next(d.value for d in at.dataframe if "Stand-in" in d.value.columns)
    assert stand_in.iloc[0][["In your file", "Stand-in"]].tolist() == ["STATE STREET US BOND INDEX TRUST", "BND"]
    click_analyze(at)
    assert not at.exception
    assert any(m.value.startswith("### Your 4 holdings act like about ") for m in at.markdown)
    assert "Stand-ins used: STATE STREET US BOND INDEX TRUST → BND." in captions(at)
    assert {"↑ Went up", "↓ Went down", "= About the same"} <= set(captions(at))


@pytest.mark.slow
def test_typed_ticker_without_prices_gets_a_stand_in(ai, monkeypatch):
    monkeypatch.setattr(llm_csv, "estimate_funds", lambda items: [
        {"label": i["label"], "ticker": "BND", "units": i["units"], "value": None, "unit_price": 20.0, "why": ""} for i in items])
    at = click_analyze(open_app(["AAPL", "GONEX"]))
    assert not at.exception
    assert "Stand-ins used: GONEX → BND." in captions(at)
