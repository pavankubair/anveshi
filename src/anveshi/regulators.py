# Copyright 2026 The Anveshi contributors
# SPDX-License-Identifier: MIT
"""Gets funds of countries other than India. There, one authority publishes the holdings of all funds.

  Regulator          base class: what each authority must be able to do
  FiRegulator        Sweden: Finansinspektionen (FI)
  SecRegulator       the USA: Securities and Exchange Commission (SEC)
  PortfolioBuilder   puts the holdings of a fund in the form that all other files of the tool use

How to add a country:

  1. Make sure that its authority permits programs to read the data. Read its terms and its robots.txt.
  2. Write a subclass of `Regulator`. `FiRegulator` is an example of one file with all funds, and `SecRegulator` is an
     example of one file for each fund.
  3. Add the class to `REGULATORS`, and a made-up file to the tests.

India is in `sources.py`, because there each fund house publishes its own files.
"""

import collections
import csv
import datetime
import html
import io
import re
import urllib.parse
import zipfile

import defusedxml.ElementTree

from anveshi import readers
from anveshi import sources


class Regulator:
    """Gets data of the funds of one country.

    Attributes:
        name: Name of the country, for the user.
        words: What the user can write before the name of a fund, for example "usa: voo".
        months_between: Months from one public portfolio to the next.
        needs_email: True if the authority wants the email address of the user.
        has_sectors: True if the files give the industry of each company.
        list_file: Where the store saves the list of funds.
    """

    def __init__(self, client, store, today=None):
        """Prepares the questions.

        Args:
            client: A `sources.WebClient`.
            store: A `core.Store`. It saves the files, so the tool gets each one only one time.
            today: The date of the question.
        """
        self.client = client
        self.store = store
        self.today = today or datetime.date.today()
        self.name = ""
        self.words = ()
        self.months_between = 3
        self.needs_email = False
        self.has_sectors = False
        self.list_file = ""

    # Each authority needs these three.

    def schemes(self, year=2026):
        """Returns all funds, as a list of `sources.Scheme`.

        Args:
            year: This year. Some addresses have it.

        Raises:
            sources.RefusedError: The authority does not answer, and there is no saved file.
        """
        raise NotImplementedError

    def portfolio(self, scheme, month=""):
        """Returns a portfolio of a fund, and saves it.

        Args:
            scheme: The fund, from `schemes`.
            month: Month as YYYY-MM. If not given, the newest one.

        Returns:
            The portfolio, or None if there is none for this month.

        Raises:
            sources.RefusedError: The authority does not answer.
        """
        raise NotImplementedError

    def about(self, scheme):
        """Returns other facts about a fund, as a dict with as_of and facts: a name and a value for each fact."""
        raise NotImplementedError

    # Only an authority that has one file for all funds needs these.

    def save_all(self):
        """Saves the portfolios of all funds in the files that are here. It does not download a file."""

    def can_read(self, file_name=""):
        """Returns True if this is the name of a file that the user can get from the authority."""
        del file_name
        return False

    def import_file(self, file_name="", data=b""):
        """Saves a file that the user downloaded.

        Returns:
            The funds in it, in the same form as `core.Anveshi.import_bytes`.

        Raises:
            readers.ParseError: The file does not have funds of this country.
        """
        raise NotImplementedError

    def sectors(self):
        """Returns the industry of each security in the funds: {ISIN: industry}. Empty if the tool does not have it."""
        return {}


