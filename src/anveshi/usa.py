# Copyright 2026 The Anveshi contributors
# SPDX-License-Identifier: MIT
"""Funds and ETFs of the USA, from the SEC. The SEC permits programs to read this data.

  Usa                gets the list of funds, and the newest public portfolio of one fund
  read_index         reads the index of all documents of a quarter
  read_portfolio     reads one portfolio (Form N-PORT, an XML file)

How it gets from a name to a portfolio:

  1. Two files of the SEC give the name, the symbols, the trust and the series ID of each fund.
  2. A trust is a company with one fund or many. For each quarter, the SEC has an index of all documents.
  3. Form NPORT-P is a portfolio. The index does not say which fund it is for, so the tool reads the small header file
     of each one until it finds the series ID. It saves what it read, so this is necessary only one time.

The SEC asks each program to send a contact email address: see `sources.EmailNeededError`.

A fund publishes a portfolio for each quarter, about two months after the end of the quarter.
"""

import csv
import datetime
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
INDEX = "https://www.sec.gov/Archives/edgar/full-index"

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
        needs_email: True if the source wants the email address of the user.
        list_file: Where the store saves the list of funds.
    """

    name = "USA"
    words = ("usa", "us")
    months_between = 3
    needs_email = True
    list_file = "schemes-usa.json"

    def __init__(self, client, store, today=None):
        """Prepares the questions.

        Args:
            client: A `sources.WebClient`.
            store: A `core.Store`. It saves which document belongs to which fund.
            today: The date of the question.
        """
        self.client = client
        self.store = store
        self.today = today or datetime.date.today()
        self.header_file = "headers-usa.json"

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
        trust = str(int(trust))  # The list of funds can have 0000036405, and the index has 36405.
        for quarter in self._quarters(month):
            for number in self._documents(quarter).get(trust, []):
                document = self._header(trust, number)
                if document["series"] != series or not document["date"].startswith(month):
                    continue
                saved = self.store.find(scheme.name, document["date"][:7])
                if saved is not None and saved.get("country") == self.name:
                    return saved
                address = f"{self._folder(trust, number)}/primary_doc.xml"
                found = read_portfolio(self.client.request("GET", address).content)
                found["scheme"] = scheme.name
                found["source_url"] = address
                self.store.save(found)
                return found
        return None

    def _quarters(self, month):
        """Returns the quarters in which a portfolio can be published, newest first, for example 2026Q4.

        A portfolio comes about two months after its date. Without a month, these are this quarter and the two before.
        """
        year, number = self.today.year, self.today.month
        if month:
            year, number = int(month[:4]), int(month[5:]) + 3
        now = (self.today.year * 12 + self.today.month - 1) // 3
        last = (year * 12 + number - 1) // 3
        quarters = []
        for quarter in (last, last - 1, last - 2):
            if quarter <= now:
                quarters.append(f"{quarter // 4}Q{quarter % 4 + 1}")
        return quarters

    def _documents(self, quarter):
        """Returns the portfolios that all trusts published in a quarter: {trust: [number, ...]}, newest first.

        The SEC has one index of all documents for each quarter. It is a large file, so the tool saves the lines about
        portfolios. The index of this quarter changes each day, and the tool gets it again after a week.
        """
        file = f"documents-usa-{quarter}.json"
        saved = readers.read_json(self.store.root / file)
        year, number = quarter.split("Q")
        if isinstance(saved, dict):
            is_complete = _quarter_of(saved["date"]) != quarter
            is_new = saved["date"] >= (self.today - datetime.timedelta(days=7)).isoformat()
            if is_complete or is_new:
                return saved["trusts"]
        try:
            body = self.client.request("GET", f"{INDEX}/{year}/QTR{number}/master.idx").content
        except sources.RefusedError as e:
            if "404" in str(e):  # On the first days of a quarter there is no index yet.
                return {}
            raise
        trusts = read_index(body.decode("latin-1"))
        self.store.write(file, {"date": self.today.isoformat(), "trusts": trusts})
        return trusts

    def _folder(self, trust, number):
        return f"{DOCUMENTS}/{int(trust)}/{number.replace('-', '')}"

    def _header(self, trust, number):
        """Returns which fund a document is for, and the date of its portfolio: {"series": ..., "date": YYYY-MM-DD}."""
        known = readers.read_json(self.store.root / self.header_file)
        if not isinstance(known, dict):
            known = {}
        if number not in known:
            text = self.client.request("GET", f"{self._folder(trust, number)}/{number}-index-headers.html").text
            series = re.search(r"SERIES-ID(?:>|&gt;)\s*(S\d{9})", text)
            date = re.search(r"PERIOD(?:>|&gt;)\s*(\d{4})(\d\d)(\d\d)", text)
            known[number] = {"series": "", "date": ""}
            if series and date:
                known[number] = {"series": series[1], "date": "-".join(date.groups())}
            self.store.write(self.header_file, known)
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


def _quarter_of(date):
    return f"{date[:4]}Q{(int(date[5:7]) + 2) // 3}"


def read_index(body=""):
    """Reads the index of all documents of a quarter.

    Each line is: trust|name|form|date|edgar/data/36405/0001-26-000001.txt

    Returns:
        The portfolios of each trust, newest first: {"36405": ["0001-26-000001", ...]}. Corrected portfolios (NPORT-P/A)
        are not in it, because a correction of an old portfolio can come after a new one.
    """
    found = {}
    for line in body.splitlines():
        parts = line.split("|")
        if len(parts) == 5 and parts[2] == "NPORT-P":
            number = parts[4].rsplit("/", 1)[-1].removesuffix(".txt")
            found.setdefault(parts[0], []).append((parts[3], number))
    trusts = {}
    for trust, documents in found.items():
        trusts[trust] = [number for _, number in sorted(documents, reverse=True)]
    return trusts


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
