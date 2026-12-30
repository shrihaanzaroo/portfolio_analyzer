"""Reads a brokerage file and keeps track of where every row ended up.

The regular reader (brokerage_csv) goes first and whatever it recognizes is final. Only the rows it can't
place are sent to the AI (llm_csv), and an AI answer is used only if it matches one of those rows.

Each record is {"name": what the file calls it, "ticker": what it is counted as or None, "status", "detail"}.
"""
import re

import brokerage_csv
import llm_csv

DIRECT, AI_TICKER, STAND_IN, REVIEW = "direct", "ai", "stand-in", "review"


def record(name, ticker, status, detail=""):
    return {"name": name, "ticker": ticker, "status": status, "detail": detail}


def _key(text):
    return re.sub(r"[^a-z0-9]", "", str(text or "").lower())


def _same_number(a, b):
    return a is None or b is None or abs(a - b) < 0.005


def _matches(unclear, answer):
    """The AI's line is this row: a name in common, and no number that disagrees."""
    ours = {_key(unclear["symbol"]), _key(unclear["description"])} - {""}
    theirs = {_key(answer["symbol"]), _key(answer["description"])} - {""}
    return bool(ours & theirs) and _same_number(unclear["quantity"], answer["quantity"]) and _same_number(unclear["value"], answer["value"])


def _direct_records(parsed):
    names = parsed.get("names", {})
    return [record(names.get(t, t), t, DIRECT) for t in [*parsed["shares"], *parsed["value_only"]]]


def _place(result, unclear, answer):
    """Adds one AI-read row to the holdings. Returns its record, or None for cash."""
    ticker = answer["ticker"]
    if answer["outcome"] == "cash":
        # use the file's own numbers, never the AI's
        result["cash"] = round(result["cash"] + (unclear["value"] if unclear["value"] is not None else unclear["quantity"] or 0.0), 2)
        result["notes"].append(f"{unclear['label']} was counted as cash.")
        return None
    if answer["outcome"] == "stand-in":
        fund = {**answer["fund"], "label": unclear["label"], "units": unclear["quantity"], "value": unclear["value"]}
        result["estimated_funds"].append(fund)
        return None  # recorded once its stand-in has a price
    if answer["outcome"] == "ticker":
        if unclear["quantity"]:
            held = result["shares"].get(ticker, 0.0)
            result["shares"][ticker] = round(held + unclear["quantity"], 4)
        else:
            result["value_only"][ticker] = result["value_only"].get(ticker, 0.0) + unclear["value"]
        return record(unclear["label"], ticker, AI_TICKER, "AI matched this ticker — check that it's right")
    return record(unclear["label"], None, REVIEW, answer["reason"])


def read(data, use_ai=True):
    """Returns (parsed, problem). parsed is brokerage_csv.parse's result plus "records" and "estimated_funds"."""
    use_ai = use_ai and llm_csv.available()
    try:
        parsed = brokerage_csv.parse(data)
    except ValueError as e:
        return _read_all_with_ai(data) if use_ai else (None, str(e))

    parsed["records"] = _direct_records(parsed)
    parsed["records"] += [record(parsed["names"].get(t, t), None, REVIEW, "Left out: over the limit on the number of holdings") for t in parsed["trimmed"]]
    parsed["estimated_funds"] = []
    parsed["notes"] = [n for n in parsed["notes"] if not n.startswith("Skipped ")]  # the records say this row by row
    unclear, problem, answers = parsed["unclear"], None, []
    room = brokerage_csv.MAX_POSITIONS - len(parsed["shares"]) - len(parsed["value_only"])

    # in a list of trades a row can be a sale, so unclear ones are left for the reader rather than added up
    if unclear and use_ai and room > 0 and parsed["source"] == "positions export":
        try:
            answers = list(llm_csv.parse(brokerage_csv.rows_to_csv(parsed["headers"], [u["row"] for u in unclear]))["rows"])
        except ValueError as e:
            problem = f"The AI couldn't help with the unclear rows ({e}). Everything else was imported."
    for row in unclear:
        answer = next((a for a in answers if _matches(row, a)), None)
        if answer is None or room <= 0:
            parsed["records"].append(record(row["label"], None, REVIEW, row["reason"]))
            continue
        answers.remove(answer)
        if answer["outcome"] in ("ticker", "stand-in"):
            room -= 1
        placed = _place(parsed, row, answer)
        if placed:
            parsed["records"].append(placed)
    return parsed, problem


def _read_all_with_ai(data):
    """For a layout the regular reader can't read at all, the AI reads the whole file."""
    try:
        parsed = llm_csv.parse(data)
    except ValueError as e:
        return None, f"The AI reader didn't work: {e}"
    parsed["records"] = []
    for row in parsed["rows"]:
        name = row["description"] or row["symbol"] or "Unnamed row"
        if row["outcome"] == "stand-in":
            row["fund"]["label"] = name
        elif row["outcome"] == "ticker" and (row["ticker"] in parsed["shares"] or row["ticker"] in parsed["value_only"]):
            parsed["records"].append(record(name, row["ticker"], AI_TICKER, "AI read this row — check that it's right"))
        elif row["outcome"] == "ticker":
            parsed["records"].append(record(name, None, REVIEW, "Left out: over the limit on the number of holdings"))
        elif row["outcome"] == "review":
            parsed["records"].append(record(name, None, REVIEW, row["reason"]))
    return parsed, None


def replace(records, ticker, new):
    """Swaps the records counted as `ticker` for what they turned into, keeping the file's own names.
    `new` is a list of records; an empty list means the holding needs review."""
    out = []
    for r in records:
        if r["ticker"] != ticker or r["status"] == STAND_IN:
            out.append(r)
        elif new:
            out += [{**n, "name": r["name"]} for n in new]
        else:
            out.append(record(r["name"], None, REVIEW, f"No recent price for {ticker}"))
    return out


def in_use(records, tickers):
    """Stand-ins still in the portfolio being shown."""
    return [r for r in records if r["status"] == STAND_IN and r["ticker"] in tickers]