class PortfolioBuilder:
    """Collects the holdings of one fund.

    Attributes:
        holdings: The holdings with an ISIN: {ISIN: holding}.
        other: Cash, derivatives, and what has no ISIN.
    """

    def __init__(self, reason=""):
        """Starts without holdings.

        Args:
            reason: Why the holdings of a fund in this country can add up to more than 100%, for the warning.
        """
        self.reason = reason
        self.holdings = {}
        self.other = []

    def add(self, isin="", name="", industry=None, kind="equity", quantity=None, value=None, weight_pct=0.0):
        """Adds a holding with an ISIN. The same ISIN can come again, for example for a part that is on loan."""
        if isin in self.holdings:
            known = self.holdings[isin]
            known["quantity"] = (known["quantity"] or 0.0) + (quantity or 0.0)
            known["value"] = (known["value"] or 0.0) + (value or 0.0)
            known["weight_pct"] = round(known["weight_pct"] + weight_pct, 6)
            return
        self.holdings[isin] = {
            "isin": isin,
            "name": name,
            "industry": industry,
            "type": kind,
            "quantity": quantity,
            "value": value,
            "weight_pct": round(weight_pct, 6),
        }

    def add_other(self, name="", kind="unidentified", weight_pct=0.0):
        """Adds cash, a derivative or a holding without an ISIN."""
        self.other.append({"name": name, "kind": kind, "weight_pct": round(weight_pct, 6)})

    def result(self, scheme="", as_of="", country="", source=""):
        """Returns a portfolio with the same fields as `readers.PortfolioSheet.result`, largest holding first."""
        rows = sorted(self.holdings.values(), key=lambda holding: holding["weight_pct"], reverse=True)
        total = sum(holding["weight_pct"] for holding in rows)
        return {
            "scheme": scheme,
            "as_of": as_of,
            "country": country,
            "source": source,
            "holdings": rows,
            "other": self.other,
            "isin_weight_pct": round(total, 4),
            "residual_pct": round(100 - total, 4),
            "warnings": self._warnings(total),
        }

    def _warnings(self, total):
        """Returns what the user must know before he uses this portfolio."""
        warnings = []
        if total > 102:
            warnings.append(f"the holdings add up to {total:.1f}%, because the fund uses {self.reason}")
        unknown = sum(abs(row["weight_pct"]) for row in self.other if row["kind"] == "unidentified")
        if unknown > 1:
            warnings.append(f"{unknown:.2f}% of the fund has no ISIN, so the tool cannot compare it")
        return warnings


def _text(element, path):
    """Returns the text of an XML element, or "" if it is not there. In a path, {*} means any namespace."""
    return (element.findtext(path) or "").strip()


# -----------------------------------------------------------------------------
# Sweden
# -----------------------------------------------------------------------------


