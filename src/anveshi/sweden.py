# Copyright 2026 The Anveshi contributors
# SPDX-License-Identifier: MIT
"""Funds of Sweden, from Finansinspektionen (FI), the authority for financial markets.

FI publishes one zip file for each quarter, about two months after the quarter. It has one XML file for each fund. This
data is free to use, if you name FI and the date.

  Sweden             gets the zip file, and reads one fund in it
  read_portfolio     reads the holdings in one XML file
  read_facts         reads the fees, the size and the risk in the same file

The tool saves the zip file, so it gets it only one time for each quarter. FI does not publish special funds
("specialfonder"), or funds that are registered in Ireland or Luxembourg, such as most ETFs.
"""

import collections
import html
import io
import re
import urllib.parse
import zipfile

import defusedxml.ElementTree

from anveshi import readers
from anveshi import sources

PAGE = "https://www.fi.se/sv/vara-register/fondinnehav/fondinnehav-per-kvartal/"

# FI uses the first two digits of an international standard for the industry of a company.
SECTORS = {
    "10": "Energy",
    "15": "Materials",
    "20": "Industrials",
    "25": "Consumer goods and services",
    "30": "Daily goods",
    "35": "Health care",
    "40": "Financials",
    "45": "Information technology",
    "50": "Communication",
    "55": "Utilities",
    "60": "Real estate",
}


class Sweden:
    """Gets data of Swedish funds. It has the same methods as `usa.Usa`."""

    name = "Sweden"
    words = ("sweden", "se")
    months_between = 3
    needs_email = False
    list_file = "schemes-sweden.json"

    def __init__(self, client, store):
        """Prepares the questions.

        Args:
            client: A `sources.WebClient`.
            store: A `core.Store`. It saves the zip files.
        """
        self.client = client
        self.store = store
        self.sector_file = "sectors-sweden.json"

    # The files of FI.

    def can_read(self, file_name=""):
        """Returns True if a file has the name that FI gives to its zip files."""
        return re.search(r"fondinnehav.*20\d\dQ[1-4].*\.zip$", file_name, re.I) is not None

    def import_file(self, file_name="", data=b""):
        """Saves a zip file that the user downloaded.

        Returns:
            The funds in it, in the same form as `core.Anveshi.import_bytes`.

        Raises:
            readers.ParseError: The file does not have Swedish funds.
        """
        funds = read_list(data)
        if not funds:
            raise readers.ParseError(f"{file_name} does not have the holdings of Swedish funds")
        quarter = re.search(r"20\d\dQ[1-4]", file_name, re.I)[0].upper()
        self.store.write_bytes(f"sweden-{quarter}.zip", data)
        year, number = quarter.split("Q")
        months = {"1": "03-31", "2": "06-30", "3": "09-30", "4": "12-31"}
        saved = []
        for fund in funds:
            saved.append({"scheme": fund.name, "as_of": f"{year}-{months[number]}", "holdings": None, "warnings": []})
        return saved

    def _addresses(self):
        """Returns the address of the zip file for each quarter, for example {"2026Q3": "https://..."}."""
        page = self.client.request("GET", PAGE)
        found = {}
        for link in re.findall(r'href="([^"]+\.zip)"', page.text):
            link = html.unescape(link)
            quarter = re.search(r"20\d\dQ[1-4]", link)
            if quarter:
                found.setdefault(quarter[0], urllib.parse.urljoin(page.url, link.replace(" ", "%20")))
        if not found:
            raise sources.RefusedError("FI changed its page, and the tool cannot find the files")
        return found

    def _zip(self, quarter):
        """Returns the zip file of a quarter, or None if FI does not have it."""
        file = self.store.root / f"sweden-{quarter}.zip"
        if not file.exists():
            address = self._addresses().get(quarter)
            if address is None:
                return None
            data = self.client.request("GET", address).content
            if not data.startswith(b"PK"):
                raise sources.RefusedError("FI did not send a zip file")
            self.store.write_bytes(file.name, data)
        return file.read_bytes()

    def _saved_quarters(self):
        """Returns the quarters that are saved here, newest first."""
        return sorted((file.name[7:13] for file in self.store.root.glob("sweden-20??Q?.zip")), reverse=True)

    # The list of funds.

    def schemes(self, year=2026):
        """Returns all funds of the newest quarter, as a list of `sources.Scheme`.

        Args:
            year: Not used here. Other countries need it.

        Raises:
            sources.RefusedError: FI does not answer, and there is no saved file.
        """
        try:
            newest = max(self._addresses())
            data = self._zip(newest)
        except sources.RefusedError:
            if not self._saved_quarters():
                raise
            data = self._zip(self._saved_quarters()[0])
        self.store.write(self.sector_file, read_sectors(data))
        return read_list(data)

    def sectors(self):
        """Returns the sector of each security in the funds: {ISIN: sector}. Empty if the tool does not have it."""
        saved = readers.read_json(self.store.root / self.sector_file)
        if isinstance(saved, dict):
            return saved
        return {}

    # One fund.

    def portfolio(self, scheme, month=""):
        """Returns a portfolio of a fund.

        Args:
            scheme: The fund, from `schemes`.
            month: Month as YYYY-MM. If not given, the newest one.

        Returns:
            The portfolio, or None if there is none for this month.
        """
        root = self._read(scheme, month)
        if root is None:
            return None
        found = read_portfolio(root)
        if found is None:
            return None
        found["scheme"] = scheme.name
        found["source_url"] = PAGE
        self.store.save(found)
        return found

    def save_all(self):
        """Saves the portfolios of all funds in the two newest zip files that are here. It does not download a file."""
        for quarter in self._saved_quarters()[:2]:
            data = self._zip(quarter)
            marker = f"sweden-{quarter}-all.json"  # It says that this file was read.
            if readers.read_json(self.store.root / marker) == {"bytes": len(data)}:
                continue
            for root in _files(data):
                found = read_portfolio(root)
                found["source_url"] = PAGE
                self.store.save(found)
            self.store.write(marker, {"bytes": len(data)})

    def about(self, scheme):
        """Returns the fee, the size, the benchmark and the risk of a fund."""
        return read_facts(self._read(scheme, ""))

    def _read(self, scheme, month):
        """Returns the XML data of a fund, or None if it is not there."""
        if month:
            year, number = month.split("-")
            if int(number) % 3 != 0:
                return None
            quarter = f"{year}Q{int(number) // 3}"
        else:
            quarter = self._saved_quarters()[0]  # `schemes` got the newest one.
        data = self._zip(quarter)
        if data is None:
            return None
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            for name in archive.namelist():
                if f"_{scheme.code}_VPFO_" in name:
                    return _parse(archive.read(name))
        return None


