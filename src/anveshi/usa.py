# Copyright 2026 The Anveshi contributors
# SPDX-License-Identifier: MIT
"""Funds and ETFs of the USA, from the SEC. The SEC permits programs to read this data.

  Usa                gets the list of funds, and the newest public portfolio of one fund
  read_portfolio     reads one portfolio (Form N-PORT, an XML file)

How it gets from a name to a portfolio:

  1. Two files of the SEC give the name, the symbols, the trust and the series ID of each fund.
  2. A trust is a company with one fund or many. The SEC gives a list of all documents of a trust.
  3. Form NPORT-P is a portfolio. The list does not say which fund it is for, so the tool reads the small header file of
     each one until it finds the series ID. It saves what it read, so this is necessary only one time.

A fund publishes a portfolio for each quarter, about two months after the end of the quarter.
"""

import csv
import io
import re

import defusedxml.ElementTree

from anveshi import readers
from anveshi import sources

FILES = "https://www.sec.gov/files"
TICKERS = f"{FILES}/company_tickers_mf.json"
NAMES = (  # The address has the year.
    f"{FILES}/investment/data/other/investment-company-series-class-information"
    "/investment-company-series-class-{year}.csv"
)
DOCUMENTS = "https://www.sec.gov/Archives/edgar/data"
FILINGS = "https://data.sec.gov/submissions"

# N-PORT writes the kind of asset as a code. Codes that are not here are derivatives, loans of some days, or cash.
KINDS = {
    "EC": "equity",
    "EP": "equity",
    "DBT": "debt",
    "LON": "debt",
    "ABS-MBS": "debt",
    "ABS-APCP": "debt",
    "ABS-CBDO": "debt",
    "ABS-O": "debt",
}


class Usa:
    """Gets data of American funds.

    Attributes:
        name: Name of the country, for the user.
        words: What the user can write before the name of a fund, for example "usa: voo".
        months_between: Months from one public portfolio to the next.
        list_file: Where the store saves the list of funds.
    """

    name = "USA"
    words = ("usa", "us")
    months_between = 3
    list_file = "schemes-usa.json"

    def __init__(self, client, store):
        """Prepares the questions.

        Args:
            client: A `sources.WebClient`.
            store: A `core.Store`. It saves which document belongs to which fund.
        """
        self.client = client
        self.store = store
        self.series_file = "documents-usa.json"

    # The list of funds.

    def schemes(self, year=2026):
        """Returns all funds, as a list of `sources.Scheme`.

        Args:
            year: This year. The file with the names has a new address each year.

        Raises:
            sources.RefusedError: The SEC does not answer.
        """
        funds = {}
        for file_year in (year, year - 1):  # The file of this year comes in the course of the year.
            if funds:
                break
            try:
                answer = self.client.request("GET", NAMES.replace("{year}", str(file_year)))
                funds = read_names(answer.content.decode("utf-8-sig", "replace"))
            except sources.RefusedError:  # The next file has the symbols, and they are sufficient to find a fund.
                continue
        for trust, series, _, symbol in self.client.json("GET", TICKERS)["data"]:
            if not symbol:
                continue
            # A new fund is not in the file with the names. Then its symbol is also its name.
            fund = funds.setdefault(
                series, {"name": symbol, "trust": str(trust), "trust_name": "", "series": series, "symbols": []}
            )
            if symbol not in fund["symbols"]:
                fund["symbols"].append(symbol)
        return _with_different_names(funds.values())

    # One portfolio.

    def portfolio(self, scheme, month=""):
        """Returns a portfolio of a fund.

        Args:
            scheme: The fund, from `schemes`.
            month: Month as YYYY-MM. If not given, the newest one.

        Returns:
            The portfolio, or None if there is none for this month.

        Raises:
            sources.RefusedError: The SEC does not answer.
        """
        trust, series = scheme.code.split("/")
        looked_at = ""  # The month that the tool looked for in the saved data.
        for document in self._documents(trust, month):
            if document["date"][:7] != looked_at:
                looked_at = document["date"][:7]
                saved = self.store.find(scheme.name, looked_at)
                if saved is not None and saved.get("country") == self.name:
                    return saved
            if self._series_of(trust, document["number"]) != series:
                continue
            address = f"{self._folder(trust, document['number'])}/primary_doc.xml"
            found = read_portfolio(self.client.request("GET", address).content)
            found["scheme"] = scheme.name
            found["source_url"] = address
            self.store.save(found)
            return found
        return None

    def _documents(self, trust, month):
        """Returns the portfolios that a trust published, newest first. Without a month, those of the last year."""
        answer = self.client.json("GET", f"{FILINGS}/CIK{int(trust):010d}.json")
        recent = answer["filings"]["recent"]
        documents = []
        for form, date, number in zip(recent["form"], recent["reportDate"], recent["accessionNumber"], strict=True):
            if form in ("NPORT-P", "NPORT-P/A") and date.startswith(month):
                documents.append({"date": date, "number": number})
        documents.sort(key=lambda document: document["date"], reverse=True)
        if month or not documents:
            return documents
        newest = documents[0]["date"]
        year_before = f"{int(newest[:4]) - 1}{newest[4:]}"
        return [document for document in documents if document["date"] > year_before]

    def _folder(self, trust, number):
        return f"{DOCUMENTS}/{int(trust)}/{number.replace('-', '')}"

    def _series_of(self, trust, number):
        """Returns the series ID of the fund that a document is for."""
        known = readers.read_json(self.store.root / self.series_file)
        if not isinstance(known, dict):
            known = {}
        if number not in known:
            header = self.client.request("GET", f"{self._folder(trust, number)}/{number}-index-headers.html").text
            found = re.search(r"SERIES-ID(?:>|&gt;)\s*(S\d{9})", header)
            known[number] = ""
            if found:
                known[number] = found[1]
            self.store.write(self.series_file, known)
        return known[number]

    def save_all(self):
        """Does nothing, because the SEC has one file for each fund. Sweden has one file for all funds."""

    def about(self, scheme):
        """Returns what the list of the SEC says about a fund. The SEC does not have the fees in this data."""
        symbols = ", ".join(scheme.symbols) or "none"
        return {"as_of": "", "facts": [["Trust", scheme.amc], ["Symbols", symbols], ["Series ID", scheme.code[-10:]]]}

    def can_read(self, file_name=""):
        """Returns True if the user can give this file. For the USA, the tool gets all the files itself."""
        return False