class FiRegulator(Regulator):
    """Sweden: Finansinspektionen (FI), the authority for financial markets.

    FI publishes one zip file for each quarter, about two months after the quarter. It has one XML file for each fund.
    This data is free to use, if you name FI and the date.

    FI does not publish special funds ("specialfonder"), or funds that are registered in Ireland or Luxembourg, such as
    most ETFs.
    """

    def __init__(self, client, store, today=None):
        """See base class."""
        super().__init__(client, store, today)
        self.name = "Sweden"
        self.words = ("sweden", "se")
        self.has_sectors = True
        self.list_file = "schemes-sweden.json"
        self.sector_file = "sectors-sweden.json"
        self.page = "https://www.fi.se/sv/vara-register/fondinnehav/fondinnehav-per-kvartal/"
        # FI uses the first two digits of an international standard for the industry of a company.
        self.sector_names = {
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

    # The files of FI.

    def can_read(self, file_name=""):
        """See base class."""
        return re.search(r"fondinnehav.*20\d\dQ[1-4].*\.zip$", file_name, re.I) is not None

    def import_file(self, file_name="", data=b""):
        """See base class."""
        funds = self.read_list(data)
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
        page = self.client.request("GET", self.page)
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

    # Answers.

    def schemes(self, year=2026):
        """See base class. These are the funds of the newest quarter."""
        try:
            newest = max(self._addresses())
            data = self._zip(newest)
        except sources.RefusedError:
            if not self._saved_quarters():
                raise
            data = self._zip(self._saved_quarters()[0])
        self.store.write(self.sector_file, self.read_sectors(data))
        return self.read_list(data)

    def sectors(self):
        """See base class."""
        saved = readers.read_json(self.store.root / self.sector_file)
        if isinstance(saved, dict):
            return saved
        return {}

    def portfolio(self, scheme, month=""):
        """See base class."""
        root = self._read(scheme, month)
        if root is None:
            return None
        found = self.read_portfolio(root)
        if found is None:
            return None
        found["scheme"] = scheme.name
        found["source_url"] = self.page
        self.store.save(found)
        return found

    def save_all(self):
        """See base class. It reads the two newest zip files."""
        for quarter in self._saved_quarters()[:2]:
            data = self._zip(quarter)
            marker = f"sweden-{quarter}-all.json"  # It says that this file was read.
            if readers.read_json(self.store.root / marker) == {"bytes": len(data)}:
                continue
            for root in self._funds_in(data):
                found = self.read_portfolio(root)
                found["source_url"] = self.page
                self.store.save(found)
            self.store.write(marker, {"bytes": len(data)})

    def about(self, scheme):
        """See base class. FI has the fee, the size, the benchmark and the risk."""
        return self.read_facts(self._read(scheme, ""))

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
                    return self._parse(archive.read(name))
        return None

    # Reading a zip file.

    def _parse(self, data):
        try:
            return defusedxml.ElementTree.fromstring(data)
        except defusedxml.ElementTree.ParseError as e:
            raise readers.ParseError("a file of FI is damaged") from e

    def _funds_in(self, data):
        """Gives the XML data of each fund in a zip file. Leaves out funds that are closed or not open yet."""
        try:
            archive = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile as e:
            raise readers.ParseError("the file is not a zip file") from e
        with archive:
            for name in archive.namelist():
                if not name.lower().endswith(".xml"):
                    continue
                root = self._parse(archive.read(name))
                fund = root.find("{*}Fondinformation")
                if fund is not None and self._number(fund, "{*}Fondförmögenhet") > 0:
                    yield root

    def read_list(self, data=b""):
        """Returns the funds in a zip file of FI, as a list of `sources.Scheme`."""
        schemes = []
        for root in self._funds_in(data):
            fund = root.find("{*}Fondinformation")
            scheme = sources.Scheme(_text(fund, "{*}Fond_namn"), _text(root, "{*}Bolagsinformation/{*}Fondbolag_namn"))
            scheme.country = self.name
            scheme.code = _text(fund, "{*}Fond_institutnummer")
            isin = _text(fund, "{*}Fond_ISIN-kod")
            if isin:
                scheme.isins = [isin]
            schemes.append(scheme)
        return schemes

    def read_sectors(self, data=b""):
        """Returns the industry of each security in a zip file. If funds do not agree, the most frequent one counts."""
        votes = collections.defaultdict(collections.Counter)
        for root in self._funds_in(data):
            for item in root.iterfind(".//{*}FinansielltInstrument"):
                sector = self._sector(item)
                if sector:
                    votes[_text(item, "{*}ISIN-kod_instrument")][sector] += 1
        return {isin: votes[isin].most_common(1)[0][0] for isin in votes}

    # Reading one fund.

    def read_portfolio(self, root):
        """Reads the holdings of a fund.

        Args:
            root: The XML data of the fund.

        Returns:
            See `PortfolioBuilder.result`. None if the fund is closed.
        """
        fund = root.find("{*}Fondinformation")
        size = self._number(fund, "{*}Fondförmögenhet")
        if size <= 0:
            return None
        found = PortfolioBuilder("borrowed money or derivatives")
        found.add_other("Cash", "cash", 100 * self._number(fund, "{*}Likvida_medel") / size)
        for item in root.iterfind(".//{*}FinansielltInstrument"):
            name = _text(item, "{*}Instrumentnamn")
            isin = _text(item, "{*}ISIN-kod_instrument").upper()
            group = _text(item, "{*}Tillgångsslag_enligt_LVF_5_kap")
            value = self._number(item, "{*}Marknadsvärde_instrument")
            weight_pct = 100 * value / size  # FI rounds its percentages to two decimals.
            if group.startswith("Derivat"):
                found.add_other(name, "derivative", weight_pct)
                continue
            if not readers.is_isin(isin):
                found.add_other(name, "unidentified", weight_pct)
                continue
            quantity = self._number(item, "{*}Antal") or self._number(item, "{*}Nominellt_belopp")
            found.add(isin, name, self._sector(item), self._kind(item, group), quantity, value, weight_pct)
        date = root.findtext("{*}Rapportinformation/{*}Kvartalsslut")
        return found.result(_text(fund, "{*}Fond_namn"), date, self.name, f"Finansinspektionen (FI), {date}")

    def read_facts(self, root):
        """Reads what FI publishes about a fund, other than its holdings. Returns the same as `about`."""
        fund = root.find("{*}Fondinformation")
        facts = [["Fund house", _text(root, "{*}Bolagsinformation/{*}Fondbolag_namn")]]
        facts.append(["ISIN", _text(fund, "{*}Fond_ISIN-kod") or "one for each class"])
        facts.append(["Fund size", f"SEK {self._number(fund, '{*}Fondförmögenhet') / 1_000_000:,.0f} million"])
        for item in fund.iterfind("{*}Förvaltningsavgift/{*}MedAndelsklasser/{*}Förvaltningsavgift"):
            facts.append([f"Fee, {_text(item, '{*}Andelsklass_namn')}", self._fee(item)])
        for item in fund.iterfind("{*}Förvaltningsavgift/{*}UtanAndelsklasser"):
            facts.append(["Fee", self._fee(item)])
        for item in fund.iterfind("{*}Jämförelseindex/{*}Jämförelseindex"):
            facts.append(["Benchmark", (item.text or "").strip()])
        for label, path in (("Active risk", "{*}Aktiv_risk"), ("Risk, 24 months", "{*}Standardavvikelse_24_månader")):
            if _text(fund, path):
                facts.append([label, f"{_text(fund, path)}%"])
        return {"as_of": root.findtext("{*}Rapportinformation/{*}Kvartalsslut"), "facts": facts}

    def _number(self, element, path):
        return readers.number(_text(element, path)) or 0.0

    def _sector(self, item):
        return self.sector_names.get(item.findtext("{*}Bransch/{*}Branschkod_instrument") or "")

    def _kind(self, item, group):
        """Returns equity, debt or fund. A bond has a nominal amount, and a share has a number of shares."""
        if group == "Fondandel":
            return "fund"
        if group == "Penningmarknadsinstrument" or _text(item, "{*}Nominellt_belopp"):
            return "debt"
        return "equity"

    def _fee(self, item):
        """Returns the fee of a fund, or of one class of it."""
        fixed = _text(item, ".//{*}Förvaltningsavgift_fast")
        fee = "not given"
        if fixed:
            fee = f"{fixed}% each year"
        if item.find(".//{*}Förvaltningsavgift_Prestationsbaserad") is not None:
            fee += ", and a part of the profit"
        return fee


# -----------------------------------------------------------------------------
# USA
# -----------------------------------------------------------------------------


class SecRegulator(Regulator):
    """The USA: Securities and Exchange Commission (SEC). It permits programs to read this data.

    How it gets from a name to a portfolio:

      1. Two files of the SEC give the name, the symbols, the trust and the series ID of each fund.
      2. A trust is a company with one fund or many. For each quarter, the SEC has an index of all documents.
      3. Form NPORT-P is a portfolio. The index does not say which fund it is for, so the tool reads the small header
         file of each one until it finds the series ID. It saves what it read, so this is necessary only one time.

    The SEC asks each program to send a contact email address: see `sources.EmailNeededError`.

    A fund publishes a portfolio for each quarter, about two months after the end of the quarter.
    """

    def __init__(self, client, store, today=None):
        """See base class."""
        super().__init__(client, store, today)
        self.name = "USA"
        self.words = ("usa", "us")
        self.needs_email = True
        self.list_file = "schemes-usa.json"
        self.header_file = "headers-usa.json"
        self.symbols_address = "https://www.sec.gov/files/company_tickers_mf.json"
        self.names_address = (  # It has the year.
            "https://www.sec.gov/files/investment/data/other/investment-company-series-class-information"
            "/investment-company-series-class-{year}.csv"
        )
        self.documents_address = "https://www.sec.gov/Archives/edgar/data"
        self.index_address = "https://www.sec.gov/Archives/edgar/full-index"
        # N-PORT writes the kind of asset as a code. Codes that are not here are derivatives, loans of some days, or
        # cash.
        self.kinds = {
            "EC": "equity",
            "EP": "equity",
            "DBT": "debt",
            "LON": "debt",
            "ABS-MBS": "debt",
            "ABS-APCP": "debt",
            "ABS-CBDO": "debt",
            "ABS-O": "debt",
        }

    # The list of funds.

    def schemes(self, year=2026):
        """See base class."""
        funds = {}
        for file_year in (year, year - 1):  # The file of this year comes in the course of the year.
            if funds:
                break
            try:
                answer = self.client.request("GET", self.names_address.replace("{year}", str(file_year)))
                funds = self.read_names(answer.content.decode("utf-8-sig", "replace"))
            except sources.RefusedError:  # The next file has the symbols, and they are sufficient to find a fund.
                continue
        for trust, series, _, symbol in self.client.json("GET", self.symbols_address)["data"]:
            if not symbol:
                continue
            # A new fund is not in the file with the names. Then its symbol is also its name.
            fund = funds.setdefault(
                series, {"name": symbol, "trust": str(trust), "trust_name": "", "series": series, "symbols": []}
            )
            if symbol not in fund["symbols"]:
                fund["symbols"].append(symbol)
        return self._with_different_names(funds.values())

    def read_names(self, body=""):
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

    def _with_different_names(self, funds):
        """Returns the funds as schemes. Many trusts have a "Growth Fund", so these names also get the trust."""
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
            scheme.country = self.name
            scheme.code = f"{fund['trust']}/{fund['series']}"
            scheme.symbols = fund["symbols"]
            schemes.append(scheme)
        return schemes

    # Answers.

    def portfolio(self, scheme, month=""):
        """See base class."""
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
                found = self.read_portfolio(self.client.request("GET", address).content)
                found["scheme"] = scheme.name
                found["source_url"] = address
                self.store.save(found)
                return found
        return None

    def about(self, scheme):
        """See base class. This is what the list of the SEC says. The SEC does not have the fees in this data."""
        symbols = ", ".join(scheme.symbols) or "none"
        return {"as_of": "", "facts": [["Trust", scheme.amc], ["Symbols", symbols], ["Series ID", scheme.code[-10:]]]}

    # The documents of the SEC.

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
            saved_in = f"{saved['date'][:4]}Q{(int(saved['date'][5:7]) + 2) // 3}"
            is_new = saved["date"] >= (self.today - datetime.timedelta(days=7)).isoformat()
            if saved_in != quarter or is_new:  # After its quarter, an index does not change.
                return saved["trusts"]
        try:
            body = self.client.request("GET", f"{self.index_address}/{year}/QTR{number}/master.idx").content
        except sources.RefusedError as e:
            if "404" in str(e):  # On the first days of a quarter there is no index yet.
                return {}
            raise
        trusts = self.read_index(body.decode("latin-1"))
        self.store.write(file, {"date": self.today.isoformat(), "trusts": trusts})
        return trusts

    def read_index(self, body=""):
        """Reads the index of all documents of a quarter.

        Each line is: trust|name|form|date|edgar/data/36405/0001-26-000001.txt

        Returns:
            The portfolios of each trust, newest first: {"36405": ["0001-26-000001", ...]}. Corrected portfolios
            (NPORT-P/A) are not in it, because a correction of an old portfolio can come after a new one.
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

    def _folder(self, trust, number):
        return f"{self.documents_address}/{int(trust)}/{number.replace('-', '')}"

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

    # Reading one portfolio.

    def read_portfolio(self, data=b""):
        """Reads a portfolio from Form N-PORT.

        Args:
            data: The XML file.

        Returns:
            See `PortfolioBuilder.result`. The form does not give an industry.

        Raises:
            sources.RefusedError: The file is not a portfolio.
        """
        try:
            root = defusedxml.ElementTree.fromstring(data)
        except defusedxml.ElementTree.ParseError as e:
            raise sources.RefusedError("the SEC sent a damaged file") from e
        date = _text(root, ".//{*}genInfo/{*}repPdDate")
        if not re.fullmatch(r"\d{4}-\d\d-\d\d", date):
            raise sources.RefusedError("the document of the SEC is not a portfolio")
        found = PortfolioBuilder("borrowed money or short positions")
        for item in root.iterfind(".//{*}invstOrSec"):
            weight_pct = readers.number(_text(item, "{*}pctVal")) or 0.0
            isin = self._isin(item)
            name = _text(item, "{*}title")
            if name in ("", "N/A"):
                name = _text(item, "{*}name")
            kind = self._kind(item)
            if not isin or kind == "":
                found.add_other(name, self._other_kind(item), weight_pct)
                continue
            quantity = readers.number(_text(item, "{*}balance"))
            value = readers.number(_text(item, "{*}valUSD"))
            found.add(isin, name, None, kind, quantity, value, weight_pct)
        if not found.holdings and not found.other:
            raise sources.RefusedError("the document of the SEC does not have holdings")
        return found.result(_text(root, ".//{*}genInfo/{*}seriesName"), date, self.name, f"SEC, Form N-PORT, {date}")

    def _isin(self, item):
        """Returns the ISIN of a holding, or "". For an American security, its CUSIP is a part of the ISIN."""
        found = item.find("{*}identifiers/{*}isin")
        if found is not None and readers.is_isin(found.get("value", "")):
            return found.get("value")
        cusip = _text(item, "{*}cusip").upper()
        if _text(item, "{*}invCountry") != "US" or not re.fullmatch(r"\d[A-Z0-9]{8}", cusip) or set(cusip) == {"0"}:
            return ""
        for digit in range(10):
            if readers.has_valid_check_digit(f"US{cusip}{digit}"):
                return f"US{cusip}{digit}"
        return ""

    def _kind(self, item):
        """Returns equity, debt or fund. "" for a derivative, a loan of some days or cash."""
        code = _text(item, "{*}assetCat")
        if code == "STIV":  # A money market fund: this is where a fund keeps its cash.
            return ""
        if _text(item, "{*}issuerCat") in ("RF", "PF"):  # A registered or a private fund.
            return "fund"
        return self.kinds.get(code, "")

    def _other_kind(self, item):
        code = _text(item, "{*}assetCat")
        if code in ("STIV", "RA"):
            return "cash"
        if code in self.kinds:
            return "unidentified"
        if code.startswith("D"):
            return "derivative"
        return "unidentified"


# The order in which the tool searches.
REGULATORS = (FiRegulator, SecRegulator)