# -----------------------------------------------------------------------------
# Reading
# -----------------------------------------------------------------------------


def _parse(data):
    try:
        return defusedxml.ElementTree.fromstring(data)
    except defusedxml.ElementTree.ParseError as e:
        raise readers.ParseError("a file of FI is damaged") from e


def _value(element, name):
    """Returns the text in an element, or "" if it is not there."""
    return (element.findtext(f"{{*}}{name}") or "").strip()


def _number(element, name):
    return readers.number(_value(element, name)) or 0.0


def _files(data):
    """Gives the XML data of each fund in a zip file. Leaves out funds that are closed or not open yet."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as e:
        raise readers.ParseError("the file is not a zip file") from e
    with archive:
        for name in archive.namelist():
            if not name.lower().endswith(".xml"):
                continue
            root = _parse(archive.read(name))
            fund = root.find("{*}Fondinformation")
            if fund is not None and _number(fund, "Fondförmögenhet") > 0:
                yield root


def read_list(data=b""):
    """Returns the funds in a zip file of FI."""
    schemes = []
    for root in _files(data):
        fund = root.find("{*}Fondinformation")
        house = root.findtext("{*}Bolagsinformation/{*}Fondbolag_namn") or ""
        scheme = sources.Scheme(_value(fund, "Fond_namn"), house.strip())
        scheme.country = Sweden.name
        scheme.code = _value(fund, "Fond_institutnummer")
        isin = _value(fund, "Fond_ISIN-kod")
        if isin:
            scheme.isins = [isin]
        schemes.append(scheme)
    return schemes


def read_sectors(data=b""):
    """Returns the sector of each security in a zip file. If funds do not agree, the most frequent one counts."""
    votes = collections.defaultdict(collections.Counter)
    for root in _files(data):
        for item in root.iterfind(".//{*}FinansielltInstrument"):
            sector = _sector(item)
            if sector:
                votes[_value(item, "ISIN-kod_instrument")][sector] += 1
    return {isin: votes[isin].most_common(1)[0][0] for isin in votes}


def _sector(item):
    return SECTORS.get(item.findtext("{*}Bransch/{*}Branschkod_instrument") or "")


def read_portfolio(root):
    """Reads the holdings of a fund.

    Args:
        root: The XML data of the fund.

    Returns:
        A portfolio with the same fields as `readers.PortfolioSheet.result`, or None if the fund is closed.
    """
    fund = root.find("{*}Fondinformation")
    size = _number(fund, "Fondförmögenhet")
    if size <= 0:
        return None
    holdings = {}
    other = [{"name": "Cash", "kind": "cash", "weight_pct": round(100 * _number(fund, "Likvida_medel") / size, 6)}]
    for item in root.iterfind(".//{*}FinansielltInstrument"):
        name = _value(item, "Instrumentnamn")
        isin = _value(item, "ISIN-kod_instrument").upper()
        group = _value(item, "Tillgångsslag_enligt_LVF_5_kap")
        value = _number(item, "Marknadsvärde_instrument")
        weight_pct = 100 * value / size  # FI rounds its percentages to two decimals.
        kind = "unidentified"
        if group.startswith("Derivat"):
            kind = "derivative"
        if kind == "derivative" or not readers.is_isin(isin):
            other.append({"name": name, "kind": kind, "weight_pct": round(weight_pct, 6)})
            continue
        quantity = _number(item, "Antal") or _number(item, "Nominellt_belopp")
        if isin in holdings:  # For example, a part that is on loan.
            holdings[isin]["quantity"] += quantity
            holdings[isin]["value"] += value
            holdings[isin]["weight_pct"] = round(holdings[isin]["weight_pct"] + weight_pct, 6)
            continue
        holdings[isin] = {
            "isin": isin,
            "name": name,
            "industry": _sector(item),
            "type": _kind(item, group),
            "quantity": quantity,
            "value": value,
            "weight_pct": round(weight_pct, 6),
        }
    rows = sorted(holdings.values(), key=lambda holding: holding["weight_pct"], reverse=True)
    total = sum(holding["weight_pct"] for holding in rows)
    return {
        "scheme": _value(fund, "Fond_namn"),
        "as_of": root.findtext("{*}Rapportinformation/{*}Kvartalsslut"),
        "country": Sweden.name,
        "source": f"Finansinspektionen (FI), {root.findtext('{*}Rapportinformation/{*}Kvartalsslut')}",
        "holdings": rows,
        "other": other,
        "isin_weight_pct": round(total, 4),
        "residual_pct": round(100 - total, 4),
        "warnings": _checks(total, other),
    }


def _kind(item, group):
    """Returns equity, debt or fund. A bond has a nominal amount, and a share has a number of shares."""
    if group == "Fondandel":
        return "fund"
    if group == "Penningmarknadsinstrument" or _value(item, "Nominellt_belopp"):
        return "debt"
    return "equity"


def _checks(total, other):
    warnings = []
    if total > 102:
        warnings.append(f"the holdings add up to {total:.1f}%, because the fund uses borrowed money or derivatives")
    unknown = sum(abs(row["weight_pct"]) for row in other if row["kind"] == "unidentified")
    if unknown > 1:
        warnings.append(f"{unknown:.2f}% of the fund has no ISIN, so the tool cannot compare it")
    return warnings


def read_facts(root):
    """Reads what FI publishes about a fund, other than its holdings.

    Returns:
        A dict with as_of and facts: a name and a value for each fact.
    """
    fund = root.find("{*}Fondinformation")
    facts = [["Fund house", (root.findtext("{*}Bolagsinformation/{*}Fondbolag_namn") or "").strip()]]
    facts.append(["ISIN", _value(fund, "Fond_ISIN-kod") or "one for each class"])
    facts.append(["Fund size", f"SEK {_number(fund, 'Fondförmögenhet') / 1_000_000:,.0f} million"])
    for item in fund.iterfind("{*}Förvaltningsavgift/{*}MedAndelsklasser/{*}Förvaltningsavgift"):
        facts.append([f"Fee, {_value(item, 'Andelsklass_namn')}", _fee(item)])
    for item in fund.iterfind("{*}Förvaltningsavgift/{*}UtanAndelsklasser"):
        facts.append(["Fee", _fee(item)])
    for item in fund.iterfind("{*}Jämförelseindex/{*}Jämförelseindex"):
        facts.append(["Benchmark", (item.text or "").strip()])
    for label, name in (("Active risk", "Aktiv_risk"), ("Risk, 24 months", "Standardavvikelse_24_månader")):
        if _value(fund, name):
            facts.append([label, f"{_value(fund, name)}%"])
    return {"as_of": root.findtext("{*}Rapportinformation/{*}Kvartalsslut"), "facts": facts}


def _fee(item):
    """Returns the fee of a fund, or of one class of it."""
    fixed = (item.findtext(".//{*}Förvaltningsavgift_fast") or "").strip()
    text = "not given"
    if fixed:
        text = f"{fixed}% each year"
    if item.find(".//{*}Förvaltningsavgift_Prestationsbaserad") is not None:
        text += ", and a part of the profit"
    return text