def read_names(body=""):
    """Reads the SEC's list of funds. Each line is one class of a fund, for example its ETF shares.

    Returns:
        For each series ID: name, trust, trust_name and symbols.

    Raises:
        sources.RefusedError: The file has other columns.
    """
    lines = csv.reader(io.StringIO(body, newline=""))
    columns = {}
    for number, heading in enumerate(next(lines, [])):
        columns[re.sub(r"[^a-z]", "", heading.lower())] = number
    places = []
    for words in (("cik",), ("entityname", "nameofinvestmentcompany"), ("seriesid",), ("seriesname",)):
        found = None
        for name, number in columns.items():
            if found is None and any(word in name for word in words):
                found = number
        places.append(found)
    symbol_place = next((number for name, number in columns.items() if "ticker" in name), None)
    if None in places or symbol_place is None:
        raise sources.RefusedError("the SEC changed its list of funds, and the tool cannot read it")
    funds = {}
    for line in lines:
        if len(line) <= max(*places, symbol_place):
            continue
        trust, trust_name, series, name = [line[place].strip() for place in places]
        if not re.fullmatch(r"S\d{9}", series) or not trust.isdecimal():
            continue
        fund = funds.setdefault(
            series, {"name": name, "trust": trust, "trust_name": trust_name, "series": series, "symbols": []}
        )
        symbol = line[symbol_place].strip()
        if symbol:
            fund["symbols"].append(symbol)
    return funds


def _with_different_names(funds):
    """Returns the funds as schemes. Many trusts have a "Growth Fund", so these names also get the name of the trust."""
    count = {}
    for fund in funds:
        key = readers.plain_key(fund["name"])
        count[key] = count.get(key, 0) + 1
    schemes = []
    used = set()
    for fund in funds:
        name = fund["name"]
        if count[readers.plain_key(name)] > 1:
            name = f"{name} ({fund['trust_name']})"
        if name in used:
            name = f"{name} {fund['series']}"
        used.add(name)
        scheme = sources.Scheme(name, fund["trust_name"])
        scheme.country = Usa.name
        scheme.code = f"{fund['trust']}/{fund['series']}"
        scheme.symbols = fund["symbols"]
        schemes.append(scheme)
    return schemes


def read_portfolio(data=b""):
    """Reads a portfolio from Form N-PORT.

    Args:
        data: The XML file.

    Returns:
        A portfolio with the same fields as `readers.PortfolioSheet.result`. The form does not give an industry.

    Raises:
        sources.RefusedError: The file is not a portfolio.
    """
    try:
        root = defusedxml.ElementTree.fromstring(data)
    except defusedxml.ElementTree.ParseError as e:
        raise sources.RefusedError("the SEC sent a damaged file") from e
    date = _value(root, ".//{*}genInfo/{*}repPdDate")
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", date):
        raise sources.RefusedError("the document of the SEC is not a portfolio")
    holdings = {}
    other = []
    for item in root.iterfind(".//{*}invstOrSec"):
        weight_pct = readers.number(_value(item, "{*}pctVal")) or 0.0
        isin = _isin(item)
        name = _value(item, "{*}title")
        if name in ("", "N/A"):
            name = _value(item, "{*}name")
        kind = _kind(item)
        if not isin or kind == "":
            other.append({"name": name, "kind": _other_kind(item), "weight_pct": round(weight_pct, 6)})
            continue
        if isin in holdings:  # For example, a part that is on loan.
            holdings[isin]["weight_pct"] = round(holdings[isin]["weight_pct"] + weight_pct, 6)
            for field, tag in (("quantity", "balance"), ("value", "valUSD")):
                holdings[isin][field] = (holdings[isin][field] or 0) + (readers.number(_value(item, "{*}" + tag)) or 0)
            continue
        holdings[isin] = {
            "isin": isin,
            "name": name,
            "industry": None,
            "type": kind,
            "quantity": readers.number(_value(item, "{*}balance")),
            "value": readers.number(_value(item, "{*}valUSD")),
            "weight_pct": round(weight_pct, 6),
        }
    if not holdings and not other:
        raise sources.RefusedError("the document of the SEC does not have holdings")
    rows = sorted(holdings.values(), key=lambda holding: holding["weight_pct"], reverse=True)
    total = sum(holding["weight_pct"] for holding in rows)
    return {
        "scheme": _value(root, ".//{*}genInfo/{*}seriesName"),
        "as_of": date,
        "country": Usa.name,
        "source": f"SEC, Form N-PORT, {date}",
        "holdings": rows,
        "other": other,
        "isin_weight_pct": round(total, 4),
        "residual_pct": round(100 - total, 4),
        "warnings": _checks(total, other),
    }


def _value(element, path):
    """Returns the text of an element, or "" if it is not there."""
    found = element.find(path)
    if found is None or not found.text:
        return ""
    return found.text.strip()


def _isin(item):
    """Returns the ISIN of a holding, or "". For an American security, its CUSIP is a part of the ISIN."""
    found = item.find("{*}identifiers/{*}isin")
    if found is not None and readers.is_isin(found.get("value", "")):
        return found.get("value")
    cusip = _value(item, "{*}cusip").upper()
    if _value(item, "{*}invCountry") != "US" or not re.fullmatch(r"\d[A-Z0-9]{8}", cusip) or set(cusip) == {"0"}:
        return ""
    for digit in range(10):
        if readers.has_valid_check_digit(f"US{cusip}{digit}"):
            return f"US{cusip}{digit}"
    return ""


def _kind(item):
    """Returns equity, debt or fund. "" for a derivative, a loan of some days or cash."""
    code = _value(item, "{*}assetCat")
    if code == "STIV":  # A money market fund: this is where a fund keeps its cash.
        return ""
    if _value(item, "{*}issuerCat") in ("RF", "PF"):  # A registered or a private fund.
        return "fund"
    return KINDS.get(code, "")


def _other_kind(item):
    code = _value(item, "{*}assetCat")
    if code in ("STIV", "RA"):
        return "cash"
    if code in KINDS:
        return "unidentified"
    if code.startswith("D"):
        return "derivative"
    return "unidentified"


def _checks(total, other):
    """Returns what the user must know before he uses this portfolio."""
    warnings = []
    if total > 102:
        warnings.append(f"the holdings add up to {total:.1f}%, because the fund uses borrowed money or short positions")
    unknown = sum(abs(row["weight_pct"]) for row in other if row["kind"] == "unidentified")
    if unknown > 1:
        warnings.append(f"{unknown:.2f}% of the fund has no ISIN, so the tool cannot compare it")
    return warnings
